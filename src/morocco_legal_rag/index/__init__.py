"""Hybrid index: per-language BM25 (bm25s) plus BGE-M3 dense vectors in local Qdrant.

``analyzers`` tokenises for BM25, ``models`` wraps the embedder and reranker (and their
test fakes), ``store`` builds and opens the index. See ``docs/RETRIEVAL.md``.
"""
