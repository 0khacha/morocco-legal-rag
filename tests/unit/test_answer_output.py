"""What users see in an answer: French grammar of law names, and no internal markers."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from test_generate import HOURS_AR, HOURS_FR, StubRetriever, chunk
from test_laws import decree_chunk, law_article_5, law_chunk

from morocco_legal_rag.config import Settings
from morocco_legal_rag.generate.answer import Answerer, format_answer, version_label
from morocco_legal_rag.generate.llm import Excerpt, MockLLM
from morocco_legal_rag.generate.prompt import build_request
from morocco_legal_rag.retrieve.laws import load_french_names
from morocco_legal_rag.schemas import Chunk, Language

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parents[2]
ALIASES = REPO / "data" / "laws" / "aliases.yaml"


@pytest.mark.parametrize(
    ("law_id", "expected"),
    [
        ("code-du-travail", "du Code du travail"),
        ("loi-09-08", "de la loi n° 09-08"),
        ("decret-2-09-165", "du décret n° 2-09-165"),
    ],
)
def test_each_indexed_law_is_named_with_its_own_article(law_id: str, expected: str) -> None:
    assert load_french_names(ALIASES)[law_id].of == expected


def test_contractions() -> None:
    from morocco_legal_rag.retrieve.laws import FrenchName

    assert FrenchName("l'", "ordonnance n° 1").of == "de l'ordonnance n° 1"
    assert FrenchName("les", "statuts").of == "des statuts"


def test_french_prose_uses_the_law_article() -> None:
    excerpt = Excerpt(
        1, "loi-09-08:fr:art-5:p01", Language.FR, "5", "Loi n° 09-08", HOURS_FR,
        law_of_fr="de la loi n° 09-08",
    )  # fmt: skip
    raw = MockLLM().generate(build_request("Question ?", [excerpt], Language.FR))
    assert "Selon l'article 5 de la loi n° 09-08 :" in raw
    assert "du Loi" not in raw


def test_an_answer_names_the_law_correctly_end_to_end() -> None:
    retriever = StubRetriever([law_article_5()], score=0.9, corpus=[decree_chunk()])
    settings = Settings(law_aliases=ALIASES)
    answer = Answerer(settings, retriever, MockLLM()).ask("Faut-il déclarer un traitement ?")  # type: ignore[arg-type]
    text = format_answer(answer)
    assert "Selon l'article 5 de la loi n° 09-08 :" in text
    assert "du Loi" not in text


# --- no internal marker reaches the user ------------------------------------------------------


def unverified(c: Chunk) -> Chunk:
    return c.model_copy(
        update={
            "metadata": c.metadata.model_copy(
                update={"version_date": "TODO:verify", "bo_number": "TODO:verify"}
            )
        }
    )


def test_an_unknown_version_date_has_a_user_facing_label() -> None:
    assert version_label("TODO:verify", Language.FR) == "date de version non vérifiée"
    assert version_label(None, Language.AR) == "تاريخ النسخة غير مؤكد"


def _answers(tmp_path: Path) -> list[str]:
    """Every kind of answer, from chunks whose version dates are not verified."""
    scope = tmp_path / "scope.yaml"
    scope.write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "domains": [
                    {
                        "id": "fiscalite",
                        "name": {"fr": "la fiscalité", "ar": "الضرائب"},
                        "strong": {"fr": ["impôt"]},
                    }
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    settings = Settings(law_aliases=ALIASES, scope_file=scope)
    stale_fr = unverified(chunk(Language.FR, HOURS_FR, stale=True))
    pair = [stale_fr, unverified(chunk(Language.AR, HOURS_AR))]
    cases = [
        (StubRetriever(pair, score=0.9), "Quelle est la durée du travail ?"),  # answered, stale
        (StubRetriever(pair, score=0.9), "ما هي مدة الشغل؟"),  # answered in Arabic
        (
            StubRetriever(
                [unverified(law_article_5())], score=0.9, corpus=[unverified(decree_chunk())]
            ),
            "Faut-il déclarer un traitement ?",
        ),  # see also + no French version
        (StubRetriever(pair, score=0.01), "Quelle est la durée ?"),  # not found
        (StubRetriever(pair, score=0.01), "Combien d'impôt ?"),  # out of scope
    ]
    rendered = []
    for retriever, question in cases:
        answer = Answerer(settings, retriever, MockLLM()).ask(question)  # type: ignore[arg-type]
        rendered += [format_answer(answer), format_answer(answer, verbose=True)]
    two_laws = [
        unverified(law_chunk("code-du-travail", "5", HOURS_FR, "Code du travail", "مدونة الشغل")),
        unverified(law_chunk("loi-09-08", "5", HOURS_FR, "Loi n° 09-08", "القانون رقم 09.08")),
    ]
    ambiguous = StubRetriever(two_laws, score=None, lookup=True)
    ambiguous._result.ambiguous_articles = {"5": ["code-du-travail", "loi-09-08"]}
    ambiguous._result.hits = []
    answer = Answerer(settings, ambiguous, MockLLM()).ask("Que dit l'article 5 ?")  # type: ignore[arg-type]
    rendered.append(format_answer(answer))
    for fault in ("missing_citation", "bad_json"):  # refused after generation
        llm = MockLLM(fault=fault)  # type: ignore[arg-type]
        answer = Answerer(settings, StubRetriever(pair, score=0.9), llm).ask("Durée ?")  # type: ignore[arg-type]
        rendered.append(format_answer(answer, verbose=True))
    return rendered


def test_no_answer_output_contains_todo(tmp_path: Path) -> None:
    rendered = _answers(tmp_path)
    assert len(rendered) == 13
    for text in rendered:
        assert "TODO" not in text, text
    assert any("date de version non vérifiée" in t for t in rendered)
    assert any("تاريخ النسخة غير مؤكد" in t for t in rendered)


# --- sensitive family topics: one line suggesting a lawyer or adoul --------------------------


def family_chunk(number: str, heading: str, language: Language = Language.FR) -> Chunk:
    base = chunk(language, HOURS_FR if language is Language.FR else HOURS_AR, number=number)
    return base.model_copy(
        update={
            "chunk_id": f"code-de-la-famille:{language.value}:art-{number}:p01",
            "counterpart_ids": [],
            "metadata": base.metadata.model_copy(
                update={
                    "law_id": "code-de-la-famille",
                    "law_title_fr": "Code de la famille",
                    "law_title_ar": "مدونة الأسرة",
                    "hierarchy_path_ar": [heading],
                    "fr_version_mismatch": False,
                }
            ),
        }
    )


@pytest.mark.parametrize(
    ("number", "heading"),
    [
        ("78", "الكتاب الثاني: انحلال ميثاق الزوجية وآثاره"),  # divorce
        ("171", "القسم الثاني: الحضانة"),  # custody (its title inside Livre III)
        ("344", "الكتاب السادس: الميراث"),  # inheritance
    ],
)
def test_divorce_custody_and_inheritance_answers_suggest_a_lawyer(
    number: str, heading: str
) -> None:
    settings = Settings(law_aliases=ALIASES)
    fr = Answerer(settings, StubRetriever([family_chunk(number, heading)], score=0.9), MockLLM())  # type: ignore[arg-type]
    answer = fr.ask("Que prévoit la loi ?")
    assert answer.personal_note == (
        "Pour une situation personnelle, un avocat ou un adoul peut vous conseiller."
    )
    assert answer.personal_note in format_answer(answer)
    ar_chunk = family_chunk(number, heading, Language.AR)
    ar = Answerer(settings, StubRetriever([ar_chunk], score=0.9), MockLLM())  # type: ignore[arg-type]
    assert ar.ask("ماذا ينص القانون؟").personal_note == "لحالة شخصية، يمكن استشارة محام أو عدل."


def test_other_answers_have_no_lawyer_line() -> None:
    settings = Settings(law_aliases=ALIASES)
    marriage = family_chunk("4", "الكتاب الأول: الزواج")
    labour = chunk(Language.FR, HOURS_FR)
    for c in (marriage, labour):
        answer = Answerer(settings, StubRetriever([c], score=0.9), MockLLM()).ask("Question ?")  # type: ignore[arg-type]
        assert not answer.refused and answer.personal_note is None


def _arabizi_retriever(french_words: list[str]) -> StubRetriever:
    from morocco_legal_rag.lang.darija import DarijaAnalysis

    retriever = StubRetriever(
        [chunk(Language.AR, HOURS_AR)], score=0.9, corpus=[chunk(Language.FR, HOURS_FR)]
    )
    retriever._result.darija = DarijaAnalysis(
        is_darija=True, is_arabizi=True, french_words=french_words
    )
    return retriever


def test_arabizi_with_french_words_gets_one_french_line_after_the_msa_answer() -> None:
    answerer = Answerer(Settings(), _arabizi_retriever(["heures"]), MockLLM())  # type: ignore[arg-type]
    answer = answerer.ask("ch7al mn heures khasni nkhdem f simana?")
    assert not answer.refused
    assert answer.answer_language is Language.AR
    assert answer.french_note is not None
    assert answer.french_note.startswith("En français (article 184, Code du travail) : « ")
    assert "\n" not in answer.french_note and len(answer.french_note) < 260
    assert answer.french_note in format_answer(answer)


def test_arabizi_without_french_words_has_no_french_line() -> None:
    answerer = Answerer(Settings(), _arabizi_retriever([]), MockLLM())  # type: ignore[arg-type]
    assert answerer.ask("ch7al mn sa3a khasni nkhdem f simana?").french_note is None
    fr = Answerer(Settings(), StubRetriever([chunk(Language.FR, HOURS_FR)], score=0.9), MockLLM())  # type: ignore[arg-type]
    assert fr.ask("Combien d'heures par semaine ?").french_note is None


def test_a_rewritten_question_says_how_it_was_understood() -> None:
    from morocco_legal_rag.generate.answer import understood_as

    retriever = _arabizi_retriever([])
    retriever._result.rewritten = "كم ساعة عمل في الأسبوع؟"
    answer = Answerer(Settings(), retriever, MockLLM()).ask("ch7al mn sa3a f simana?")  # type: ignore[arg-type]
    assert answer.understood_as == "فهمت سؤالك هكذا: كم ساعة عمل في الأسبوع؟"
    assert answer.understood_as in format_answer(answer)
    # A French answer shows the French rewrite when the LLM gave one.
    result = retriever._result
    result.rewrite_fr = "Combien d'heures de travail par semaine ?"
    assert understood_as(result, Language.FR) == (
        "J'ai compris votre question ainsi : Combien d'heures de travail par semaine ?"
    )
    result.rewritten = None
    assert understood_as(result, Language.AR) is None
    plain = Answerer(
        Settings(), StubRetriever([chunk(Language.FR, HOURS_FR)], score=0.9), MockLLM()
    )  # type: ignore[arg-type]
    assert plain.ask("Combien d'heures par semaine ?").understood_as is None
