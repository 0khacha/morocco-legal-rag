from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest

from morocco_legal_rag.config import Settings
from morocco_legal_rag.generate.answer import REPHRASE, Answerer, answer_language, format_answer
from morocco_legal_rag.generate.enforce import check_output
from morocco_legal_rag.generate.llm import (
    FAULTS,
    Excerpt,
    LLMStopError,
    LLMUnavailableError,
    MockLLM,
    first_sentence,
    serving_llms,
)
from morocco_legal_rag.generate.prompt import build_request, retry_request
from morocco_legal_rag.generate.quotes import find_quote, normalize
from morocco_legal_rag.lang.darija import DarijaAnalysis
from morocco_legal_rag.retrieve.search import Hit, SearchResult
from morocco_legal_rag.schemas import Chunk, ChunkMetadata, Language, LawStatus

pytestmark = pytest.mark.unit

LAW = "code-du-travail"
HOURS_FR = (
    "Dans les activités non agricoles, la durée normale de travail des salariés est fixée à "
    "2288 heures par année ou 44 heures par semaine."
)
HOURS_AR = (
    "تحدد في النشاطات غير الفلاحية مدة الشغل العادية المقررة للأجراء في 2288 ساعة في السنة "
    "أو 44 ساعة في الأسبوع."
)


# --- quotes -------------------------------------------------------------------------------


def test_quote_found_on_normalised_text_is_returned_as_printed() -> None:
    printed = "يُعَدُّ أجيرا كل شخص   التزم ببذل نشاطه المهني."
    assert find_quote("يعد اجيرا كل شخص التزم", printed, Language.AR) == (
        "يُعَدُّ أجيرا كل شخص   التزم"
    )


def test_french_quote_ignores_case_and_spacing_only() -> None:
    text = "la durée normale de travail"
    assert find_quote("La  DURÉE normale", text, Language.FR) == "la durée normale"
    assert find_quote("la duree normale", text, Language.FR) is None  # accents count


def test_quote_folding_matches_arabic_letter_variants() -> None:
    assert find_quote("الاجيره", "الأجيرة", Language.AR) == "الأجيرة"
    assert normalize("  أ  ب ", Language.AR) == "ا ب"


def test_missing_or_empty_quote() -> None:
    assert find_quote("absent", HOURS_FR, Language.FR) is None
    assert find_quote("   ", HOURS_FR, Language.FR) is None


# --- MockLLM and enforcement ---------------------------------------------------------------


def excerpts(*, stale: bool = False) -> list[Excerpt]:
    return [
        Excerpt(1, f"{LAW}:fr:art-184:p01", Language.FR, "184", "Code du travail", HOURS_FR, stale),
        Excerpt(2, f"{LAW}:ar:art-184:p01", Language.AR, "184", "مدونة الشغل", HOURS_AR),
    ]


def test_first_sentence_is_an_exact_slice() -> None:
    sentence = first_sentence(HOURS_FR + "\nDeuxième alinéa.")
    assert sentence == HOURS_FR
    assert len(first_sentence(" ".join(["mot"] * 60)).split()) == 40


def test_first_sentence_skips_list_markers() -> None:
    # g001: article 14 opens with "1." on its own; quoting it failed the 3-word minimum.
    text = "La période d'essai est fixée comme suit :\n1. trois mois pour les cadres ;"
    marker = "1.\nTrois mois pour les cadres."
    assert first_sentence("1. trois mois pour les cadres ;") == "trois mois pour les cadres ;"
    assert first_sentence(text) == text  # the lead sentence comes with its list
    assert first_sentence(marker) == "Trois mois pour les cadres."
    assert first_sentence("Oui.") == "Oui."  # nothing longer: the first fragment
    for sample in (text, marker):
        assert first_sentence(sample) in sample


def test_long_lead_sentence_keeps_its_list() -> None:
    # g087: article 231's 49-word lead sentence was cut at 40 words, after "à".
    lead = (
        "Sauf dispositions plus favorables du contrat de travail, de la convention collective "
        "de travail, du règlement intérieur ou des usages, tout salarié a droit, après six "
        "mois de service continu dans la même entreprise ou chez le même employeur, à un "
        "congé annuel payé dont la durée est fixée comme suit :"
    )
    text = lead + "\n1. un jour et demi de travail effectif par mois de service ;\n2. deux jours."
    assert first_sentence(text) == text


def test_long_sentence_is_cut_after_a_clause() -> None:
    sentence = "Le salarié a droit, " + " ".join(["mot"] * 30) + ", puis " + "fin " * 20 + "."
    quote = first_sentence(sentence)
    assert quote.endswith("mot") and quote in sentence  # before the comma, not mid-clause
    assert len(quote.split()) <= 40


@pytest.mark.parametrize("language", [Language.FR, Language.AR])
def test_mock_answer_passes_enforcement(language: Language) -> None:
    request = build_request("question", excerpts(), language)
    raw = MockLLM().generate(request)
    checked = check_output(raw, request.excerpts, language)
    assert checked.ok, checked.violations
    (paragraph,) = checked.paragraphs
    assert paragraph.citations[0].excerpt.language is language


def test_stale_french_is_cited_with_its_arabic_counterpart() -> None:
    request = build_request("question", excerpts(stale=True), Language.FR)
    checked = check_output(MockLLM().generate(request), request.excerpts, Language.FR)
    assert checked.ok, checked.violations
    cited = [c.excerpt.language for p in checked.paragraphs for c in p.citations]
    assert cited == [Language.FR, Language.AR]


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("invented_chunk", "not one of the excerpts"),
        ("paraphrase", "is not in the text of"),
        ("missing_citation", "has no citation"),
        ("stale_french_only", "may be outdated"),
        ("bad_json", "not a JSON object"),
        ("wrong_language", "is not written in French"),
    ],
)
def test_each_fault_is_caught(fault: Any, message: str) -> None:
    request = build_request("question", excerpts(stale=True), Language.FR)
    checked = check_output(MockLLM(fault=fault).generate(request), request.excerpts, Language.FR)
    assert not checked.ok
    assert any(message in v for v in checked.violations), checked.violations


def test_every_fault_mode_is_tested() -> None:
    assert len(FAULTS) == 6


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ('{"answer": "x"}', "must be"),
        ('{"refuse": false, "paragraphs": []}', "no paragraphs"),
        ('{"refuse": false, "paragraphs": [{"text": "", "citations": []}]}', "is empty"),
        (
            json.dumps(
                {
                    "refuse": False,
                    "paragraphs": [
                        {
                            "text": "Selon l'article 184.",
                            "citations": [{"chunk_id": f"{LAW}:fr:art-184:p01", "quote": "44"}],
                        }
                    ],
                }
            ),
            "under 3 words",
        ),
    ],
)
def test_malformed_outputs_are_rejected(raw: str, message: str) -> None:
    checked = check_output(raw, excerpts(), Language.FR)
    assert any(message in v for v in checked.violations), checked.violations


def test_model_refusal_is_accepted_as_a_refusal() -> None:
    checked = check_output('{"refuse": true, "paragraphs": []}', excerpts(), Language.FR)
    assert checked.refuse
    assert checked.ok


def test_retry_request_lists_the_violations() -> None:
    first = build_request("Quelle durée ?", excerpts(), Language.FR)
    retry = retry_request(first, ["paragraph 1 has no citation"])
    assert retry.attempt == 2
    assert "- paragraph 1 has no citation" in retry.user
    assert retry.user.startswith(first.user)


def test_prompt_shows_every_excerpt_with_its_id_and_stale_flag() -> None:
    request = build_request("Quelle durée ?", excerpts(stale=True), Language.FR)
    assert f"chunk_id: {LAW}:fr:art-184:p01" in request.user
    assert "French text may be outdated" in request.user
    assert HOURS_AR in request.user
    assert "Answer in French" in request.system
    assert "never compute a final amount" in request.system
    assert request.user.endswith("Question: Quelle durée ?")


# --- answer language ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("question", "darija", "language"),
    [
        ("Quelle est la durée du travail ?", False, Language.FR),
        ("ما هي مدة الشغل؟", False, Language.AR),
        ("شحال ديال السوايع؟", True, Language.AR),
        ("Que dit المادة 39 du code ?", False, Language.FR),
    ],
)
def test_answer_language(question: str, darija: bool, language: Language) -> None:
    assert answer_language(question, darija) is language


# --- the Answerer, with a stub retriever ----------------------------------------------------


def chunk(language: Language, text: str, *, stale: bool = False, number: str = "184") -> Chunk:
    other = "ar" if language is Language.FR else "fr"
    return Chunk(
        chunk_id=f"{LAW}:{language}:art-{number}:p01",
        part=1,
        part_count=1,
        paragraph_start=0,
        paragraph_end=1,
        text=text,
        search_text=text.casefold(),
        embed_text=text,
        counterpart_ids=[f"{LAW}:{other}:art-{number}:p01"],
        text_sha256="0" * 64,
        metadata=ChunkMetadata(
            law_id=LAW,
            law_title_fr="Code du travail",
            law_title_ar="مدونة الشغل",
            law_number="65.99",
            article_number=number,
            hierarchy_path_ar=[],
            hierarchy_path_fr=[],
            language=language,
            version_date=date(2026, 7, 16) if language is Language.AR else date(2011, 10, 26),
            bo_number="TODO:verify",
            status=LawStatus.IN_FORCE if language is Language.AR else LawStatus.AMENDED,
            source_url="TODO:verify",
            page_start=73,
            page_end=73,
            fr_version_mismatch=stale,
        ),
    )


class StubRetriever:
    def __init__(
        self,
        chunks: list[Chunk],
        *,
        score: float | None,
        lookup: bool = False,
        darija=False,
        corpus: list[Chunk] | None = None,
    ) -> None:
        self.chunks = {c.chunk_id: c for c in [*chunks, *(corpus or [])]}
        self._result = SearchResult(
            query="",
            script="fr",
            article_refs=["184"] if lookup else [],
            bm25_languages=["fr"],
            hits=[Hit(c, None if lookup else score, lookup=lookup) for c in chunks],
            top_score=None if lookup else score,
            darija=DarijaAnalysis(is_darija=darija),
        )

    def search(self, query: str) -> SearchResult:
        self._result.query = query
        return self._result


def ask(question: str, retriever: StubRetriever, llm: MockLLM | None = None):  # type: ignore[no-untyped-def]
    llm = llm or MockLLM()
    return Answerer(Settings(), retriever, llm).ask(question), llm  # type: ignore[arg-type]


def test_answer_cites_and_shows_version_dates() -> None:
    retriever = StubRetriever(
        [chunk(Language.FR, HOURS_FR), chunk(Language.AR, HOURS_AR)], score=0.9
    )
    answer, _ = ask("Quelle est la durée du travail ?", retriever)
    assert not answer.refused
    assert answer.sources[0].version_date == date(2011, 10, 26)
    assert answer.sources[0].printed_quote == HOURS_FR
    assert answer.warnings == []
    text = format_answer(answer)
    assert "version du 2011-10-26" in text
    assert "[1]" in text
    assert "pas un avis juridique" in text


def test_stale_french_answer_carries_a_warning_and_the_arabic_source() -> None:
    retriever = StubRetriever(
        [chunk(Language.FR, HOURS_FR, stale=True), chunk(Language.AR, HOURS_AR)], score=0.9
    )
    answer, _ = ask("Quelle est la durée du travail ?", retriever)
    assert [s.language for s in answer.sources] == [Language.FR, Language.AR]
    assert answer.sources[0].stale_french
    assert answer.warnings and "2011-10-26" in answer.warnings[0]
    assert "texte arabe fait foi" in answer.warnings[0]


def test_printed_text_replaces_the_model_quote_in_the_answer() -> None:
    printed = "يُعَدُّ أجيرا كل شخص التزم ببذل نشاطه المهني."
    retriever = StubRetriever([chunk(Language.AR, printed, number="6")], score=0.9)
    llm = MockLLM()
    answer, _ = ask("من هو الأجير؟", retriever, llm)
    assert printed in answer.paragraphs[0].text  # diacritics as printed


def test_low_score_refuses_without_calling_the_model() -> None:
    retriever = StubRetriever([chunk(Language.FR, HOURS_FR)], score=0.01)
    answer, llm = ask("Quelle est la peine pour un vol ?", retriever)
    assert answer.refused
    assert answer.refusal_kind == "not_found"
    assert llm.requests == []
    assert answer.sources == []


def test_low_score_darija_asks_to_rephrase_in_both_languages() -> None:
    retriever = StubRetriever([chunk(Language.AR, HOURS_AR)], score=0.01, darija=True)
    answer, _ = ask("شحال ديال السوايع؟", retriever)
    assert answer.refusal_kind == "rephrase"
    assert answer.message == REPHRASE
    assert "arabe standard ou en français" in format_answer(answer)


def test_named_article_bypasses_the_threshold() -> None:
    retriever = StubRetriever([chunk(Language.AR, HOURS_AR)], score=None, lookup=True)
    answer, llm = ask("المادة 184", retriever)
    assert not answer.refused
    assert len(llm.requests) == 1


def test_nothing_retrieved_refuses() -> None:
    answer, _ = ask("?", StubRetriever([], score=None))
    assert answer.refusal_kind == "not_found"


def test_fault_is_retried_once_then_refused() -> None:
    retriever = StubRetriever([chunk(Language.FR, HOURS_FR)], score=0.9)
    answer, llm = ask("Quelle durée ?", retriever, MockLLM(fault="paraphrase"))
    assert answer.refusal_kind == "uncited"
    assert [a.number for a in answer.attempts] == [1, 2]
    assert all(a.violations for a in answer.attempts)
    assert llm.requests[1].violations == answer.attempts[0].violations
    assert answer.paragraphs == []
    assert [s.article_number for s in answer.sources] == ["184"]
    assert all(s.printed_quote is None for s in answer.sources)
    verbose = format_answer(answer, verbose=True)
    assert "attempt 1: rejected" in verbose
    assert "refusal: uncited" in verbose


def test_fault_fixed_on_retry_is_accepted() -> None:
    retriever = StubRetriever([chunk(Language.FR, HOURS_FR)], score=0.9)
    answer, _ = ask(
        "Quelle durée ?", retriever, MockLLM(fault="missing_citation", fault_attempts=1)
    )
    assert not answer.refused
    assert [bool(a.violations) for a in answer.attempts] == [True, False]


def test_model_refusal_is_reported() -> None:
    class Refusing(MockLLM):
        def generate(self, request):  # type: ignore[no-untyped-def]
            return '{"refuse": true, "paragraphs": []}'

    retriever = StubRetriever([chunk(Language.FR, HOURS_FR)], score=0.9)
    answer, _ = ask("Quelle durée ?", retriever, Refusing())
    assert answer.refusal_kind == "model_refused"


def test_french_answer_lists_the_arabic_text_even_when_not_flagged() -> None:
    arabic = chunk(Language.AR, HOURS_AR)
    retriever = StubRetriever([chunk(Language.FR, HOURS_FR)], score=0.9, corpus=[arabic])
    answer, _ = ask("Quelle est la durée du travail ?", retriever)
    assert not answer.refused
    assert [s.language for s in answer.sources] == [Language.FR, Language.AR]
    french, authoritative = answer.sources
    assert authoritative.chunk_id == arabic.chunk_id
    assert authoritative.authoritative_for == french.chunk_id
    assert authoritative.printed_quote is None  # listed, not quoted
    assert answer.warnings == []  # not flagged: no stale warning
    assert answer.paragraphs[0].sources == [1]
    text = format_answer(answer)
    assert (
        "2. Code du travail, article 184 (texte arabe, qui fait foi, version du 2026-07-16" in text
    )


def test_arabic_counterpart_already_cited_is_not_listed_twice() -> None:
    retriever = StubRetriever(
        [chunk(Language.FR, HOURS_FR, stale=True), chunk(Language.AR, HOURS_AR)], score=0.9
    )
    answer, _ = ask("Quelle est la durée du travail ?", retriever)
    assert [s.chunk_id for s in answer.sources] == [
        f"{LAW}:fr:art-184:p01",
        f"{LAW}:ar:art-184:p01",
    ]
    assert answer.sources[1].authoritative_for is None  # cited, with its quote


def test_arabic_answer_gets_no_extra_sources() -> None:
    retriever = StubRetriever(
        [chunk(Language.AR, HOURS_AR)], score=0.9, corpus=[chunk(Language.FR, HOURS_FR)]
    )
    answer, _ = ask("ما هي مدة الشغل؟", retriever)
    assert [s.language for s in answer.sources] == [Language.AR]


def test_mock_french_answer_from_an_arabic_only_excerpt_passes_enforcement() -> None:
    # A French question answered from an Arabic-only text (decree 2-09-165): the Arabic law
    # title must not end up in the French prose.
    decree = Excerpt(
        1, "decret-2-09-165:ar:art-9:p01", Language.AR, "9", "مرسوم رقم 2.09.165", HOURS_AR
    )
    request = build_request("Question ?", [decree], Language.FR)
    raw = MockLLM().generate(request)
    checked = check_output(raw, [decree], Language.FR)
    assert checked.ok, checked.violations
    assert "Selon le texte arabe de l'article 9" in raw


def test_prompt_forbids_computing_amounts_and_estate_distributions() -> None:
    request = build_request(
        "Mon père est décédé : combien revient à chacun ?", excerpts(), Language.FR
    )
    assert "inheritance shares" in request.system
    assert "never compute a final amount" in request.system
    assert "distribution of an estate" in request.system


class Down(MockLLM):
    """A model that gives no response: a timeout, or a spent daily quota."""

    def __init__(self, error: Exception) -> None:
        super().__init__()
        self.error = error

    def generate(self, request):  # type: ignore[no-untyped-def]
        raise self.error


@pytest.mark.parametrize("error", [LLMUnavailableError("timeout"), LLMStopError("daily quota")])
def test_an_unavailable_model_falls_back_to_an_extractive_answer(error: Exception) -> None:
    retriever = StubRetriever([chunk(Language.FR, HOURS_FR)], score=0.9)
    answerer = Answerer(Settings(), retriever, Down(error), MockLLM())  # type: ignore[arg-type]
    answer = answerer.ask("Quelle est la durée du travail ?")
    assert not answer.refused and answer.paragraphs
    assert answer.fallback == "unavailable"
    assert answer.notice is not None
    assert answer.notice.startswith("Réponse extractive : service de génération indisponible")
    assert answer.attempts[0].violations == [f"unavailable: {error}"]
    assert answer.notice in format_answer(answer)


def test_without_a_model_every_answer_carries_the_notice() -> None:
    retriever = StubRetriever([chunk(Language.AR, HOURS_AR)], score=0.9)
    mock = MockLLM()
    answer = Answerer(Settings(), retriever, mock, mock).ask("ما هي مدة الشغل؟")  # type: ignore[arg-type]
    assert answer.fallback == "no_model" and not answer.refused
    assert answer.notice is not None and answer.notice.startswith("جواب مقتبس")


def test_without_a_fallback_a_spent_quota_stops_and_a_timeout_refuses() -> None:
    retriever = StubRetriever([chunk(Language.FR, HOURS_FR)], score=0.9)
    with pytest.raises(LLMStopError):
        Answerer(Settings(), retriever, Down(LLMStopError("q"))).ask("Durée ?")  # type: ignore[arg-type]
    answer, _ = ask("Durée ?", retriever, Down(LLMUnavailableError("timeout")))
    assert answer.refusal_kind == "unavailable" and answer.notice is None


def test_a_model_answer_has_no_notice() -> None:
    retriever = StubRetriever([chunk(Language.FR, HOURS_FR)], score=0.9)
    answer = Answerer(Settings(), retriever, MockLLM(), MockLLM()).ask("Durée ?")  # type: ignore[arg-type]
    assert answer.fallback is None and answer.notice is None


def test_serving_llms_use_the_configured_model_and_the_fallback_without() -> None:
    from morocco_legal_rag.generate.gemini import GeminiLLM
    from morocco_legal_rag.generate.remote import ChatLLM

    llm, fallback = serving_llms(Settings())
    assert llm is fallback and Settings().active_llm == "mock"
    local = Settings(
        llm_provider="openai_compatible", llm_base_url="http://localhost:1/v1", llm_model="m"
    )
    llm, fallback = serving_llms(local)
    assert isinstance(llm, ChatLLM) and isinstance(fallback, MockLLM)
    assert not llm.transient_retry  # serving: the fallback answers at once
    # A former configuration (a Gemini key alone) still means Gemini answers.
    keyed = Settings(gemini_api_key="k")  # type: ignore[arg-type]
    assert keyed.llm_provider == "gemini" and keyed.active_llm == "gemini"
    llm, fallback = serving_llms(keyed)
    assert isinstance(llm, GeminiLLM) and isinstance(fallback, MockLLM)
    assert Settings(gemini_api_key="k", llm_provider="mock").active_llm == "mock"  # type: ignore[arg-type]


# --- script check (rule 8) ----------------------------------------------------------------

MINORS_AR = (
    "لا يمكن تشغيل الأحداث ولا قبولهم في المقاولات أو لدى المشغلين "
    "قبل بلوغهم سن خمس عشرة سنة كاملة."
)
# The paragraph Gemini wrote for samples.yaml #3 with a thinking budget of 256 (Thai letters).
THAI_PARAGRAPH = (
    "لا يجوز تشغيل الأحداث أو قبولهم في المقاولات أو لدى المشغلين قبل أنบลبلغوا سن خمس عشرة "
    "سنة كاملة."
)


def script_output(text: str, quote: str = "قبل بلوغهم سن خمس عشرة سنة كاملة") -> str:
    return json.dumps(
        {
            "refuse": False,
            "paragraphs": [
                {"text": text, "citations": [{"chunk_id": f"{LAW}:ar:art-143:p01", "quote": quote}]}
            ],
        },
        ensure_ascii=False,
    )


def minors() -> list[Excerpt]:
    return [Excerpt(1, f"{LAW}:ar:art-143:p01", Language.AR, "143", "مدونة الشغل", MINORS_AR)]


def test_thai_letters_in_an_arabic_answer_are_rejected() -> None:
    checked = check_output(script_output(THAI_PARAGRAPH), minors(), Language.AR)
    assert any("another script (U+0E1A U+0E25)" in v for v in checked.violations)
    clean = THAI_PARAGRAPH.replace("أنบลبلغوا", "يبلغوا")
    assert check_output(script_output(clean), minors(), Language.AR).ok


@pytest.mark.parametrize(
    ("text", "language", "ok"),
    [
        (
            "La durée est fixée à 44 heures (art. 184), soit 2 288 h/an ; voir « CNSS ».",
            Language.FR,
            True,
        ),
        ("Le salarié a droit à 1½ jour : ŒUVRE, naïveté, Ægir.", Language.FR, True),
        ("La durée est fixée à 44 часов par semaine.", Language.FR, False),
        ("La durée est fixée à 44 heures 每周.", Language.FR, False),
        ("La durée est de 44 ساعة par semaine.", Language.FR, False),
        (
            "تحدد مدة الشغل في 44 ساعة أو ٤٤ ساعة، وفق مدونة الشغل (Code du travail) وCNSS.",
            Language.AR,
            True,
        ),
        ("تُحَدَّدُ مدة الشغل في أربع وأربعين ساعة.", Language.AR, True),
        ("تحدد مدة الشغل في 44 ساعة неделю.", Language.AR, False),
    ],
)
def test_only_the_answer_script_is_allowed_outside_quotes(
    text: str, language: Language, ok: bool
) -> None:
    from morocco_legal_rag.generate.enforce import foreign_letters

    assert (not foreign_letters(text, language)) is ok


def test_a_quote_is_not_checked_for_script() -> None:
    # The quote is removed before the check (it is checked against the excerpt instead).
    from morocco_legal_rag.generate.enforce import foreign_letters

    quote = "قبل بلوغهم سن خمس عشرة سنة كاملة"
    assert foreign_letters(f"La règle : « {quote} ».".replace(quote, " "), Language.FR) == []
    text = f"L'article 143 interdit l'emploi « {quote} »."
    assert check_output(script_output(text, quote), minors(), Language.FR).ok


class Scripted(MockLLM):
    """Returns the given outputs in turn."""

    def __init__(self, *outputs: str) -> None:
        super().__init__()
        self.outputs = list(outputs)

    def generate(self, request):  # type: ignore[no-untyped-def]
        self.requests.append(request)
        return self.outputs.pop(0)


def test_a_foreign_script_answer_is_retried_then_refused() -> None:
    retriever = StubRetriever([chunk(Language.AR, MINORS_AR, number="143")], score=0.9)
    clean = THAI_PARAGRAPH.replace("أنบลبلغوا", "يبلغوا")
    fixed, _ = ask(
        "متى يمكن تشغيل الأحداث؟",
        retriever,
        Scripted(script_output(THAI_PARAGRAPH), script_output(clean)),
    )
    assert not fixed.refused and [bool(a.violations) for a in fixed.attempts] == [True, False]
    assert "another script" in fixed.attempts[0].violations[0]
    twice = Scripted(script_output(THAI_PARAGRAPH), script_output(THAI_PARAGRAPH))
    refused, _ = ask("متى يمكن تشغيل الأحداث؟", retriever, twice)
    assert refused.refused and refused.refusal_kind == "uncited"
    assert "U+0E1A" in twice.requests[1].violations[0]
