"""The scope check: nearby domains that are not indexed, in both directions.

* Out of scope: questions about a non-indexed domain get the out-of-scope refusal.
* In scope: an indexed law is never blocked (a confident hit, a named article, a domain
  whose law is indexed, and every answerable golden question).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from test_generate import HOURS_AR, HOURS_FR, StubRetriever, chunk

from morocco_legal_rag.config import Settings
from morocco_legal_rag.evaluation.golden import load_golden
from morocco_legal_rag.generate.answer import Answerer
from morocco_legal_rag.generate.llm import MockLLM
from morocco_legal_rag.generate.scope import Domain, Scope
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parents[2]
SCOPE_FILE = REPO / "data" / "scope" / "out_of_scope.yaml"

TAX = {
    "id": "fiscalite",
    "name": {"fr": "la fiscalité", "ar": "الضرائب"},
    "law_ids": ["code-general-des-impots"],
    "strong": {"fr": ["impôt sur le revenu", "impôt"], "ar": ["الضريبة"], "darija": ["الضريبة"]},
    "weak": {"fr": ["prélèvement", "brut"], "ar": ["اقتطاع"]},
}


def scope(*domains: dict[str, object], indexed: set[str] | None = None) -> Scope:
    return Scope([Domain.model_validate(d) for d in domains], indexed)


def test_strong_and_weak_terms_with_folded_accents_and_clitics() -> None:
    tax = scope(TAX)
    strong = tax.match("Combien d'IMPOT sur le revenu paie-t-on ?")
    assert strong is not None and strong.strong
    assert strong.terms == ["impôt sur le revenu", "impôt"]
    clitic = tax.match("كم تبلغ بالضريبة على أجري؟")  # بال + ضريبة
    assert clitic is not None and clitic.strong
    assert clitic.score == 2  # listed under ar and darija: counted once
    weak = tax.match("Quel est le prélèvement sur mon salaire ?")
    assert weak is not None and not weak.strong
    two_weak = tax.match("Quel prélèvement sur le brut ?")
    assert two_weak is not None and two_weak.strong
    assert tax.match("Combien de jours de congé payé ?") is None


def test_terms_match_whole_tokens_only() -> None:
    tax = scope(TAX)
    assert tax.match("Les impôtsXYZ ne comptent pas") is None
    assert tax.match("brutalité au travail") is None


def test_a_domain_whose_law_is_indexed_is_switched_off() -> None:
    assert scope(TAX, indexed={"code-general-des-impots"}).match("impôt sur le revenu") is None
    assert scope(TAX, indexed={"code-du-travail"}).match("impôt sur le revenu") is not None


# --- the committed scope file ---------------------------------------------------------------


def test_committed_scope_file_never_strongly_matches_an_answerable_golden_question() -> None:
    # The laws of the manifest are (or are about to be) indexed: their domains are off.
    manifest = yaml.safe_load((REPO / "data" / "manifest.yaml").read_text(encoding="utf-8"))
    committed = Scope.load(SCOPE_FILE, {d["law_id"] for d in manifest["documents"]})
    golden = load_golden(REPO / "data" / "eval" / "golden.yaml")
    strong = {
        e.id: (m.domain.id, m.terms)
        for e in golden.entries
        if e.type != "no_answer" and (m := committed.match(e.question)) and m.strong
    }
    assert strong == {}


@pytest.mark.parametrize(
    ("entry_id", "domain"),
    [
        ("g019", "droit_penal"),
        ("g093", "securite_sociale"),
        ("g094", "fiscalite"),
        ("g096", "fonction_publique"),
        ("g097", "contrats_civils"),
        ("g099", "commerce"),
        # Tuned: terms added after these two got through the evaluation (not held out).
        ("g101", "fonction_publique"),
        ("g111", "fiscalite"),
    ],
)
def test_committed_scope_file_catches_the_close_traps(entry_id: str, domain: str) -> None:
    golden = load_golden(REPO / "data" / "eval" / "golden.yaml")
    entry = next(e for e in golden.entries if e.id == entry_id)
    match = Scope.load(SCOPE_FILE).match(entry.question)
    assert match is not None and match.domain.id == domain and match.strong


def test_committed_scope_file_does_not_take_the_verb_imposer_for_tax() -> None:
    match = Scope.load(SCOPE_FILE).match("Mon employeur m'impose le mardi comme jour de repos.")
    assert match is None or match.domain.id != "fiscalite"


def test_committed_scope_file_lists_the_planned_domains() -> None:
    data = yaml.safe_load(SCOPE_FILE.read_text(encoding="utf-8"))
    ids = {d["id"] for d in data["domains"]}
    assert {
        "fonction_publique",
        "securite_sociale",
        "droit_penal",
        "famille",
        "fiscalite",
        "commerce",
    } <= ids


# --- the answerer ---------------------------------------------------------------------------


@pytest.fixture
def scope_file(tmp_path: Path) -> Path:
    path = tmp_path / "scope.yaml"
    other = {**TAX, "id": "labour", "law_ids": ["code-du-travail"], "strong": {"fr": ["durée"]}}
    path.write_text(
        yaml.safe_dump({"schema_version": 1, "domains": [TAX, other]}, allow_unicode=True),
        encoding="utf-8",
    )
    return path


def answer(question: str, scope_file: Path, *, score: float | None, lookup: bool = False):  # type: ignore[no-untyped-def]
    retriever = StubRetriever(
        [chunk(Language.FR, HOURS_FR), chunk(Language.AR, HOURS_AR)], score=score, lookup=lookup
    )
    settings = Settings(scope_file=scope_file)
    return Answerer(settings, retriever, MockLLM()).ask(question)  # type: ignore[arg-type]


def test_low_score_and_a_match_gives_the_out_of_scope_refusal(scope_file: Path) -> None:
    fr = answer("Combien d'impôt sur le revenu sur mon salaire ?", scope_file, score=0.01)
    assert fr.refused and fr.refusal_kind == "out_of_scope"
    assert fr.scope_domain == "fiscalite"
    assert fr.message == (
        "Cette question semble relever de la fiscalité, qui ne fait pas encore partie de mes "
        "sources. Je couvre actuellement : Code du travail."
    )
    ar = answer("كم الاقتطاع من أجري؟", scope_file, score=0.01)  # a weak match is enough here
    assert ar.refusal_kind == "out_of_scope"
    assert ar.message is not None and "الضرائب" in ar.message and "مدونة الشغل" in ar.message


def test_strong_match_without_a_confident_hit_refuses_above_the_threshold(
    scope_file: Path,
) -> None:
    mid = answer("Combien d'impôt sur le revenu sur mon salaire ?", scope_file, score=0.3)
    assert mid.refusal_kind == "out_of_scope"


def test_indexed_laws_are_never_blocked(scope_file: Path) -> None:
    strong = "Combien d'impôt sur le revenu sur mon salaire ?"
    assert not answer(strong, scope_file, score=0.9).refused  # confident in-scope hit
    assert not answer(strong, scope_file, score=None, lookup=True).refused  # named article
    weak = "Quel prélèvement pour la durée du travail ?"
    assert not answer(weak, scope_file, score=0.3).refused  # weak match above the threshold
    # "durée" belongs to a domain whose law (code-du-travail) is indexed: switched off.
    labour = answer("Quelle durée ?", scope_file, score=0.01)
    assert labour.refusal_kind == "not_found"


def test_no_scope_file_keeps_the_plain_refusal(tmp_path: Path) -> None:
    missing = answer("impôt sur le revenu ?", tmp_path / "none.yaml", score=0.01)
    assert missing.refusal_kind == "not_found"


def test_an_llm_rewrite_is_checked_too(scope_file: Path) -> None:
    """An Arabizi question with no domain term matches through its French rewrite."""
    darija = "ch7al khasni nkhles kol 3am 3la lkhlsa dyali?"
    retriever = StubRetriever(
        [chunk(Language.FR, HOURS_FR), chunk(Language.AR, HOURS_AR)], score=0.3
    )
    answerer = Answerer(Settings(scope_file=scope_file), retriever, MockLLM())  # type: ignore[arg-type]
    plain = retriever.search(darija)
    assert answerer.scope_match(darija, plain) is None
    rewritten = retriever.search(darija)
    rewritten.rewrite_kinds = ["llm"]
    rewritten.rewrite_queries = [
        "كم الضريبة على أجري؟",
        "Combien d'impôt sur le revenu sur mon salaire ?",
    ]
    match = answerer.scope_match(darija, rewritten)
    assert match is not None and match.domain.id == "fiscalite" and match.strong
    refused = answerer.answer(darija, rewritten)
    assert refused.refused and refused.refusal_kind == "out_of_scope"
    # A lexicon rewrite is not checked.
    rewritten.rewrite_kinds = ["darija"]
    assert answerer.scope_match(darija, rewritten) is None
