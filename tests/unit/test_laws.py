"""Law-aware article lookup: named laws, bare article queries, ambiguity across laws."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_generate import chunk

from morocco_legal_rag.article_ref import find_article_refs
from morocco_legal_rag.config import Settings
from morocco_legal_rag.generate.answer import Answerer
from morocco_legal_rag.generate.llm import MockLLM
from morocco_legal_rag.index.models import HashEmbedder, OverlapReranker
from morocco_legal_rag.lang.darija import DarijaAnalysis
from morocco_legal_rag.retrieve.laws import LawAliases, is_bare_article_query
from morocco_legal_rag.retrieve.search import Candidates, Retriever
from morocco_legal_rag.schemas import Chunk, Language

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parents[2]
ALIASES = {
    "code-du-travail": ["code du travail", "مدونة الشغل"],
    "code-de-la-famille": ["code de la famille", "مدونة الأسرة"],
    "doc": ["DOC", "الالتزامات والعقود"],
}
PROBATION = "La période d'essai des cadres est fixée à trois mois pour le contrat de travail."
MARRIAGE = "Le mariage est un pacte fondé sur le consentement mutuel des deux époux."


def law_chunk(law_id: str, number: str, text: str, title_fr: str, title_ar: str) -> Chunk:
    base = chunk(Language.FR, text, number=number)
    return base.model_copy(
        update={
            "chunk_id": f"{law_id}:fr:art-{number}:p01",
            "counterpart_ids": [],
            "metadata": base.metadata.model_copy(
                update={"law_id": law_id, "law_title_fr": title_fr, "law_title_ar": title_ar}
            ),
        }
    )


CHUNKS = [
    law_chunk("code-du-travail", "14", PROBATION, "Code du travail", "مدونة الشغل"),
    law_chunk("code-de-la-famille", "14", MARRIAGE, "Code de la famille", "مدونة الأسرة"),
    law_chunk("code-de-la-famille", "20", MARRIAGE, "Code de la famille", "مدونة الأسرة"),
]


@pytest.fixture
def retriever() -> Retriever:
    aliases = LawAliases(ALIASES, {"code-du-travail", "code-de-la-famille"})
    return Retriever(
        Settings(),
        CHUNKS,
        {},
        None,  # type: ignore[arg-type]  # no index search: the queries only name articles
        HashEmbedder(),
        OverlapReranker(),
        law_aliases=aliases,
    )


def search(retriever: Retriever, query: str):  # type: ignore[no-untyped-def]
    refs = [r.number for r in find_article_refs(query)]
    found = Candidates(query, "fr", refs, ["fr"], {}, {}, DarijaAnalysis(is_darija=False))
    return retriever.rerank(found)


def test_named_laws_on_folded_text() -> None:
    aliases = LawAliases(ALIASES)
    assert aliases.named("Que dit l'article 4 du CODE DE LA FAMILLE ?") == ["code-de-la-famille"]
    assert aliases.named("المادة 4 من مدونة الأسرة") == ["code-de-la-famille"]
    assert aliases.named("الفصل 230 من قانون الالتزامات والعقود") == ["doc"]
    assert aliases.named("article 230 du DOC") == ["doc"]
    assert aliases.named("le doc que j'ai signé") == []  # capitals required for "DOC"
    assert LawAliases(ALIASES, {"code-du-travail"}).named("code de la famille") == []


def test_committed_alias_table_names_the_planned_laws() -> None:
    aliases = LawAliases.load(REPO / "data" / "laws" / "aliases.yaml")
    assert aliases.named("article 5 de la loi 09-08") == ["loi-09-08"]
    assert aliases.named("المادة 39 من مدونة الشغل") == ["code-du-travail"]


@pytest.mark.parametrize(
    ("query", "bare"),
    [
        ("Article 14 ?", True),
        ("Que dit l'article 14 ?", True),
        ("ماذا تنص عليه المادة 14؟", True),
        ("المادة 14", True),
        ("Article 14 : la période d'essai des cadres ?", False),
        ("Combien de jours de congé ?", False),  # no reference at all
    ],
)
def test_bare_article_queries(query: str, bare: bool) -> None:
    assert is_bare_article_query(query, find_article_refs(query)) is bare


def test_bare_article_in_two_laws_asks_which_law(retriever: Retriever) -> None:
    result = search(retriever, "Que dit l'article 14 ?")
    assert result.hits == []
    assert result.ambiguous_articles == {"14": ["code-de-la-famille", "code-du-travail"]}
    answer = Answerer(Settings(), retriever, MockLLM()).answer("Que dit l'article 14 ?", result)
    assert answer.refused and answer.refusal_kind == "which_law"
    assert answer.message == (
        "Plusieurs textes ont un article 14 : Code de la famille, Code du travail. "
        "Duquel parlez-vous ?"
    )


def test_article_in_two_laws_with_content_lets_the_reranker_pick(retriever: Retriever) -> None:
    result = search(retriever, "L'article 14 fixe la période d'essai des cadres à combien ?")
    assert {h.chunk.metadata.law_id for h in result.hits} == {"code-du-travail"}
    assert all(h.lookup for h in result.hits)
    answer = Answerer(Settings(), retriever, MockLLM()).answer(result.query, result)
    assert not answer.refused
    assert answer.sources[0].law_title == "Code du travail"  # the answer names the law


def test_a_named_law_restricts_the_lookup(retriever: Retriever) -> None:
    result = search(retriever, "Que dit l'article 14 du code de la famille ?")
    assert result.named_laws == ["code-de-la-famille"]
    assert result.ambiguous_articles == {}
    assert [h.chunk.chunk_id for h in result.hits] == ["code-de-la-famille:fr:art-14:p01"]


def test_an_article_in_one_law_is_looked_up_as_before(retriever: Retriever) -> None:
    result = search(retriever, "Article 20 ?")
    assert result.ambiguous_articles == {}
    assert [h.chunk.chunk_id for h in result.hits] == ["code-de-la-famille:fr:art-20:p01"]


# --- related texts at answer time: "see also", no French version ----------------------------

from test_generate import StubRetriever  # noqa: E402

from morocco_legal_rag.generate.answer import format_answer  # noqa: E402

DECLARATION = "Le responsable du traitement adresse une déclaration préalable à la Commission."
DECREE_AR = "يجب أن يتضمن التصريح المسبق البيانات المتعلقة بهوية المسؤول عن المعالجة وعنوانه."


def decree_chunk() -> Chunk:
    base = chunk(Language.AR, DECREE_AR, number="34")
    return base.model_copy(
        update={
            "chunk_id": "decret-2-09-165:ar:art-34:p01",
            "counterpart_ids": [],
            "metadata": base.metadata.model_copy(
                update={
                    "law_id": "decret-2-09-165",
                    "law_title_fr": "Décret n° 2-09-165",
                    "law_title_ar": "مرسوم رقم 2.09.165",
                    "fr_version_mismatch": True,
                }
            ),
        }
    )


def law_article_5() -> Chunk:
    base = law_chunk("loi-09-08", "5", DECLARATION, "Loi n° 09-08", "القانون رقم 09.08")
    return base.model_copy(
        update={
            "metadata": base.metadata.model_copy(update={"related_ids": ["decret-2-09-165:34"]})
        }
    )


def test_a_cited_law_article_lists_its_decree_articles_as_see_also() -> None:
    retriever = StubRetriever([law_article_5()], score=0.9, corpus=[decree_chunk()])
    answer = Answerer(Settings(), retriever, MockLLM()).ask(  # type: ignore[arg-type]
        "Faut-il déclarer un traitement à la Commission ?"
    )
    assert not answer.refused
    see_also = [s for s in answer.sources if s.see_also_for is not None]
    assert [s.chunk_id for s in see_also] == ["decret-2-09-165:ar:art-34:p01"]
    assert see_also[0].printed_quote is None  # listed, never quoted
    assert see_also[0].see_also_for == "loi-09-08:fr:art-5:p01"
    assert "voir aussi, texte arabe" in format_answer(answer)


def test_a_french_answer_from_an_arabic_only_text_says_so() -> None:
    retriever = StubRetriever([decree_chunk()], score=0.9)
    answer = Answerer(Settings(), retriever, MockLLM()).ask(  # type: ignore[arg-type]
        "Que doit contenir la déclaration préalable ?"
    )
    assert not answer.refused
    assert answer.sources[0].language is Language.AR
    assert answer.warnings == [
        "Aucune version française de « Décret n° 2-09-165 » n'est indexée : le texte arabe "
        "est cité."
    ]


# --- topic words pick the law of an ambiguous article ---------------------------------------

TOPICS = {
    "code-du-travail": ["licenciement", "salaire", "الأجر"],
    "code-de-la-famille": ["garde", "divorce", "الطلاق", "حضانة"],
}


@pytest.fixture
def topical() -> Retriever:
    aliases = LawAliases(ALIASES, {"code-du-travail", "code-de-la-famille"}, TOPICS)
    return Retriever(
        Settings(),
        CHUNKS,
        {},
        None,
        HashEmbedder(),
        OverlapReranker(),
        law_aliases=aliases,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    ("query", "law"),
    [
        ("Article 14 : la garde des enfants ?", "code-de-la-famille"),
        ("المادة 14 الطلاق", "code-de-la-famille"),
        ("Article 14, licenciement ?", "code-du-travail"),
        ("المادة 14 وما يتعلق بالأجر", "code-du-travail"),
    ],
)
def test_topic_words_pick_the_law_without_asking(topical: Retriever, query: str, law: str) -> None:
    result = search(topical, query)
    assert result.ambiguous_articles == {}
    assert {h.chunk.metadata.law_id for h in result.hits} == {law}
    assert all(h.lookup for h in result.hits)


def test_no_signal_still_asks_which_law(topical: Retriever) -> None:
    result = search(topical, "Article 14 ?")
    assert result.hits == []
    assert result.ambiguous_articles == {"14": ["code-de-la-famille", "code-du-travail"]}


def test_committed_alias_table_has_topics_for_each_indexed_law() -> None:
    aliases = LawAliases.load(REPO / "data" / "laws" / "aliases.yaml")
    among = {"code-du-travail", "code-de-la-famille", "loi-09-08"}
    assert aliases.by_topic("المادة 14 الطلاق", among) == ["code-de-la-famille"]
    assert aliases.by_topic("article 14, licenciement", among) == ["code-du-travail"]
    assert aliases.by_topic("article 5 et mes données personnelles", among) == ["loi-09-08"]
    assert aliases.by_topic("Article 14 ?", among) == []
