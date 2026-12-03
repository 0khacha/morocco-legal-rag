"""Answer a question: retrieve, refuse when unsupported, generate, enforce citations.

Flow:

1. Retrieve (:class:`~morocco_legal_rag.retrieve.search.Retriever`).
2. Refuse before generating when nothing was retrieved, or when no article was named and
   the top rerank score is under ``refusal_threshold``: a Darija question gets "please
   rephrase in MSA or French" (Arabic + French), any other "not found in the texts".
3. Generate with the LLM provider; check the output (:mod:`~morocco_legal_rag.generate.enforce`).
4. On a violation, retry once with the list of violations; if the retry fails too, refuse.

The answer language is French for a French question and Modern Standard Arabic for an
Arabic or Darija one. Quotes and sources are always shown as printed, with each cited
text's version date and a warning when a cited French text may be outdated.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Literal

from morocco_legal_rag.config import Settings
from morocco_legal_rag.generate.enforce import Checked, CheckedParagraph, check_output
from morocco_legal_rag.generate.llm import Excerpt, LLMProvider
from morocco_legal_rag.generate.prompt import build_request, retry_request
from morocco_legal_rag.retrieve.search import Retriever, SearchResult
from morocco_legal_rag.schemas import Chunk, Language

RefusalKind = Literal["not_found", "rephrase", "uncited", "model_refused"]

MAX_ATTEMPTS = 2
MAX_EXCERPTS = 6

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
    "uncited": {
        Language.FR: "Je n'ai pas pu formuler une réponse dont chaque affirmation s'appuie sur "
        "une citation exacte du texte. Articles les plus proches de la question :",
        Language.AR: "تعذر علي صياغة جواب تستند كل فقرة منه إلى اقتباس حرفي من النص. "
        "المواد الأقرب إلى السؤال:",
    },
    "model_refused": {
        Language.FR: "Les articles trouvés ne permettent pas de répondre à cette question. "
        "Articles les plus proches :",
        Language.AR: "لا تسمح المواد التي تم العثور عليها بالإجابة عن هذا السؤال. المواد الأقرب:",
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


@dataclass(frozen=True)
class AnswerParagraph:
    """A paragraph of the answer and the numbers of the sources it cites."""

    text: str
    sources: list[int]
    quotes: list[str]  # printed spans, in citation order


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


def answer_language(question: str, is_darija: bool) -> Language:
    """French for a mostly-Latin question, Modern Standard Arabic otherwise."""
    if is_darija:
        return Language.AR
    arabic = sum(1 for c in question if c.isalpha() and "ARABIC" in unicodedata.name(c, ""))
    latin = sum(1 for c in question if c.isalpha() and "LATIN" in unicodedata.name(c, ""))
    return Language.FR if latin > arabic else Language.AR


class Answerer:
    """Answers questions with retrieval, an LLM provider and citation enforcement."""

    def __init__(self, settings: Settings, retriever: Retriever, llm: LLMProvider) -> None:
        """Use an open retriever and a provider."""
        self.settings = settings
        self.retriever = retriever
        self.llm = llm
        self._language = Language.AR

    def ask(self, question: str) -> Answer:
        """Answer ``question`` (see the module docstring for the flow)."""
        result = self.retriever.search(question)
        language = answer_language(question, result.darija.is_darija)
        self._language = language
        answer = Answer(
            question=question,
            answer_language=language,
            is_darija=result.darija.is_darija,
            refused=False,
            retrieval=result,
            disclaimer=MESSAGES["disclaimer"][language],
        )
        looked_up = any(h.lookup for h in result.hits)
        weak = result.top_score is None or result.top_score < self.settings.refusal_threshold
        if not result.hits or (not looked_up and weak):
            kind: RefusalKind = "rephrase" if result.darija.is_darija else "not_found"
            return self._refuse(answer, kind, [])

        excerpts = _excerpts([h.chunk for h in result.hits])
        request = build_request(question, excerpts, language)
        for attempt in range(1, MAX_ATTEMPTS + 1):
            raw = self.llm.generate(request)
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

    def _accept(self, answer: Answer, checked: Checked, excerpts: list[Excerpt]) -> Answer:
        numbers: dict[str, int] = {}
        for paragraph in checked.paragraphs:
            answer.paragraphs.append(self._paragraph(answer, paragraph, numbers))
        for source in answer.sources:
            if source.stale_french:
                answer.warnings.append(_stale_warning(source, answer.answer_language))
        if answer.answer_language is Language.FR:
            self._add_arabic_counterparts(answer)
        return answer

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
            cited.append(numbers[chunk_id])
            text = text.replace(citation.quote, citation.printed)  # show the printed text
        return AnswerParagraph(text, cited, [c.printed for c in paragraph.citations])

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


def _excerpts(chunks: list[Chunk]) -> list[Excerpt]:
    unique = list({c.chunk_id: c for c in chunks}.values())[:MAX_EXCERPTS]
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
        )
        for i, c in enumerate(unique, start=1)
    ]


def _stale_warning(source: Source, language: Language) -> str:
    if language is Language.AR:
        return (
            f"تنبيه: النص الفرنسي للمادة {source.article_number} (صيغة {source.version_date}) "
            "قد لا يتضمن التعديلات اللاحقة؛ النص العربي هو المعتمد."
        )
    return (
        f"Attention : le texte français de l'article {source.article_number} (version du "
        f"{source.version_date}) peut ne pas intégrer les modifications ultérieures ; le texte "
        "arabe fait foi."
    )


def format_answer(answer: Answer, *, verbose: bool = False) -> str:
    """Markdown rendering of an answer, with sources and warnings."""
    is_ar = answer.answer_language is Language.AR
    labels = (
        {"q": "السؤال", "a": "الجواب", "s": "المصادر", "w": "تنبيهات", "v": "صيغة"}
        if is_ar
        else {
            "q": "Question",
            "a": "Réponse",
            "s": "Sources",
            "w": "Avertissements",
            "v": "version du",
        }
    )
    lines = [f"**{labels['q']}:** {answer.question}", "", f"**{labels['a']}:**", ""]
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
            line = (
                f"{s.number}. {s.law_title}, {article} ({lang}, {labels['v']} {s.version_date}, "
                f"{pages}) `{s.chunk_id}`"
            )
            if s.stale_french:
                line += " ⚠"
            lines.append(line)
            if s.printed_quote:
                lines.append(f"   > {s.printed_quote}")
        lines.append("")
    lines += [f"_{answer.disclaimer}_", ""]
    if verbose:
        r = answer.retrieval
        if r is not None:
            lines += [
                "<details><summary>Retrieval and generation</summary>",
                "",
                f"- is_darija: {answer.is_darija}; rewritten query: "
                f"{r.darija.rewritten or 'none'}; script: {r.script}; BM25 on: "
                f"{', '.join(r.bm25_languages)}; "
                f"named articles: {', '.join(r.article_refs) or 'none'}",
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
