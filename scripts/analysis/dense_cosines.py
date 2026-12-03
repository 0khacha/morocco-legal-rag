"""Top-1 dense cosine of every golden question, written as JSON (needs the ml extra).

    uv run python scripts/analysis/dense_cosines.py OUT.json

Loads the embedder only, so it fits next to little free RAM. Used by
``two_signal_refusal.py``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from qdrant_client import QdrantClient

from morocco_legal_rag.cli import _embedder
from morocco_legal_rag.config import Settings
from morocco_legal_rag.evaluation.golden import load_golden
from morocco_legal_rag.index.store import COLLECTION


def main(out: Path) -> None:
    """Embed every golden question and record its best cosine in the index."""
    settings = Settings()
    embedder = _embedder(settings, fake=False)
    golden = load_golden(Path("data/eval/golden.yaml")).entries
    vectors = embedder.encode([entry.question for entry in golden])
    client = QdrantClient(path=str(settings.qdrant_path))
    try:
        cosines = {
            entry.id: client.query_points(COLLECTION, query=vector.tolist(), limit=1)
            .points[0]
            .score
            for entry, vector in zip(golden, vectors, strict=True)
        }
    finally:
        client.close()
    out.write_text(json.dumps(cosines), encoding="utf-8")
    print(f"{len(cosines)} cosines, {min(cosines.values()):.3f} to {max(cosines.values()):.3f}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
