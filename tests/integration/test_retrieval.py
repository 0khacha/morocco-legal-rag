"""Hybrid retrieval on the Code du travail fixture chunks, with the fake embedder and reranker.

The fixture PDFs are ingested and chunked, then indexed in a temporary directory with
:class:`HashEmbedder` and :class:`OverlapReranker`, so no model is downloaded (CI). Tests
with the real BGE-M3 and reranker are marked ``slow``.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from morocco_legal_rag.chunking.build import build_chunks, write_chunks
from morocco_legal_rag.cli import app
from morocco_legal_rag.config import Settings
from morocco_legal_rag.index.models import HashEmbedder, OverlapReranker, Vectors
from morocco_legal_rag.index.store import (
    IndexUnavailableError,
    build_index,
    chunk_files,
    load_corpus,
    read_manifest,
)
from morocco_legal_rag.ingest.pipeline import ingest_law, sha256_of, write_outputs
from morocco_legal_rag.manifest import load_manifest
from morocco_legal_rag.retrieve.search import STAGES, Candidates, Retriever, format_result
from morocco_legal_rag.retrieve.smoke import (
    SmokeQuery,
    load_smoke_set,
    run_smoke,
    write_smoke_report,
)
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.integration

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "fixtures"
LAW = "code-du-travail"


class CountingReranker(OverlapReranker):
    """Overlap reranker that remembers how many texts it scored."""

    def __init__(self) -> None:
        self.calls: list[int] = []

    def score(self, query: str, texts: list[str]) -> list[float]:
        self.calls.append(len(texts))
        return super().score(query, texts)


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Fixture PDFs ingested, chunked and indexed (fake models) in a temp data dir."""
    data = tmp_path_factory.mktemp("data")
    manifest = load_manifest(REPO / "data" / "manifest.yaml")
    entries = [
        e.model_copy(
            update={
                "file": f"{LAW}/{e.language}.pdf",
                "sha256": sha256_of(FIXTURES / LAW / f"{e.language}.pdf"),
            }
        )
        for e in manifest.documents
        if e.law_id == LAW
    ]
    result = ingest_law(LAW, entries, FIXTURES)
    out = write_outputs(result, data / "processed")
    chunks, report = build_chunks(result.articles, entries)
    write_chunks(chunks, report, out)
    (data / "manifest.yaml").write_text(
        yaml.safe_dump(
            {"schema_version": 1, "documents": [e.model_dump(mode="json") for e in entries]},
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    settings = _settings(data)
    build_index(
        load_corpus(settings.processed_dir),
        HashEmbedder(),
        index_dir=settings.index_dir,
        qdrant_path=settings.qdrant_path,
        files=chunk_files(settings.processed_dir),
        ar_prefixes=True,
        fr_analyzer=True,
    )
    return data


# The free-RAM guard stops `mlrag eval` when the machine is short of memory: tests that are
# not about the guard turn it off, so they do not depend on how much RAM is free.
EVAL = ["eval", "--min-free-mib", "0"]


def _settings(data: Path, **overrides: object) -> Settings:
    """Settings for the fixture index, built with fake models in the '-fake' paths."""
    return Settings(
        data_dir=data, qdrant_path=data / "qdrant", index_dir=data / "index", **overrides
    ).for_models(fake=True)


@pytest.fixture
def retriever(data_dir: Path) -> Iterator[Retriever]:
    r = Retriever.open(_settings(data_dir), HashEmbedder(), CountingReranker())
    yield r
    r.close()


def ids(result: object) -> list[str]:
    return [h.chunk.chunk_id for h in result.hits]  # type: ignore[attr-defined]


@pytest.mark.parametrize("query", ["ماذا تنص عليه المادة 39؟", "Que dit l'art. 39 ?"])
def test_named_article_is_looked_up_first_in_both_languages(
    retriever: Retriever, query: str
) -> None:
    result = retriever.search(query)
    assert result.article_refs == ["39"]
    assert ids(result)[:2] == [f"{LAW}:ar:art-39:p01", f"{LAW}:fr:art-39:p01"]
    assert all(h.lookup for h in result.hits[:2])
    assert not any(h.lookup for h in result.hits[2:])


def test_lookup_returns_every_part_arabic_first(retriever: Retriever) -> None:
    result = retriever.search("المادة 335")
    assert ids(result)[:4] == [
        f"{LAW}:ar:art-335:p01",
        f"{LAW}:ar:art-335:p02",
        f"{LAW}:fr:art-335:p01",
        f"{LAW}:fr:art-335:p02",
    ]


def test_unknown_article_number_falls_back_to_search(retriever: Retriever) -> None:
    result = retriever.search("article 9999")
    assert result.article_refs == ["9999"]
    assert not any(h.lookup for h in result.hits)


@pytest.mark.parametrize(
    ("query", "script", "bm25"),
    [
        ("الأخطاء الجسيمة للأجير", "ar", ["bm25_ar"]),
        ("faute grave du salarié", "fr", ["bm25_fr"]),
        ("faute grave الأخطاء الجسيمة", "mixed", ["bm25_ar", "bm25_fr"]),
    ],
)
def test_bm25_runs_only_on_the_query_script(
    retriever: Retriever, query: str, script: str, bm25: list[str]
) -> None:
    result = retriever.search(query)
    assert result.script == script
    assert sorted(k for k in result.rankings if k.startswith("bm25")) == bm25
    dense_languages = {retriever.chunks[c].metadata.language for c in result.rankings["dense"]}
    assert dense_languages == {Language.AR, Language.FR}  # dense always on both


def test_arabic_bm25_matches_through_prefixes(retriever: Retriever) -> None:
    result = retriever.search("بالأخطاء الجسيمة والسرقة")
    assert f"{LAW}:ar:art-39:p01" in result.rankings["bm25_ar"][:3]


def test_french_bm25_matches_through_accents_and_elisions(retriever: Retriever) -> None:
    result = retriever.search("l'ivresse publique, le vol et l'abus de confiance")
    assert result.rankings["bm25_fr"][0] == f"{LAW}:fr:art-39:p01"


def test_every_stage_is_timed_and_candidates_are_capped(data_dir: Path) -> None:
    reranker = CountingReranker()
    retriever = Retriever.open(
        _settings(data_dir, rerank_candidates=7, top_k=3, rerank_pool_extra=0),
        HashEmbedder(),
        reranker,
    )
    try:
        result = retriever.search("faute grave du salarié")
    finally:
        retriever.close()
    assert list(result.timings_ms) == list(STAGES)
    assert all(t >= 0 for t in result.timings_ms.values())
    assert reranker.calls == [7]
    assert len(result.hits) == 3
    scores = [h.score for h in result.hits]
    assert scores == sorted(scores, reverse=True)  # type: ignore[type-var]
    assert result.top_score == max(scores)  # type: ignore[type-var]


def test_stale_french_hit_brings_its_arabic_counterpart(retriever: Retriever) -> None:
    french = retriever.chunks[f"{LAW}:fr:art-4:p01"].text
    result = retriever.search(french, top_k=1)
    hits = ids(result)
    assert hits == [f"{LAW}:ar:art-4:p01", f"{LAW}:fr:art-4:p01"]
    assert result.hits[0].added_for == f"{LAW}:fr:art-4:p01"
    assert "[French text may be outdated]" in format_result(result)


def test_verbose_format_shows_stages_and_ranks(retriever: Retriever) -> None:
    text = format_result(retriever.search("المادة 39"), verbose=True)
    assert "latency (ms): rewrite" in text
    assert "rerank" in text
    assert "[lookup]" in text


def test_index_refuses_changed_chunks(data_dir: Path, tmp_path: Path) -> None:
    settings = _settings(data_dir)
    chunks_file = settings.processed_dir / LAW / "chunks.jsonl"
    original = chunks_file.read_bytes()
    try:
        chunks_file.write_bytes(original + b"\n")
        with pytest.raises(IndexUnavailableError, match="chunks changed"):
            Retriever.open(settings, HashEmbedder(), OverlapReranker())
    finally:
        chunks_file.write_bytes(original)


def test_smoke_runs_with_and_without_analyzers(data_dir: Path, tmp_path: Path) -> None:
    queries = [
        SmokeQuery("ar", "ar", "بالأخطاء الجسيمة والسرقة", ["code-du-travail:39"]),
        SmokeQuery("lookup", "fr", "article 16", ["code-du-travail:16"]),
        SmokeQuery("none", "none", "passeport", []),
    ]
    report = run_smoke(queries, _settings(data_dir), HashEmbedder(), OverlapReranker())
    assert [r.label for r in report.runs] == ["analyzers on", "analyzers off"]
    on, off = report.runs
    assert on.rows[1].rank == 1
    assert on.rows[0].bm25_rank is not None
    assert on.rows[2].rank is None
    assert on.recall("rank") == 1.0
    assert 0.0 <= off.recall("bm25_rank") <= 1.0
    out = tmp_path / "smoke.md"
    write_smoke_report(report, out)
    assert "| article 16 | fr | code-du-travail:16 | 1 |" in out.read_text(encoding="utf-8")
    saved = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    assert len(saved["runs"]) == 2


def test_committed_smoke_set_is_well_formed() -> None:
    queries = load_smoke_set(REPO / "data" / "eval" / "smoke.yaml")
    kinds = [q.kind for q in queries]
    assert kinds.count("fr") >= 3
    assert kinds.count("ar") >= 3
    assert kinds.count("darija") >= 2
    assert kinds.count("none") >= 2
    assert all(q.expected == [] for q in queries if q.kind == "none")
    assert all(q.expected for q in queries if q.kind != "none")
    assert len({q.id for q in queries}) == len(queries)


def test_cli_index_search_and_smoke(data_dir: Path, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("QDRANT_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setenv("INDEX_DIR", str(tmp_path / "index"))
    runner = CliRunner()

    result = runner.invoke(app, ["search", "--fake", "المادة 39"])
    assert result.exit_code == 1
    assert "run `mlrag index` first" in result.output

    result = runner.invoke(app, ["index", "--fake"])
    assert result.exit_code == 0, result.output
    assert "with hash-256" in result.output

    result = runner.invoke(app, ["search", "--fake", "-v", "--top-k", "2", "المادة 39"])
    assert result.exit_code == 0, result.output
    assert "code-du-travail:ar:art-39:p01" in result.output
    assert "latency (ms)" in result.output

    smoke_set = tmp_path / "smoke.yaml"
    smoke_set.write_text(
        yaml.safe_dump(
            {
                "queries": [
                    {
                        "id": "q",
                        "kind": "fr",
                        "query": "article 39",
                        "expected": ["code-du-travail:39"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "report.md"
    result = runner.invoke(app, ["smoke", "--fake", "--queries", str(smoke_set), "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert "analyzers on: recall@5 final 100%" in result.output
    assert out.is_file()


def test_rebuilding_with_another_embedder_replaces_the_collection(
    data_dir: Path, tmp_path: Path
) -> None:
    from morocco_legal_rag.schemas import Chunk

    chunks: list[Chunk] = load_corpus(_settings(data_dir).processed_dir)[:5]
    common = {
        "index_dir": tmp_path / "index",
        "qdrant_path": tmp_path / "qdrant",
        "files": {},
        "ar_prefixes": True,
        "fr_analyzer": True,
    }
    build_index(chunks, HashEmbedder(dim=16), **common)  # type: ignore[arg-type]
    manifest = build_index(chunks, HashEmbedder(dim=32), **common)  # type: ignore[arg-type]
    assert manifest.dim == 32


def test_named_article_is_not_reranked(data_dir: Path) -> None:
    reranker = CountingReranker()
    retriever = Retriever.open(_settings(data_dir), HashEmbedder(), reranker)
    try:
        result = retriever.search("ماذا تنص عليه المادة 39؟")
    finally:
        retriever.close()
    assert reranker.calls == []
    assert result.top_score is None
    assert all(h.lookup for h in result.hits)
    assert "reranking skipped: named article" in format_result(result, verbose=True)


def _lexicon(path: Path, status: str) -> Path:
    entries = [
        {"darija": "السوايع", "msa": "الساعات", "fr": "heures", "status": status},
        {"darija": "الخدمة", "msa": "الشغل", "fr": "travail", "status": status},
        {"darija": "السيمانة", "msa": "الأسبوع", "fr": "semaine", "status": status},
    ]
    path.write_text(
        yaml.safe_dump({"schema_version": 1, "entries": entries}, allow_unicode=True),
        encoding="utf-8",
    )
    return path


DARIJA_HOURS = "شحال ديال السوايع ديال الخدمة فالسيمانة؟"


def test_darija_query_is_searched_as_typed_and_rewritten(data_dir: Path, tmp_path: Path) -> None:
    lexicon = _lexicon(tmp_path / "lexicon.yaml", "reviewed")

    class Recording(CountingReranker):
        def __init__(self) -> None:
            super().__init__()
            self.queries: list[str] = []

        def score(self, query: str, texts: list[str]) -> list[float]:
            self.queries.append(query)
            return super().score(query, texts)

    reranker = Recording()
    retriever = Retriever.open(
        _settings(data_dir, darija_lexicon=lexicon), HashEmbedder(), reranker
    )
    try:
        result = retriever.search(DARIJA_HOURS)
    finally:
        retriever.close()
    assert result.darija.is_darija
    assert result.darija.rewritten == "شحال ديال الساعات ديال الشغل الأسبوع؟"
    assert {"bm25_ar", "bm25_ar_rewritten", "dense", "dense_rewritten"} <= set(result.rankings)
    # Each candidate keeps its best score against the query as typed and its rewrite.
    assert reranker.queries == [DARIJA_HOURS, result.darija.rewritten]
    assert result.rewritten == result.darija.rewritten
    assert result.rewrite_kinds == ["darija"]
    text = format_result(result, verbose=True)
    assert "is_darija: True" in text
    assert "rewritten query: شحال ديال الساعات" in text


ARABIZI_HOURS = "chhal dyal sa3at dyal lkhedma f simana?"


def test_arabizi_query_is_rewritten_to_msa_and_searched_on_both_indexes(
    data_dir: Path, tmp_path: Path
) -> None:
    path = tmp_path / "lexicon.yaml"
    entries = [
        {
            "darija": "شحال",
            "msa": "كم",
            "fr": "combien",
            "status": "reviewed",
            "arabizi": ["chhal"],
            "arabizi_status": "reviewed",
        },
        {
            "darija": "السوايع",
            "msa": "الساعات",
            "fr": "heures",
            "status": "reviewed",
            "arabizi": ["sa3at"],
            "arabizi_status": "reviewed",
        },
        {
            "darija": "الخدمة",
            "msa": "الشغل",
            "fr": "travail",
            "status": "reviewed",
            "arabizi": ["khedma"],
            "arabizi_status": "reviewed",
        },
        {
            "darija": "السيمانة",
            "msa": "الأسبوع",
            "fr": "semaine",
            "status": "reviewed",
            "arabizi": ["simana"],
            "arabizi_status": "unreviewed",
        },
    ]
    path.write_text(
        yaml.safe_dump({"schema_version": 1, "entries": entries}, allow_unicode=True),
        encoding="utf-8",
    )
    retriever = Retriever.open(
        _settings(data_dir, darija_lexicon=path), HashEmbedder(), CountingReranker()
    )
    try:
        result = retriever.search(ARABIZI_HOURS)
        french = retriever.search("Combien d'heures par semaine pour le travail ?")
    finally:
        retriever.close()
    assert result.script == "fr"
    assert result.darija.is_arabizi and result.darija.is_darija
    # Reviewed variants become MSA; "simana" is unreviewed and stays; markers are dropped.
    assert result.rewritten == "كم الساعات الشغل simana"
    assert result.rewrite_kinds == ["arabizi"]
    assert {"bm25_ar", "bm25_fr", "bm25_ar_rewritten", "bm25_fr_rewritten"} <= set(result.rankings)
    assert "is_arabizi: True" in format_result(result, verbose=True)
    assert not french.darija.is_arabizi
    assert sorted(k for k in french.rankings if k.startswith("bm25")) == ["bm25_fr"]


def test_unreviewed_lexicon_detects_but_does_not_rewrite(data_dir: Path, tmp_path: Path) -> None:
    lexicon = _lexicon(tmp_path / "lexicon.yaml", "unreviewed")
    retriever = Retriever.open(
        _settings(data_dir, darija_lexicon=lexicon), HashEmbedder(), OverlapReranker()
    )
    try:
        result = retriever.search(DARIJA_HOURS)
    finally:
        retriever.close()
    assert result.darija.is_darija
    assert result.darija.rewritten is None
    assert not any(k.endswith("_rewritten") for k in result.rankings)
    text = format_result(result, verbose=True)
    assert "not rewritten as Darija (no reviewed lexicon term)" in text
    assert "rewritten query: none" in text


def test_cli_ask_answers_refuses_and_retries(data_dir: Path, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("QDRANT_PATH", str(data_dir / "qdrant"))
    monkeypatch.setenv("INDEX_DIR", str(data_dir / "index"))
    runner = CliRunner()

    result = runner.invoke(app, ["ask", "--fake", "Que dit l'article 4 ?"])
    assert result.exit_code == 0, result.output
    assert "[1]" in result.output and "[2]" in result.output
    assert "version du 2011-10-26" in result.output  # French source
    assert "version du 2026-07-16" in result.output  # its Arabic counterpart
    assert "le texte arabe fait foi" in result.output  # stale French warning
    assert "pas un avis juridique" in result.output

    result = runner.invoke(app, ["ask", "--fake", "-v", "--fault", "invented_chunk", "المادة 39"])
    assert result.exit_code == 0, result.output
    assert "attempt 1: rejected" in result.output
    assert "attempt 2: rejected" in result.output
    assert "refusal: uncited" in result.output
    assert "تعذر علي صياغة جواب" in result.output

    result = runner.invoke(app, ["ask", "--fake", "--fault", "nonsense", "x"])
    assert result.exit_code == 1
    assert "--fault must be one of" in result.output

    out = tmp_path / "answers.md"
    for question in ["المادة 39", "Quel est le prix d'un passeport ?"]:
        result = runner.invoke(app, ["ask", "--fake", "--out", str(out), question])
        assert result.exit_code == 0, result.output
    text = out.read_text(encoding="utf-8")
    assert text.count("\n---\n") == 2
    assert "code-du-travail:ar:art-39:p01" in text


class RealLookingEmbedder(HashEmbedder):
    """A hash embedder that claims to be a real model (to test the fake/real guard)."""

    fake = False


class RealLookingReranker(OverlapReranker):
    fake = False


def test_cli_fake_index_never_touches_the_real_paths(
    data_dir: Path, tmp_path: Path, monkeypatch
) -> None:
    real_index, real_qdrant = tmp_path / "index", tmp_path / "qdrant"
    real_index.mkdir()
    sentinel = real_index / "real.txt"
    sentinel.write_text("real index", encoding="utf-8")
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("INDEX_DIR", str(real_index))
    monkeypatch.setenv("QDRANT_PATH", str(real_qdrant))

    result = CliRunner().invoke(app, ["index", "--fake"])
    assert result.exit_code == 0, result.output
    assert "index-fake" in result.output
    assert sentinel.read_text(encoding="utf-8") == "real index"
    assert sorted(p.name for p in real_index.iterdir()) == ["real.txt"]
    assert not real_qdrant.exists()
    manifest = json.loads((tmp_path / "index-fake" / "index_manifest.json").read_text("utf-8"))
    assert manifest["fake"] is True
    assert (tmp_path / "qdrant-fake").is_dir()


def test_real_models_refuse_a_fake_index(data_dir: Path) -> None:
    with pytest.raises(IndexUnavailableError, match="built with fake models"):
        Retriever.open(_settings(data_dir), RealLookingEmbedder(), RealLookingReranker())


def test_fake_models_refuse_a_real_index(data_dir: Path, tmp_path: Path) -> None:
    import shutil

    settings = _settings(data_dir).model_copy(update={"index_dir": tmp_path / "index"})
    shutil.copytree(_settings(data_dir).index_dir, settings.index_dir)
    path = settings.index_dir / "index_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**manifest, "fake": False}), encoding="utf-8")
    with pytest.raises(IndexUnavailableError, match="built with real models"):
        Retriever.open(settings, HashEmbedder(), OverlapReranker())


def test_mixed_fake_and_real_models_are_refused(data_dir: Path) -> None:
    with pytest.raises(ValueError, match="both be real or both be fake"):
        Retriever.open(_settings(data_dir), HashEmbedder(), RealLookingReranker())


def test_build_refuses_to_replace_an_index_of_the_other_kind(
    data_dir: Path, tmp_path: Path
) -> None:
    settings = _settings(data_dir)
    chunks = load_corpus(settings.processed_dir)[:3]
    common = {
        "qdrant_path": tmp_path / "qdrant",
        "files": {},
        "ar_prefixes": True,
        "fr_analyzer": True,
    }
    build_index(chunks, RealLookingEmbedder(), index_dir=tmp_path / "index", **common)  # type: ignore[arg-type]
    with pytest.raises(IndexUnavailableError, match="refusing to replace the real index"):
        build_index(chunks, HashEmbedder(), index_dir=tmp_path / "index", **common)  # type: ignore[arg-type]
    assert read_manifest(tmp_path / "index").fake is False


def test_manifest_without_fake_flag_is_inferred_from_the_embedder(tmp_path: Path) -> None:
    for embedder, fake in [("hash-256", True), ("BAAI/bge-m3@abc", False)]:
        (tmp_path / "index_manifest.json").write_text(
            json.dumps(
                {
                    "built_at": "2026-01-01T00:00:00+00:00",
                    "chunk_files": {},
                    "embedder": embedder,
                    "dim": 1,
                    "bm25_ar_prefixes": True,
                    "bm25_fr_analyzer": True,
                }
            ),
            encoding="utf-8",
        )
        assert read_manifest(tmp_path).fake is fake


def test_cli_samples_runs_smoke_and_answers_in_one_process(
    data_dir: Path, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("QDRANT_PATH", str(data_dir / "qdrant"))
    monkeypatch.setenv("INDEX_DIR", str(data_dir / "index"))
    questions = tmp_path / "samples.yaml"
    questions.write_text(
        yaml.safe_dump(
            {
                "samples": [
                    {"title": "Lookup", "question": "المادة 39"},
                    {"title": "Fault", "question": "المادة 39", "fault": "invented_chunk"},
                ]
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    out, smoke_out = tmp_path / "answers.md", tmp_path / "smoke.md"
    result = CliRunner().invoke(
        app,
        [
            "samples",
            "--fake",
            "--questions",
            str(questions),
            "--out",
            str(out),
            "--smoke-out",
            str(smoke_out),
            "--smoke-queries",
            str(REPO / "data" / "eval" / "smoke.yaml"),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "2 answers (1 refusals)" in result.output
    assert "peak RAM" in result.output
    assert "rerank median" in result.output
    text = out.read_text(encoding="utf-8")
    assert "## 1. Lookup" in text
    assert "## 2. Fault (`--fault invented_chunk`)" in text
    assert "attempt 2: rejected" in text
    assert "Darija lexicon:" in text
    assert smoke_out.is_file()


def test_cli_golden_checks_and_renders_a_batch(data_dir: Path, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    path = tmp_path / "golden.yaml"
    entries = [
        {
            "id": "g001",
            "question": "Est-ce que le vol au travail est une faute grave ?",
            "language": "fr",
            "expected_articles": ["code-du-travail:39"],
            "key_facts": ["le vol"],
            "type": "single",
        }
    ]
    path.write_text(yaml.safe_dump({"schema_version": 1, "entries": entries}), encoding="utf-8")
    out = tmp_path / "batch1.md"
    runner = CliRunner()
    result = runner.invoke(app, ["golden", "--path", str(path), "--batch", "1", "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert "1 entries, 0 reviewed" in result.output
    assert "## g001 · fr · single · draft" in out.read_text(encoding="utf-8")

    from morocco_legal_rag.chunking.build import read_articles

    art39 = next(
        a
        for a in read_articles(data_dir / "processed" / LAW / "articles.jsonl")
        if a.article_number == "39"
    )
    entries[0]["question"] = " ".join((art39.text_fr or "").split()[:8])  # copied
    entries.append(
        {
            **entries[0],
            "id": "g002",
            "question": "Question sur un article absent ?",
            "expected_articles": ["code-du-travail:9999"],
        }
    )
    path.write_text(yaml.safe_dump({"schema_version": 1, "entries": entries}), encoding="utf-8")
    result = runner.invoke(app, ["golden", "--path", str(path)])
    assert result.exit_code == 1
    assert "g001: leak: art. code-du-travail:39:" in result.output
    assert "g002: article code-du-travail:9999 is not in the corpus" in result.output


def test_cli_eval_needs_reviewed_entries_or_drafts(
    data_dir: Path, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("QDRANT_PATH", str(data_dir / "qdrant"))
    monkeypatch.setenv("INDEX_DIR", str(data_dir / "index"))
    golden = tmp_path / "golden.yaml"
    entries = [
        {
            "id": "g001",
            "question": "Que dit l'article 39 ?",
            "language": "fr",
            "expected_articles": ["code-du-travail:39"],
            "key_facts": ["fautes graves"],
            "type": "named_article",
        },
        {
            "id": "g002",
            "question": "Quel est le prix d'un passeport ?",
            "language": "fr",
            "expected_articles": [],
            "key_facts": [],
            "type": "no_answer",
        },
    ]
    golden.write_text(yaml.safe_dump({"schema_version": 1, "entries": entries}), encoding="utf-8")
    runner = CliRunner()
    result = runner.invoke(app, [*EVAL, "--fake", "--golden", str(golden)])
    assert result.exit_code == 1
    assert "no golden entries at --min-status reviewed" in result.output

    out = tmp_path / "results"
    args = [*EVAL, "--fake", "--golden", str(golden), "--include-drafts", "--out-dir", str(out)]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert "PROVISIONAL" in result.output
    text = (out / "eval.md").read_text(encoding="utf-8")
    assert text.startswith("> **PROVISIONAL")
    assert "| g001 | fr | named_article | code-du-travail:39 | code-du-travail:39" in text
    saved = json.loads((out / "eval.json").read_text(encoding="utf-8"))
    assert saved["provisional"] is True
    assert saved["summary"]["by_type"]["named_article"]["recall@5_final"] == 1.0
    assert all(r["generation_refused"] is not None for r in saved["rows"])

    # AI-reviewed entries count with --min-status ai-reviewed, and the run is not provisional.
    for entry in entries:
        entry["status"] = "ai-reviewed"
    golden.write_text(yaml.safe_dump({"schema_version": 1, "entries": entries}), encoding="utf-8")
    ai_out = tmp_path / "results-ai"
    args = [*EVAL, "--fake", "--golden", str(golden), "--min-status", "ai-reviewed"]
    result = runner.invoke(app, [*args, "--out-dir", str(ai_out), "--label", "ai"])
    assert result.exit_code == 0, result.output
    assert "PROVISIONAL" not in result.output
    ai_saved = json.loads((ai_out / "eval-ai.json").read_text(encoding="utf-8"))
    assert ai_saved["provisional"] is False
    assert ai_saved["min_status"] == "ai-reviewed"
    assert len(ai_saved["rows"]) == 2
    result = runner.invoke(app, [*EVAL, "--fake", "--golden", str(golden), "--min-status", "x"])
    assert result.exit_code == 2
    # --language keeps only those questions; an unknown language is refused.
    only = tmp_path / "results-only"
    result = runner.invoke(
        app, [*args, "--language", "fr", "--out-dir", str(only), "--label", "fr"]
    )
    assert result.exit_code == 0, result.output
    only_saved = json.loads((only / "eval-fr.json").read_text(encoding="utf-8"))
    assert only_saved["languages"] == ["fr"]
    assert len(only_saved["rows"]) == 2
    assert "only fr questions." in (only / "eval-fr.md").read_text(encoding="utf-8")
    result = runner.invoke(app, [*args, "--language", "arabizi", "--out-dir", str(only)])
    assert result.exit_code == 1  # no arabizi question in this golden set
    result = runner.invoke(app, [*args, "--language", "klingon"])
    assert result.exit_code == 2
    assert set(saved["summary"]["threshold_sweep"][0]["by_language"]) == {"fr"}
    assert "By language (correct refusal / false refusal" in text

    entries[0]["status"] = "reviewed"
    golden.write_text(yaml.safe_dump({"schema_version": 1, "entries": entries}), encoding="utf-8")
    result = runner.invoke(
        app, [*EVAL, "--fake", "--golden", str(golden), "--out-dir", str(out), "--label", "rev"]
    )
    assert result.exit_code == 0, result.output
    assert "PROVISIONAL" not in result.output
    assert json.loads((out / "eval-rev.json").read_text(encoding="utf-8"))["used"] == 1


def test_rerank_of_cached_candidates_matches_search(retriever: Retriever, tmp_path: Path) -> None:
    from morocco_legal_rag.retrieve.cache import CandidateCache

    queries = ["Que dit l'article 39 ?", "durée du travail par semaine", "عقد الشغل"]
    cache = CandidateCache(tmp_path / "c.jsonl")
    for query in queries:
        cache.put(query, retriever.candidates(query))
    reloaded = CandidateCache(tmp_path / "c.jsonl")
    for query in queries:
        direct = retriever.search(query, rerank_candidates=5)
        found = reloaded.get(query)
        assert found is not None
        cached = retriever.rerank(found, rerank_candidates=5)
        assert [h.chunk.chunk_id for h in cached.hits] == [h.chunk.chunk_id for h in direct.hits]
        assert cached.candidate_scores == direct.candidate_scores
    assert reloaded.hits == 3
    assert reloaded.misses == 0


def test_cli_eval_second_run_reuses_the_cache(data_dir: Path, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("QDRANT_PATH", str(data_dir / "qdrant"))
    monkeypatch.setenv("INDEX_DIR", str(data_dir / "index"))
    golden = tmp_path / "golden.yaml"
    entries = [
        {
            "id": "g001",
            "question": "durée du travail par semaine",
            "language": "fr",
            "expected_articles": ["code-du-travail:184"],
            "key_facts": ["44 heures"],
            "type": "single",
        }
    ]
    golden.write_text(yaml.safe_dump({"schema_version": 1, "entries": entries}), encoding="utf-8")
    args = [*EVAL, "--fake", "--golden", str(golden), "--include-drafts"]
    args += ["--out-dir", str(tmp_path)]
    runner = CliRunner()
    first = runner.invoke(app, args)
    assert first.exit_code == 0, first.output
    assert "embedding model is not loaded" not in first.output
    second = runner.invoke(app, [*args, "--candidates", "3", "--label", "c3"])
    assert second.exit_code == 0, second.output
    assert "embedding model is not loaded" in second.output
    saved = json.loads((tmp_path / "eval-c3.json").read_text(encoding="utf-8"))
    assert saved["settings"]["rerank_candidates"] == 3


def test_cache_records_its_depth(retriever: Retriever, tmp_path: Path) -> None:
    from morocco_legal_rag.retrieve.cache import CandidateCache, cache_meta

    path = tmp_path / "c.jsonl"
    cache = CandidateCache(path, cache_meta(retriever.settings))
    cache.put("k", retriever.candidates("durée du travail"))
    first = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert first["meta"]["fused_depth"] == retriever.settings.retrieve_top_n
    assert CandidateCache(path).meta == first["meta"]
    assert "k" in CandidateCache(path)


def test_cli_eval_candidates_only_fills_the_cache(
    data_dir: Path, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("QDRANT_PATH", str(data_dir / "qdrant"))
    monkeypatch.setenv("INDEX_DIR", str(data_dir / "index"))
    golden = tmp_path / "golden.yaml"
    entries = [
        {
            "id": "g001",
            "question": "repos hebdomadaire candidates-only",
            "language": "fr",
            "expected_articles": ["code-du-travail:184"],
            "key_facts": ["44 heures"],
            "type": "single",
        }
    ]
    golden.write_text(yaml.safe_dump({"schema_version": 1, "entries": entries}), encoding="utf-8")
    args = [*EVAL, "--fake", "--golden", str(golden), "--include-drafts", "--candidates-only"]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    assert "candidates: 1 computed, 0 already cached" in result.output
    assert (data_dir / "cache" / "eval_candidates-fake.jsonl").is_file()
    again = CliRunner().invoke(app, args)
    assert "candidates: 0 computed, 1 already cached" in again.output


def test_cli_eval_resumes_after_an_interruption(
    data_dir: Path, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("QDRANT_PATH", str(data_dir / "qdrant"))
    monkeypatch.setenv("INDEX_DIR", str(data_dir / "index"))
    golden = tmp_path / "golden.yaml"
    entries = [
        {
            "id": f"g00{n}",
            "question": q,
            "language": "fr",
            "expected_articles": ["code-du-travail:184"],
            "key_facts": ["44 heures"],
            "type": "single",
        }
        for n, q in enumerate(["heures de travail resume", "congé payé resume"], start=1)
    ]
    golden.write_text(yaml.safe_dump({"schema_version": 1, "entries": entries}), encoding="utf-8")
    args = [
        *EVAL,
        "--fake",
        "--golden",
        str(golden),
        "--include-drafts",
        "--label",
        "resume",
        "--out-dir",
        str(tmp_path),
    ]
    rows = data_dir / "cache" / "eval_rows-resume-fake.jsonl"
    calls = {"n": 0}

    from morocco_legal_rag.evaluation import harness

    real = harness.evaluate_entry

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 2:
            raise KeyboardInterrupt
        return real(*a, **k)

    monkeypatch.setattr(harness, "evaluate_entry", flaky)
    first = CliRunner().invoke(app, args)
    assert first.exit_code != 0
    assert len(rows.read_text(encoding="utf-8").splitlines()) == 2  # meta + g001
    second = CliRunner().invoke(app, args)
    assert second.exit_code == 0, second.output
    assert calls["n"] == 3  # only g002 recomputed
    assert json.loads((tmp_path / "eval-resume.json").read_text(encoding="utf-8"))["used"] == 2
    third = CliRunner().invoke(app, args)  # every row saved: re-renders without recomputing
    assert third.exit_code == 0
    assert calls["n"] == 3
    CliRunner().invoke(app, [*args, "--fresh"])
    assert calls["n"] == 5


def test_long_question_is_searched_as_typed_and_condensed(data_dir: Path) -> None:
    from morocco_legal_rag.retrieve.rewrite import MockRewriter

    query = (
        "Je suis RH et je prépare les plannings de toute l'équipe pour le mois prochain : "
        "quelle est la durée normale du travail par semaine ?"
    )
    retriever = Retriever.open(
        _settings(data_dir, rewrite_condense=True), HashEmbedder(), CountingReranker()
    )
    try:
        condensed = retriever.search(query)
        retriever.rewriter = MockRewriter(condense=False)
        plain = retriever.search(query)
    finally:
        retriever.close()
    assert condensed.rewritten == "quelle est la durée normale du travail par semaine ?"
    assert condensed.rewrite_kinds == ["condensed"]
    assert {"bm25_fr_rewritten", "dense_rewritten"} <= set(condensed.rankings)
    assert plain.rewritten is None and "dense_rewritten" not in plain.rankings
    # The rewrite only adds evidence: no candidate scores lower than with the query alone.
    shared = set(condensed.candidate_scores) & set(plain.candidate_scores)
    assert shared
    assert all(condensed.candidate_scores[c] >= plain.candidate_scores[c] for c in shared)


def test_cli_eval_stops_when_free_ram_is_low(data_dir: Path, tmp_path: Path, monkeypatch) -> None:
    import morocco_legal_rag.utils.memory as memory

    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("QDRANT_PATH", str(data_dir / "qdrant"))
    monkeypatch.setenv("INDEX_DIR", str(data_dir / "index"))
    monkeypatch.setattr(memory, "available_mb", lambda: 1500.0)
    golden = tmp_path / "golden.yaml"
    entry = {
        "id": "g001",
        "question": "heures de travail ram guard",
        "language": "fr",
        "expected_articles": ["code-du-travail:184"],
        "key_facts": ["44 heures"],
        "type": "single",
    }
    golden.write_text(yaml.safe_dump({"schema_version": 1, "entries": [entry]}), encoding="utf-8")
    args = ["eval", "--fake", "--golden", str(golden), "--include-drafts", "--label", "ram"]
    stopped = CliRunner().invoke(app, [*args, "--out-dir", str(tmp_path)])
    assert stopped.exit_code == 3
    assert "free RAM 1,500 MiB < 2048 MiB" in stopped.output
    rows = data_dir / "cache" / "eval_rows-ram-fake.jsonl"
    assert len(rows.read_text(encoding="utf-8").splitlines()) == 2  # meta + the finished row
    guarded_off = CliRunner().invoke(
        app, [*args, "--out-dir", str(tmp_path), "--min-free-mib", "0"]
    )
    assert guarded_off.exit_code == 0, guarded_off.output


def test_each_ranking_top_reaches_the_reranker_with_pool_extra(data_dir: Path) -> None:
    query = "durée normale du travail par semaine"
    base = Retriever.open(
        _settings(data_dir, rerank_candidates=2, rerank_pool_extra=0),
        HashEmbedder(),
        CountingReranker(),
    )
    try:
        narrow = base.search(query)
        base.settings = base.settings.model_copy(update={"rerank_pool_extra": 2})
        wide = base.search(query)
    finally:
        base.close()
    assert len(narrow.candidate_scores) == 2
    tops = {c for name, r in wide.rankings.items() if name != "fused" for c in r[:2]}
    assert tops <= set(wide.candidate_scores)
    assert set(narrow.candidate_scores) <= set(wide.candidate_scores)


def test_every_rewritten_query_is_searched_and_scored(data_dir: Path) -> None:
    from morocco_legal_rag.retrieve.rewrite import Rewrite

    class TwoQueries:
        name = "two-queries"

        def rewrite(self, query: str, darija: object) -> Rewrite:
            return Rewrite(
                "الفصل دون مبرر مقبول",
                ("llm",),
                extra=("licenciement sans motif valable",),
                french="licenciement sans motif valable",
            )

    class Recording(CountingReranker):
        def __init__(self) -> None:
            super().__init__()
            self.queries: list[str] = []

        def score(self, query: str, texts: list[str]) -> list[float]:
            self.queries.append(query)
            return super().score(query, texts)

    reranker = Recording()
    retriever = Retriever.open(_settings(data_dir, rerank_query="all"), HashEmbedder(), reranker)
    retriever.rewriter = TwoQueries()  # type: ignore[assignment]
    try:
        result = retriever.search("wach lpatron y9der yjrini?")
    finally:
        retriever.close()
    assert {"dense", "dense_rewritten", "dense_rewritten2"} <= set(result.rankings)
    assert {"bm25_ar_rewritten", "bm25_fr_rewritten2"} <= set(result.rankings)
    assert reranker.queries == [
        "wach lpatron y9der yjrini?",
        "الفصل دون مبرر مقبول",
        "licenciement sans motif valable",
    ]
    assert result.rewrite_queries == ["الفصل دون مبرر مقبول", "licenciement sans motif valable"]
    assert result.rewrite_fr == "licenciement sans motif valable"
    assert "also searched: licenciement sans motif valable" in format_result(result, verbose=True)
    # RERANK_QUERY=msa: the same fused candidates, scored once, against the MSA rewrite.
    once = Recording()
    single = Retriever.open(_settings(data_dir, rerank_query="msa"), HashEmbedder(), once)
    single.rewriter = TwoQueries()  # type: ignore[assignment]
    try:
        found = single.candidates("wach lpatron y9der yjrini?")
        msa = single.rerank(found)
    finally:
        single.close()
    assert once.queries == ["الفصل دون مبرر مقبول"]
    assert set(msa.candidate_scores) == set(result.candidate_scores)
    # RERANK_QUERY=rewrites: the MSA and French rewrites, not the typed question.
    twice = Recording()
    two = Retriever.open(_settings(data_dir, rerank_query="rewrites"), HashEmbedder(), twice)
    two.rewriter = TwoQueries()  # type: ignore[assignment]
    try:
        two.rerank(two.candidates("wach lpatron y9der yjrini?"))
    finally:
        two.close()
    assert twice.queries == ["الفصل دون مبرر مقبول", "licenciement sans motif valable"]


def test_candidates_filed_under_another_rewrite_are_not_reused(
    retriever: Retriever, tmp_path: Path
) -> None:
    from dataclasses import replace

    from morocco_legal_rag.retrieve.cache import CandidateCache, cache_key, candidates_key

    settings, digest = retriever.settings, "d"
    query = "durée du travail par semaine"
    found = retriever.candidates(query)
    cache = CandidateCache(tmp_path / "c.jsonl")
    # Filed under its own search: valid, and its key is the one worked out from the rewrite.
    cache.put(candidates_key(found, settings, digest), found)
    assert candidates_key(found, settings, digest) == cache_key(query, settings, None, digest)
    assert cache.lookup(cache_key(query, settings, None, digest), settings, digest) is found
    # An LLM rewrite fell back at search time, but the key used the LLM rewrite: a miss.
    llm_key = cache_key(query, settings, "durée hebdomadaire\x1eweekly hours", digest)
    cache.put(llm_key, found)
    assert not cache.valid(llm_key, settings, digest)
    assert cache.lookup(llm_key, settings, digest) is None
    searched = replace(found, rewrite_queries=["durée hebdomadaire", "weekly hours"])
    assert candidates_key(searched, settings, digest) == llm_key


def test_the_pool_cap_limits_the_reranked_chunks(data_dir: Path) -> None:
    capped = Retriever.open(
        _settings(data_dir, rerank_candidates=10, rerank_pool_extra=3, rerank_pool_max=4),
        HashEmbedder(),
        CountingReranker(),
    )
    try:
        result = capped.search("durée du travail par semaine")
    finally:
        capped.close()
    assert len(result.candidate_scores) == 4


class CountingEmbedder(HashEmbedder):
    """Counts the texts it embeds."""

    def __init__(self) -> None:
        super().__init__()
        self.texts: list[str] = []

    def encode(self, texts: list[str]) -> Vectors:
        self.texts += texts
        return super().encode(texts)


def test_query_embeddings_are_cached(data_dir: Path) -> None:
    embedder = CountingEmbedder()
    cached = Retriever.open(
        _settings(data_dir, embedding_cache_size=8), embedder, CountingReranker()
    )
    try:
        first = cached.search("durée du travail par semaine")
        again = cached.search("durée du travail par semaine")
    finally:
        cached.close()
    assert embedder.texts == ["durée du travail par semaine"]  # embedded once
    assert [h.chunk.chunk_id for h in again.hits] == [h.chunk.chunk_id for h in first.hits]


def test_the_embedding_cache_can_be_off(data_dir: Path) -> None:
    embedder = CountingEmbedder()
    uncached = Retriever.open(
        _settings(data_dir, embedding_cache_size=0), embedder, CountingReranker()
    )
    try:
        uncached.search("durée du travail")
        uncached.search("durée du travail")
    finally:
        uncached.close()
    assert embedder.texts == ["durée du travail", "durée du travail"]


class _FakeGemini:
    """Answers with the first excerpt's opening words, or raises the queued errors."""

    def __init__(self, *errors: object) -> None:
        self.errors = list(errors)
        self.calls = 0

    def __call__(self, url: str, headers: dict, body: dict, timeout: float) -> dict:
        import re

        self.calls += 1
        if self.errors:
            error = self.errors.pop(0)
            if error is not None:
                raise error  # type: ignore[misc]
        user = body["contents"][0]["parts"][0]["text"]
        match = re.search(r"chunk_id: (\S+) \|[^\n]*\n(\S+ \S+ \S+ \S+)", user)
        assert match is not None
        answer = {
            "refuse": False,
            "paragraphs": [
                {
                    "text": "Le texte prévoit ceci.",
                    "citations": [{"chunk_id": match.group(1), "quote": match.group(2)}],
                }
            ],
        }
        return {
            "candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}],
            "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20},
        }


def test_cli_eval_with_gemini_stops_at_the_daily_limit_and_resumes(
    data_dir: Path, tmp_path: Path, monkeypatch
) -> None:
    from morocco_legal_rag.gemini_http import GeminiUnavailableError

    for name, value in {
        "DATA_DIR": str(data_dir),
        "QDRANT_PATH": str(data_dir / "qdrant"),
        "INDEX_DIR": str(data_dir / "index"),
        "LLM_PROVIDER": "gemini",
        "GEMINI_API_KEY": "test-key",  # pragma: allowlist secret
        "QUERY_REWRITER": "mock",
        "GENERATION_CACHE": str(tmp_path / "generations.jsonl"),
    }.items():
        monkeypatch.setenv(name, value)
    golden = tmp_path / "golden.yaml"
    entries = [
        {
            "id": f"g00{n}",
            "question": q,
            "language": "fr",
            "expected_articles": ["code-du-travail:184"],
            "key_facts": ["44 heures"],
            "type": "single",
        }
        for n, q in enumerate(
            ["Quelle est la durée normale de travail ?", "durée de travail par semaine"], start=1
        )
    ]
    golden.write_text(yaml.safe_dump({"schema_version": 1, "entries": entries}), encoding="utf-8")
    args = [*EVAL, "--fake", "--golden", str(golden), "--include-drafts", "--label", "gem"]
    args += ["--out-dir", str(tmp_path)]
    daily = GeminiUnavailableError("daily quota exhausted (HTTP 429)", daily_limit=True)
    fake = _FakeGemini(None, daily)
    monkeypatch.setattr("morocco_legal_rag.generate.gemini.http_post", fake)

    first = CliRunner().invoke(app, args)

    assert first.exit_code == 3, first.output
    assert "daily quota exhausted" in first.output and "1 rows saved" in first.output
    assert not (tmp_path / "eval-gem.json").exists()

    fake = _FakeGemini()
    monkeypatch.setattr("morocco_legal_rag.generate.gemini.http_post", fake)
    second = CliRunner().invoke(app, args)

    assert second.exit_code == 0, second.output
    assert fake.calls == 1  # only g002: g001 was saved
    report = json.loads((tmp_path / "eval-gem.json").read_text(encoding="utf-8"))
    assert report["settings"]["llm"].startswith("gemini:")
    rows = {r["id"]: r for r in report["rows"]}
    assert rows["g002"]["answer"]["paragraphs"][0]["citations"][0]["chunk_id"]
    assert "generate" in rows["g002"]["timings_ms"]
    assert "Gemini calls" in report["llm_usage"]


def test_parallel_retrieval_finds_the_same_candidates(data_dir: Path) -> None:
    from morocco_legal_rag.retrieve.rewrite import Rewrite

    class Slow:
        name = "slow"

        def rewrite(self, query: str, darija: object) -> Rewrite:
            return Rewrite("الفصل دون مبرر مقبول", ("llm",), extra=("licenciement abusif",))

    found: dict[bool, Candidates] = {}
    for parallel in (False, True):
        retriever = Retriever.open(
            _settings(data_dir, parallel_retrieval=parallel), HashEmbedder(), CountingReranker()
        )
        retriever.rewriter = Slow()
        try:
            found[parallel] = retriever.candidates("wach lpatron y9der yjrini?")
        finally:
            retriever.close()
    sequential, parallel_found = found[False], found[True]
    assert list(parallel_found.rankings) == list(sequential.rankings)
    assert parallel_found.rankings == sequential.rankings
    assert parallel_found.fused == sequential.fused
    assert parallel_found.queries == sequential.queries
    assert {"rewrite", "bm25", "embed", "dense", "fusion"} <= set(parallel_found.timings_ms)


def test_fewer_candidates_are_reranked_when_bm25_and_dense_agree(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(data_dir, rerank_candidates=15, rerank_candidates_agree=4)
    retriever = Retriever.open(settings, HashEmbedder(), CountingReranker())
    try:
        assert retriever.retrievers_agree(
            {"bm25_fr": ["a", "b", "c", "x"], "dense": ["c", "a", "b"], "dense_rewritten": []}
        )
        assert not retriever.retrievers_agree(
            {"bm25_fr": ["a", "b", "d"], "dense": ["a", "b", "c"]}
        )
        # A rewrite's BM25 ranking does not count: only the question as typed.
        assert not retriever.retrievers_agree(
            {
                "bm25_fr": ["x", "y", "z"],
                "bm25_ar_rewritten": ["a", "b", "c"],
                "dense": ["a", "b", "c"],
            }
        )
        assert not retriever.retrievers_agree({"bm25_fr": ["a"], "dense": ["a"]})
        found = retriever.candidates("durée du travail par semaine")
        monkeypatch.setattr(retriever, "retrievers_agree", lambda rankings: False)
        full = retriever.rerank(found)
        monkeypatch.setattr(retriever, "retrievers_agree", lambda rankings: True)
        fewer = retriever.rerank(found)
    finally:
        retriever.close()
    assert len(full.candidate_scores) > 4
    assert len(fewer.candidate_scores) == 4
    assert set(fewer.candidate_scores) <= set(full.candidate_scores)
