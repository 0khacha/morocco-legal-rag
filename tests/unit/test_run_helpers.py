from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml

from morocco_legal_rag.config import Settings
from morocco_legal_rag.generate.samples import load_samples
from morocco_legal_rag.retrieve.smoke import SmokeRow, SmokeRun, percentile
from morocco_legal_rag.utils.cpu import _linux_cores, physical_cores
from morocco_legal_rag.utils.memory import peak_rss_mb

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parents[2]


def test_fake_models_get_their_own_index_paths() -> None:
    settings = Settings()
    fake = settings.for_models(fake=True)
    assert fake.index_dir == Path("data") / "index-fake"
    assert fake.qdrant_path == Path("data") / "qdrant-fake"
    assert settings.for_models(fake=False) is settings
    assert settings.index_dir == Path("data") / "index"  # unchanged


def test_torch_threads_default_to_physical_cores(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings().torch_threads == physical_cores()
    monkeypatch.setenv("TORCH_THREADS", "")  # empty in .env: the default
    assert Settings().torch_threads == physical_cores()
    monkeypatch.setenv("TORCH_THREADS", "2")
    assert Settings().torch_threads == 2


def test_physical_cores_is_at_most_the_logical_count() -> None:
    assert 1 <= physical_cores() <= (os.cpu_count() or 1)


def test_linux_cores_count_distinct_package_core_pairs(tmp_path: Path) -> None:
    for cpu, (package, core) in enumerate([(0, 0), (0, 0), (0, 1), (1, 0)]):
        topology = tmp_path / f"cpu{cpu}" / "topology"
        topology.mkdir(parents=True)
        (topology / "physical_package_id").write_text(str(package))
        (topology / "core_id").write_text(str(core))
    assert _linux_cores(tmp_path) == 3


def test_percentile_interpolates() -> None:
    assert percentile([1.0, 2.0, 3.0, 4.0, 5.0], 50) == 3.0
    assert percentile([10.0, 20.0], 90) == pytest.approx(19.0)
    assert percentile([7.0], 90) == 7.0


def _row(rerank: float, score: float | None) -> SmokeRow:
    return SmokeRow("q", "fr", "q", ["1"], 1, None, None, score, None, {"rerank": rerank})


def test_rerank_stats_skip_queries_that_were_not_reranked() -> None:
    run = SmokeRun("on", True, True, [_row(100, 0.9), _row(0.1, None), _row(300, 0.5)])
    assert run.rerank_ms() == [100, 300]
    assert run.rerank_stats() == (200, pytest.approx(280))
    assert SmokeRun("off", False, False, [_row(0.1, None)]).rerank_stats() is None


def test_peak_ram_is_reported() -> None:
    peak = peak_rss_mb()
    assert peak is not None
    assert peak > 1


def test_committed_samples_cover_the_requested_kinds() -> None:
    samples = load_samples(REPO / "data" / "eval" / "phase5_samples.yaml")
    titles = [s.title for s in samples]
    assert len(samples) == 7
    assert sum(t.startswith("French") for t in titles) == 2
    assert titles.count("Arabic") == 2
    assert "Darija" in titles
    assert "No answer in the law" in titles
    assert [s.fault for s in samples if s.fault] == ["paraphrase"]


def test_unknown_fault_in_samples_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "s.yaml"
    path.write_text(
        yaml.safe_dump({"samples": [{"title": "x", "question": "y", "fault": "nope"}]}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown fault"):
        load_samples(path)
