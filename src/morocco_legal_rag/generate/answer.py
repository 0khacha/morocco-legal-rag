"""Answer a question: retrieve, refuse when unsupported, generate, enforce citations.

Flow:

1. Retrieve (:class:`~morocco_legal_rag.retrieve.search.Retriever`).
2. Refuse before generating when nothing was retrieved, or when no article was named and
   the top rerank score is under ``refusal_threshold``: a question about a nearby domain
   that is not indexed (:mod:`~morocco_legal_rag.generate.scope`) gets "this seems to be
   about <domain>, not in my sources yet; I cover <indexed laws>", a Darija question
   "please rephrase in MSA or French" (Arabic + French), any other "not found in the
   texts". A strong out-of-scope match also refuses when the top score is under
   ``scope_confident_score`` (no confident in-scope hit).
3. Generate with the LLM provider; check the output (:mod:`~morocco_legal_rag.generate.enforce`).
4. On a violation, retry once with the list of violations; if the retry fails too, refuse.
5. When the model gives no response (quota, timeout, outage), or there is no model (no
   key), an extractive fallback quotes the best excerpt instead, under the same checks, and
   the answer carries a notice saying so (``Answer.notice``).

The answer language is French for a French question and Modern Standard Arabic for an
Arabic or Darija one. Quotes and sources are always shown as printed, with each cited
text's version date and a warning when a cited French text may be outdated.
"""

from __future__ import annotations

import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Literal

from morocco_legal_rag.article_ref import split_article_key
from morocco_legal_rag.config import Settings
from morocco_legal_rag.generate.enforce import Checked, CheckedParagraph, check_output
from morocco_legal_rag.generate.llm import (
    Excerpt,
    GenerationRequest,
    LLMProvider,
    LLMStopError,
    LLMUnavailableError,
)
from morocco_legal_rag.generate.prompt import build_request, retry_request
from morocco_legal_rag.generate.scope import Scope, ScopeMatch
from morocco_legal_rag.retrieve.laws import FrenchName, load_french_names, load_personal_case
from morocco_legal_rag.retrieve.search import Retriever, SearchResult
from morocco_legal_rag.schemas import Chunk, Language

log = logging.getLogger(__name__)

RefusalKind = Literal[
    "not_found",
    "rephrase",
    "out_of_scope",
    "which_law",
    "uncited",
    "model_refused",
    "unavailable",
]

MAX_ATTEMPTS = 2
MAX_EXCERPTS = 6
# Excerpts added because a retrieved article came only in the other language (see
# with_counterparts): an Arabic answer then has the Arabic text to quote, and the reverse.
MAX_COUNTERPARTS = 2

REPHRASE = (
    "هل يمكنك إعادة صياغة سؤالك باللغة العربية الفصحى أو بالفرنسية؟\n"
    "Pourriez-vous reformuler votre question en arabe standard ou en français ?"
)
MESSAGES: dict[str, dict[Language, str]] = {
    "not_found": {
        Language.FR: "Je n'ai pas trouvé, dans les textes disponibles, de disposition qui "
        "réponde à cette question.",
        Language.AR: "لم أجد في النصوص المتوفرة مقتضى يجيب عن هذا السؤال.",
    },
    "out_of_scope": {
        Language.FR: "Cette question semble relever {domain_de}, qui ne fait pas encore partie "
        "de mes sources. Je couvre actuellement : {laws}.",
        Language.AR: "يبدو أن هذا السؤال يتعلق بـ{domain}، وهو ليس ضمن مصادري بعد. "
        "أغطي حاليا: {laws}.",
    },
    "which_law": {
        Language.FR: "Plusieurs textes ont un article {number} : {laws}. Duquel parlez-vous ?",
        Language.AR: "توجد المادة {number} في أكثر من نص: {laws}. أي نص تقصد؟",
    },
    "uncited": {
        Language.FR: "Je n'ai pas pu formuler une réponse dont chaque affirmation s'appuie sur "
        "une citation exacte du texte. Articles les plus proches de la question :",
        Language.AR: "تعذر علي صياغة جواب تستند كل فقرة منه إلى اقتباس حرفي من النص. "
        "المواد الأقرب إلى السؤال:",
    },
    "unavailable": {
        Language.FR: "Le service de rédaction des réponses est indisponible pour le moment. "
        "Réessayez plus tard. Articles les plus proches de la question :",
        Language.AR: "خدمة صياغة الأجوبة غير متاحة حاليا. حاول لاحقا. المواد الأقرب إلى السؤال:",
    },
    "model_refused": {
        Language.FR: "Les articles trouvés ne permettent pas de répondre à cette question. "
        "Articles les plus proches :",
        Language.AR: "لا تسمح المواد التي تم العثور عليها بالإجابة عن هذا السؤال. المواد الأقرب:",
    },
    "understood_as": {
        Language.FR: "J'ai compris votre question ainsi : {question}",
        Language.AR: "فهمت سؤالك هكذا: {question}",
    },
    "personal_case": {
        Language.FR: "Pour une situation personnelle, un avocat ou un adoul peut vous conseiller.",
        Language.AR: "لحالة شخصية، يمكن استشارة محام أو عدل.",
    },
    "extractive": {
        Language.FR: "Réponse extractive : service de génération indisponible. Les passages "
        "ci-dessous sont cités tels quels.",
        Language.AR: "جواب مقتبس: خدمة صياغة الأجوبة غير متاحة حاليا. الفقرات أدناه منقولة "
        "حرفيا من النص.",
    },
    "disclaimer": {
        Language.FR: "Information juridique générale, pas un avis juridique. Seul le texte "
        "publié au Bulletin officiel fait foi.",
        Language.AR: "معلومات قانونية عامة وليست استشارة قانونية. وحده النص المنشور في "
        "الجريدة الرسمية هو المعتمد.",
    },
}


@dataclass(frozen=True)
class Source:
    """A cited (or, for a refusal, a nearby) text."""

    number: int
    chunk_id: str
    law_title: str
    article_number: str
    language: Language
    version_date: date | str
    pages: tuple[int, int]
    printed_quote: str | None
    stale_french: bool
    authoritative_for: str | None = None  # the French chunk this Arabic text backs
    see_also_for: str | None = None  # the cited chunk this related article is listed for
    more_quotes: list[str] = field(default_factory=list)  # other spans cited from this text


@dataclass(frozen=True)
class AnswerParagraph:
    """A paragraph of the answer and the numbers of the sources it cites."""

    text: str
    sources: list[int]
    quotes: list[str]  # printed spans, in citation order
    chunk_ids: list[str] = field(default_factory=list)  # the text of each quote


@dataclass(frozen=True)
class Attempt:
    """One generation attempt and why it was rejected (if it was)."""

    number: int
    violations: list[str]
    raw_output: str


@dataclass
class Answer:
    """The final answer (or refusal) to a question."""

    question: str
    answer_language: Language
    is_darija: bool
    refused: bool
    refusal_kind: RefusalKind | None = None
    message: str | None = None
    paragraphs: list[AnswerParagraph] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    attempts: list[Attempt] = field(default_factory=list)
    retrieval: SearchResult | None = None
    disclaimer: str = ""
    scope_domain: str | None = None  # the out-of-scope domain, for an out_of_scope refusal
    personal_note: str | None = None  # divorce, custody, inheritance: see a lawyer or adoul
    # An Arabizi question with French words in it: one line from the French text, after MSA.
    french_note: str | None = None
    # How the question was understood, when a rewrite was searched (shown before the answer).
    understood_as: str | None = None
    # Why the extractive fallback wrote the answer: "no_model" (no key) or "unavailable".
    fallback: Literal["no_model", "unavailable"] | None = None
    notice: str | None = None  # shown above the answer when ``fallback`` is set
    # Writing and checking the answer (model calls, citation checks, retry), when there was one.
    generation_ms: float | None = None


def _opening(text: str, limit: int = 160) -> str:
    """The first sentence of a printed text, cut at a word under ``limit`` characters."""
    first = " ".join(text.split())
    for end in (". ", " ; ", "; ", " : "):
        if end in first:
            first = first.split(end, 1)[0]
            break
    if len(first) <= limit:
        return first.rstrip(".")
    return first[:limit].rsplit(" ", 1)[0] + "…"


def searched_rewrites(result: SearchResult) -> list[str]:
    """Verbose lines: the rewrites searched (the first is the "understood as" line).

    The lexicon rewrite is listed apart when an LLM rewrite was searched instead of it.
    """
    if not result.rewritten:
        return ["- rewritten query: none"]
    kinds = f" ({', '.join(result.rewrite_kinds)})" if result.rewrite_kinds else ""
    lines = [f"- rewritten query (searched): {result.rewritten}{kinds}"]
    lines += [f"- also searched: {q}" for q in result.rewrite_queries[1:]]
    lexicon = result.darija.rewritten
    if lexicon and lexicon not in (result.rewritten, *result.rewrite_queries):
        lines.append(f"- lexicon rewrite (not searched): {lexicon}")
    return lines


def understood_as(result: SearchResult, language: Language) -> str | None:
    """The "J'ai compris votre question ainsi : ..." line when a rewrite was searched.

    A French answer shows the French rewrite when there is one (an LLM rewrite), otherwise
    the rewrite as searched; an Arabic answer shows the MSA rewrite.
    """
    if not result.rewritten:
        return None
    if language is Language.FR:
        return MESSAGES["understood_as"][language].format(
            question=result.rewrite_fr or result.rewritten
        )
    return MESSAGES["understood_as"][language].format(question=result.rewritten)


_LIST_MARKER = re.compile(r"^([-*+]|\d+[.)])(?=\s)")


def blockquote(quote: str) -> list[str]:
    """Markdown lines quoting ``quote`` under a numbered source, list markers escaped.

    A quote extended through a list keeps its line breaks; a line starting with "-" or
    "1." would otherwise end the blockquote and start a Markdown list.
    """
    lines = [line.strip() for line in quote.splitlines() if line.strip()]
    return [
        "   > " + _LIST_MARKER.sub(lambda m: m.group(1)[:-1] + "\\" + m.group(1)[-1], line)
        for line in lines
    ]


def _add_quote(sources: list[Source], index: int, printed: str) -> None:
    """Show another span cited from ``sources[index]``, unless a shown span contains it."""
    source = sources[index]
    shown = [q for q in (source.printed_quote, *source.more_quotes) if q]
    if any(printed in q for q in shown):
        return
    if source.printed_quote and source.printed_quote in printed:
        # The new span contains the first one (Source is frozen: replaced in the list).
        sources[index] = replace(source, printed_quote=printed)
        return
    source.more_quotes[:] = [*(q for q in source.more_quotes if q not in printed), printed]


def de_phrase(phrase: str) -> str:
    """French "de" before ``phrase``, contracted: de + le -> du, de + les -> des."""
    for article, contracted in (("le ", "du "), ("les ", "des ")):
        if phrase.startswith(article):
            return contracted + phrase[len(article) :]
        if phrase.startswith(article.capitalize()):
            return contracted.capitalize() + phrase[len(article) :]
    return "de " + phrase


def answer_language(question: str, is_darija: bool) -> Language:
    """French for a mostly-Latin question, Modern Standard Arabic otherwise."""
    if is_darija:
        return Language.AR
    arabic = sum(1 for c in question if c.isalpha() and "ARABIC" in unicodedata.name(c, ""))
    latin = sum(1 for c in question if c.isalpha() and "LATIN" in unicodedata.name(c, ""))
    return Language.FR if latin > arabic else Language.AR


class Answerer:
    """Answers questions with retrieval, an LLM provider and citation enforcement."""

    def __init__(
        self,
        settings: Settings,
        retriever: Retriever,
        llm: LLMProvider,
        fallback: LLMProvider | None = None,
    ) -> None:
        """Use an open retriever and a provider; load the scope file if there is one.

        Args:
            settings: Runtime settings.
            retriever: An open retriever.
            llm: The answer model.
            fallback: The extractive answerer used when ``llm`` gives no response, with a
                notice; ``llm`` itself when there is no model (every answer has the notice).
                None (evaluations): such a question is refused (``unavailable``), and a
                spent daily quota stops the run (:class:`LLMStopError`).
        """
        self.settings = settings
        self.retriever = retriever
        self.llm = llm
        self.fallback = fallback
        self._language = Language.AR
        self.laws = indexed_laws(retriever)
        self.french_names = load_french_names(settings.law_aliases)
        self.personal_case = load_personal_case(settings.law_aliases)
        path = settings.scope_file
        self.scope = Scope.load(path, set(self.laws)) if path and path.is_file() else None

    def scope_match(self, question: str, result: SearchResult) -> ScopeMatch | None:
        """The out-of-scope domain the question matches, unless an article is named.

        An LLM rewrite (its MSA and French queries) is checked too, and the strongest match
        kept (ties: the question as typed): domain terms are written in MSA and French, so
        a Darija or Arabizi question often matches only through its rewrite. Lexicon
        rewrites, only partly translated, are not checked.
        """
        if self.scope is None or any(h.lookup for h in result.hits):
            return None
        texts = [question]
        if "llm" in result.rewrite_kinds:
            texts += result.rewrite_queries
        best: ScopeMatch | None = None
        for text in texts:
            match = self.scope.match(text)
            if match is not None and (best is None or match.score > best.score):
                best = match
        return best

    def scope_blocks(self, match: ScopeMatch | None, result: SearchResult) -> bool:
        """A strong match with no confident in-scope hit refuses whatever the threshold."""
        top = result.top_score
        return (
            match is not None
            and match.strong
            and (top is None or top < self.settings.scope_confident_score)
        )

    def found_enough(self, result: SearchResult) -> bool:
        """Whether retrieval found what an answer may rest on (the refusal gate passes).

        The scope check and the model may still refuse.
        """
        if not result.hits or result.ambiguous_articles:
            return False
        if any(h.lookup for h in result.hits):
            return True
        return result.top_score is not None and result.top_score >= self.settings.refusal_threshold

    def ask(self, question: str) -> Answer:
        """Answer ``question`` (see the module docstring for the flow)."""
        return self.answer(question, self.retriever.search(question))

    def answer(self, question: str, result: SearchResult) -> Answer:
        """Answer ``question`` from an existing search result."""
        language = answer_language(question, result.darija.is_darija)
        self._language = language
        answer = Answer(
            question=question,
            answer_language=language,
            is_darija=result.darija.is_darija,
            refused=False,
            retrieval=result,
            disclaimer=MESSAGES["disclaimer"][language],
            understood_as=understood_as(result, language),
        )
        if result.ambiguous_articles:
            return self._ask_which_law(answer, result.ambiguous_articles)
        looked_up = any(h.lookup for h in result.hits)
        weak = result.top_score is None or result.top_score < self.settings.refusal_threshold
        gated = not result.hits or (not looked_up and weak)
        match = self.scope_match(question, result)
        if match is not None and (gated or self.scope_blocks(match, result)):
            return self._refuse_out_of_scope(answer, match)
        if gated:
            kind: RefusalKind = "rephrase" if result.darija.is_darija else "not_found"
            return self._refuse(answer, kind, [])

        chunks = with_counterparts([h.chunk for h in result.hits], language, self.retriever.chunks)
        excerpts = _excerpts(chunks, self.french_names, limit=MAX_EXCERPTS + MAX_COUNTERPARTS)
        request = build_request(question, excerpts, language)
        started = time.perf_counter()
        try:
            return self._write(answer, request, excerpts)
        finally:
            answer.generation_ms = (time.perf_counter() - started) * 1000.0

    def _write(self, answer: Answer, request: GenerationRequest, excerpts: list[Excerpt]) -> Answer:
        """The model's answer, or the extractive one when there is no model or it is down."""
        if self.fallback is not None and self.llm is self.fallback:
            return self._extractive(answer, request, excerpts, "no_model")
        try:
            return self._generate(answer, request, excerpts, self.llm)
        except (LLMUnavailableError, LLMStopError) as error:
            if self.fallback is None:
                if isinstance(error, LLMStopError):
                    raise
                return self._refuse(answer, "unavailable", excerpts)
            log.warning("answer model unavailable, extractive fallback: %s", error)
            return self._extractive(answer, request, excerpts, "unavailable")

    def _extractive(
        self,
        answer: Answer,
        request: GenerationRequest,
        excerpts: list[Excerpt],
        reason: Literal["no_model", "unavailable"],
    ) -> Answer:
        """The fallback's answer, with the notice that no model wrote it."""
        assert self.fallback is not None
        answer.fallback = reason
        answer.notice = MESSAGES["extractive"][answer.answer_language]
        return self._generate(answer, request, excerpts, self.fallback)

    def _generate(
        self,
        answer: Answer,
        request: GenerationRequest,
        excerpts: list[Excerpt],
        llm: LLMProvider,
    ) -> Answer:
        """Generate with ``llm``, retrying once on a violation; refuse if both fail.

        Raises:
            LLMUnavailableError: No output at all (not a bad answer, so no retry).
            LLMStopError: The provider will not answer again soon.
        """
        language = answer.answer_language
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                raw = llm.generate(request)
            except (LLMUnavailableError, LLMStopError) as error:
                answer.attempts.append(Attempt(attempt, [f"unavailable: {error}"], ""))
                raise
            checked = check_output(raw, excerpts, language)
            answer.attempts.append(Attempt(attempt, list(checked.violations), raw))
            if checked.refuse:
                return self._refuse(answer, "model_refused", excerpts)
            if checked.ok:
                return self._accept(answer, checked, excerpts)
            request = retry_request(request, checked.violations)
        return self._refuse(answer, "uncited", excerpts)

    def _refuse(self, answer: Answer, kind: RefusalKind, excerpts: list[Excerpt]) -> Answer:
        answer.refused = True
        answer.refusal_kind = kind
        answer.message = REPHRASE if kind == "rephrase" else MESSAGES[kind][answer.answer_language]
        # Nearby articles, without any claim: one source per article, Arabic first.
        seen: set[str] = set()
        for excerpt in sorted(excerpts, key=lambda e: e.language is not Language.AR):
            if excerpt.article_number not in seen:
                seen.add(excerpt.article_number)
                answer.sources.append(self._source(len(answer.sources) + 1, excerpt, None))
        return answer

    def _ask_which_law(self, answer: Answer, ambiguous: dict[str, list[str]]) -> Answer:
        """A bare "article N" that several laws have: ask which law, listing them."""
        language = answer.answer_language
        key: Literal["fr", "ar"] = "fr" if language is Language.FR else "ar"
        separator = "، " if key == "ar" else ", "
        answer.refused = True
        answer.refusal_kind = "which_law"
        answer.message = "\n".join(
            MESSAGES["which_law"][language].format(
                number=number,
                laws=separator.join(self.laws.get(law, {}).get(key, law) for law in laws),
            )
            for number, laws in ambiguous.items()
        )
        return answer

    def _refuse_out_of_scope(self, answer: Answer, match: ScopeMatch) -> Answer:
        language = answer.answer_language
        key: Literal["fr", "ar"] = "fr" if language is Language.FR else "ar"
        laws = [titles[key] for titles in self.laws.values()]
        answer.refused = True
        answer.refusal_kind = "out_of_scope"
        answer.scope_domain = match.domain.id
        answer.message = MESSAGES["out_of_scope"][language].format(
            domain=match.domain.name[key],
            domain_de=de_phrase(match.domain.name[key]),
            laws=("، " if key == "ar" else ", ").join(laws),
        )
        return answer

    def _accept(self, answer: Answer, checked: Checked, excerpts: list[Excerpt]) -> Answer:
        numbers: dict[str, int] = {}
        for paragraph in checked.paragraphs:
            answer.paragraphs.append(self._paragraph(answer, paragraph, numbers))
        for source in answer.sources:
            if source.stale_french:
                answer.warnings.append(_stale_warning(source, answer.answer_language))
        if answer.answer_language is Language.FR:
            self._add_arabic_counterparts(answer)
        self._add_see_also(answer)
        if answer.answer_language is Language.FR:
            self._note_no_french(answer)
        if self._cites_personal_case(answer):
            answer.personal_note = MESSAGES["personal_case"][answer.answer_language]
        answer.french_note = self._french_note(answer)
        return answer

    def _french_note(self, answer: Answer) -> str | None:
        """For Arabizi mixing in French words: the opening of the first cited article in French.

        The answer stays in MSA (the language of the authoritative text); this one line,
        printed French text, helps a reader who wrote "congé" or "préavis".
        """
        darija = answer.retrieval.darija if answer.retrieval else None
        if darija is None or not darija.is_arabizi or not darija.french_words:
            return None
        for source in answer.sources:
            if source.printed_quote is None:
                continue  # listed, not cited
            chunk = self.retriever.chunks[source.chunk_id]
            ids = [chunk.chunk_id] + [
                c for c in [chunk.aligned_counterpart_id, *chunk.counterpart_ids] if c
            ]
            for chunk_id in ids:
                french = self.retriever.chunks.get(chunk_id)
                if french is None or french.metadata.language is not Language.FR:
                    continue
                meta = french.metadata
                return (
                    f"En français (article {meta.article_number}, {meta.law_title_fr}) : "
                    f"« {_opening(french.text)} »"
                )
        return None

    def _cites_personal_case(self, answer: Answer) -> bool:
        """An answer quotes an article from a sensitive part (divorce, custody, inheritance)."""
        for source in answer.sources:
            if source.printed_quote is None:
                continue  # listed, not cited
            meta = self.retriever.chunks[source.chunk_id].metadata
            headings = self.personal_case.get(meta.law_id, [])
            if any(h.startswith(p) for h in meta.hierarchy_path_ar for p in headings):
                return True
        return False

    def _add_see_also(self, answer: Answer) -> None:
        """List the related articles (e.g. decree articles) of every cited article.

        "See also" only: no quote and no claim, like the Arabic counterpart of a French
        source. The text in the answer language is listed when there is one, else Arabic.
        """
        listed = {s.chunk_id for s in answer.sources}
        for source in [s for s in answer.sources if s.see_also_for is None]:
            for key in self.retriever.chunks[source.chunk_id].metadata.related_ids:
                chunk = self._related_chunk(key, answer.answer_language)
                if chunk is None or chunk.chunk_id in listed:
                    continue
                listed.add(chunk.chunk_id)
                answer.sources.append(
                    replace(
                        self._source(len(answer.sources) + 1, _excerpts([chunk])[0], None),
                        see_also_for=source.chunk_id,
                    )
                )

    def _related_chunk(self, key: str, language: Language) -> Chunk | None:
        """The first part of related article ``key`` (law:number), in ``language`` if indexed."""
        law_id, number = split_article_key(key)
        parts = [
            c
            for c in self.retriever.chunks.values()
            if c.metadata.law_id == law_id and c.metadata.article_number == number
        ]
        parts.sort(key=lambda c: (c.metadata.language is not language, c.part))
        return parts[0] if parts else None

    def _note_no_french(self, answer: Answer) -> None:
        """A French answer citing a text that has no indexed French version says so."""
        with_french = {
            c.metadata.law_id
            for c in self.retriever.chunks.values()
            if c.metadata.language is Language.FR
        }
        noted: set[str] = set()
        for source in answer.sources:
            law_id = self.retriever.chunks[source.chunk_id].metadata.law_id
            if law_id in with_french or law_id in noted:
                continue
            noted.add(law_id)
            title = self.laws.get(law_id, {}).get("fr", law_id)
            answer.warnings.append(
                f"Aucune version française de « {title} » n'est indexée : le texte arabe est cité."
            )

    def _add_arabic_counterparts(self, answer: Answer) -> None:
        """List the Arabic text of every cited French article, as the authoritative text.

        Done for every French source, flagged or not: the stale-French flag comes from
        footnotes and can miss an amendment.
        """
        listed = {s.chunk_id for s in answer.sources}
        for source in list(answer.sources):
            if source.language is not Language.FR:
                continue
            for counterpart in self.retriever.chunks[source.chunk_id].counterpart_ids:
                chunk = self.retriever.chunks.get(counterpart)
                if chunk is None or counterpart in listed:
                    continue
                listed.add(counterpart)
                answer.sources.append(
                    replace(
                        self._source(len(answer.sources) + 1, _excerpts([chunk])[0], None),
                        authoritative_for=source.chunk_id,
                    )
                )

    def _paragraph(
        self, answer: Answer, paragraph: CheckedParagraph, numbers: dict[str, int]
    ) -> AnswerParagraph:
        text = paragraph.text
        cited: list[int] = []
        for citation in paragraph.citations:
            chunk_id = citation.excerpt.chunk_id
            if chunk_id not in numbers:
                numbers[chunk_id] = len(numbers) + 1
                answer.sources.append(
                    self._source(numbers[chunk_id], citation.excerpt, citation.printed)
                )
            else:
                _add_quote(answer.sources, numbers[chunk_id] - 1, citation.printed)
            if numbers[chunk_id] not in cited:
                cited.append(numbers[chunk_id])
            text = text.replace(citation.quote, citation.printed)  # show the printed text
        return AnswerParagraph(
            text,
            cited,
            [c.printed for c in paragraph.citations],
            [c.excerpt.chunk_id for c in paragraph.citations],
        )

    def _source(self, number: int, excerpt: Excerpt, printed: str | None) -> Source:
        chunk = self.retriever.chunks[excerpt.chunk_id]
        meta = chunk.metadata
        return Source(
            number=number,
            chunk_id=chunk.chunk_id,
            law_title=(meta.law_title_ar if self._language is Language.AR else meta.law_title_fr)
            or excerpt.law_title,
            article_number=meta.article_number,
            language=meta.language,
            version_date=meta.version_date,
            pages=(meta.page_start, meta.page_end),
            printed_quote=printed,
            stale_french=excerpt.stale_french,
        )


def with_counterparts(
    chunks: list[Chunk], language: Language, store: dict[str, Chunk]
) -> list[Chunk]:
    """The first excerpts, then the answer-language text of those that came only in the other.

    Retrieval may bring an article only in the other language (its French text for an Arabic
    question, or the reverse). The same passage in the answer language is added after the
    retrieved excerpts, so the answer can quote it, for at most ``MAX_COUNTERPARTS``
    articles, best ranked first. The retrieved excerpts keep their order, so the extractive
    answer (the first excerpt in the answer language) changes only when there was none. An
    outdated French text is never added (retrieval already adds the Arabic text of an
    outdated French hit).
    """
    unique = list({c.chunk_id: c for c in chunks}.values())[:MAX_EXCERPTS]
    present = {c.chunk_id for c in unique}
    added: list[Chunk] = []
    for chunk in unique:
        if len(added) >= MAX_COUNTERPARTS:
            break
        if chunk.metadata.language is language:
            continue
        other = chunk.aligned_counterpart_id or next(iter(chunk.counterpart_ids), None)
        counterpart = store.get(other) if other else None
        if (
            counterpart is None
            or counterpart.chunk_id in present
            or counterpart.metadata.language is not language
            or (language is Language.FR and counterpart.metadata.fr_version_mismatch)
        ):
            continue
        added.append(counterpart)
        present.add(counterpart.chunk_id)
    return unique + added


def _excerpts(
    chunks: list[Chunk],
    names: dict[str, FrenchName] | None = None,
    *,
    limit: int = MAX_EXCERPTS,
) -> list[Excerpt]:
    unique = list({c.chunk_id: c for c in chunks}.values())[:limit]
    names = names or {}
    return [
        Excerpt(
            number=i,
            chunk_id=c.chunk_id,
            language=c.metadata.language,
            article_number=c.metadata.article_number,
            law_title=(c.metadata.law_title_ar if c.metadata.language is Language.AR else None)
            or c.metadata.law_title_fr
            or c.metadata.law_id,
            text=c.text,
            stale_french=c.metadata.language is Language.FR and c.metadata.fr_version_mismatch,
            law_of_fr=names[c.metadata.law_id].of if c.metadata.law_id in names else None,
        )
        for i, c in enumerate(unique, start=1)
    ]


UNKNOWN_VERSION = {
    Language.FR: "date de version non vérifiée",
    Language.AR: "تاريخ النسخة غير مؤكد",
}


def version_label(version_date: date | str | None, language: Language) -> str:
    """How an answer shows a text's version date: "version du 2026-07-16" / "صيغة 2026-07-16".

    A date that is unknown or not verified yet (``TODO:verify`` in the manifest) is never
    shown as such: the answer says the version date is not verified.
    """
    if not isinstance(version_date, date):
        return UNKNOWN_VERSION[language]
    return f"صيغة {version_date}" if language is Language.AR else f"version du {version_date}"


def _stale_warning(source: Source, language: Language) -> str:
    version = version_label(source.version_date, language)
    if language is Language.AR:
        return (
            f"تنبيه: النص الفرنسي للمادة {source.article_number} ({version}) "
            "قد لا يتضمن التعديلات اللاحقة؛ النص العربي هو المعتمد."
        )
    return (
        f"Attention : le texte français de l'article {source.article_number} ({version}) "
        "peut ne pas intégrer les modifications ultérieures ; le texte "
        "arabe fait foi."
    )


def format_answer(answer: Answer, *, verbose: bool = False) -> str:
    """Markdown rendering of an answer, with sources and warnings."""
    is_ar = answer.answer_language is Language.AR
    labels = (
        {"q": "السؤال", "a": "الجواب", "s": "المصادر", "w": "تنبيهات"}
        if is_ar
        else {
            "q": "Question",
            "a": "Réponse",
            "s": "Sources",
            "w": "Avertissements",
        }
    )
    lines = [f"**{labels['q']}:** {answer.question}", ""]
    if answer.understood_as:
        lines += [f"_{answer.understood_as}_", ""]
    lines += [f"**{labels['a']}:**", ""]
    if answer.notice:
        lines += [f"> {answer.notice}", ""]
    if answer.refused:
        lines += [answer.message or "", ""]
    for paragraph in answer.paragraphs:
        refs = "".join(f"[{n}]" for n in paragraph.sources)
        lines += [f"{paragraph.text} {refs}", ""]
    if answer.warnings:
        lines += [f"**{labels['w']}:**", ""] + [f"- {w}" for w in answer.warnings] + [""]
    if answer.sources:
        lines += [f"**{labels['s']}:**", ""]
        for s in answer.sources:
            lang = "texte arabe" if s.language is Language.AR else "texte français"
            if is_ar:
                lang = "النص العربي" if s.language is Language.AR else "النص الفرنسي"
            pages = (
                f"p. {s.pages[0]}" if s.pages[0] == s.pages[1] else f"pp. {s.pages[0]}-{s.pages[1]}"
            )
            article = f"المادة {s.article_number}" if is_ar else f"article {s.article_number}"
            if s.authoritative_for is not None:
                lang = "النص العربي المعتمد" if is_ar else "texte arabe, qui fait foi"
            if s.see_also_for is not None:
                lang = f"{'انظر أيضا' if is_ar else 'voir aussi'}, {lang}"
            line = (
                f"{s.number}. {s.law_title}, {article} ({lang}, "
                f"{version_label(s.version_date, answer.answer_language)}, "
                f"{pages}) `{s.chunk_id}`"
            )
            if s.stale_french:
                line += " ⚠"
            lines.append(line)
            if s.printed_quote:
                lines += blockquote(s.printed_quote)
            for quote in s.more_quotes:
                lines += ["   >", *blockquote(quote)]
        lines.append("")
    if answer.personal_note:
        lines += [answer.personal_note, ""]
    if answer.french_note:
        lines += [answer.french_note, ""]
    lines += [f"_{answer.disclaimer}_", ""]
    if verbose:
        r = answer.retrieval
        if r is not None:
            lines += [
                "<details><summary>Retrieval and generation</summary>",
                "",
                f"- is_darija: {answer.is_darija}; is_arabizi: {r.darija.is_arabizi}; "
                f"script: {r.script}; BM25 on: {', '.join(r.bm25_languages)}; "
                f"named articles: {', '.join(r.article_refs) or 'none'}",
                *searched_rewrites(r),
                f"- top rerank score: {'-' if r.top_score is None else f'{r.top_score:.3f}'}",
                "- latency (ms): " + ", ".join(f"{k} {v:.0f}" for k, v in r.timings_ms.items()),
                f"- retrieved: {', '.join(h.chunk.chunk_id for h in r.hits) or 'none'}",
            ]
        for attempt in answer.attempts:
            status = (
                "accepted"
                if not attempt.violations
                else "rejected: " + "; ".join(attempt.violations)
            )
            lines.append(f"- attempt {attempt.number}: {status}")
        if answer.refusal_kind:
            lines.append(f"- refusal: {answer.refusal_kind}")
        lines += ["", "</details>", ""]
    return "\n".join(lines)


def indexed_laws(retriever: Retriever) -> dict[str, dict[str, str]]:
    """The laws in the index (law id -> French and Arabic title), in first-seen order."""
    laws: dict[str, dict[str, str]] = {}
    for chunk in retriever.chunks.values():
        meta = chunk.metadata
        titles = laws.setdefault(meta.law_id, {"fr": meta.law_id, "ar": meta.law_id})
        if meta.law_title_fr:
            titles["fr"] = meta.law_title_fr
        if meta.law_title_ar:
            titles["ar"] = meta.law_title_ar
    return laws
