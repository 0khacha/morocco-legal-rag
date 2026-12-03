"""Embedding and reranking models behind small interfaces.

The real models (BGE-M3, bge-reranker-v2-m3) need the ``ml`` extra (``uv sync --extra ml``)
and are downloaded from Hugging Face at a pinned revision. The fakes are deterministic and
dependency-free, for tests and CI: :class:`HashEmbedder` hashes folded tokens into a vector,
so texts sharing words are similar; :class:`OverlapReranker` scores the share of query
tokens found in the text.
"""

from __future__ import annotations

import hashlib
import logging
import math
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Protocol

import numpy as np
import numpy.typing as npt

from morocco_legal_rag.index.analyzers import ar_tokens, fr_tokens

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    import torch

Vectors = npt.NDArray[np.float32]


class Embedder(Protocol):
    """Turns texts into L2-normalised vectors."""

    @property
    def name(self) -> str:
        """Model id and revision, recorded in the index manifest."""
        ...

    @property
    def fake(self) -> bool:
        """True for the test stand-ins (their index is kept apart from the real one)."""
        ...

    @property
    def dim(self) -> int:
        """Vector size."""
        ...

    def encode(self, texts: list[str]) -> Vectors:
        """One normalised row per text."""
        ...


class Reranker(Protocol):
    """Scores (query, text) pairs; higher is more relevant, in [0, 1]."""

    @property
    def name(self) -> str:
        """Model id and revision."""
        ...

    @property
    def fake(self) -> bool:
        """True for the test stand-ins (their index is kept apart from the real one)."""
        ...

    def score(self, query: str, texts: list[str]) -> list[float]:
        """One score per text."""
        ...


def _tokens(text: str) -> list[str]:
    return ar_tokens(text) + fr_tokens(text)


class HashEmbedder:
    """Deterministic bag-of-tokens embedder for tests (no model download)."""

    fake = True

    def __init__(self, dim: int = 256) -> None:
        """Hash tokens into ``dim`` buckets."""
        self._dim = dim

    @property
    def name(self) -> str:
        """Model id and revision."""
        return f"hash-{self._dim}"

    @property
    def dim(self) -> int:
        """Vector size."""
        return self._dim

    def encode(self, texts: list[str]) -> Vectors:
        """One L2-normalised row per text."""
        out = np.zeros((len(texts), self._dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in _tokens(text):
                digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
                value = int.from_bytes(digest, "little")
                out[row, value % self._dim] += 1.0 if value & (1 << 63) else -1.0
            norm = float(np.linalg.norm(out[row]))
            if norm:
                out[row] /= norm
        return out


class OverlapReranker:
    """Share of the query's tokens present in the text (for tests)."""

    fake = True

    @property
    def name(self) -> str:
        """Model id and revision."""
        return "overlap"

    def score(self, query: str, texts: list[str]) -> list[float]:
        """One relevance score in [0, 1] per text."""
        wanted = set(_tokens(query))
        if not wanted:
            return [0.0 for _ in texts]
        return [len(wanted & set(_tokens(t))) / len(wanted) for t in texts]


def set_torch_threads(threads: int) -> None:  # pragma: no cover - needs the ml extra
    """Limit PyTorch's CPU threads (intra-op) for this process."""
    import torch

    torch.set_num_threads(threads)


def _check_fp32(  # pragma: no cover - needs the ml extra
    module: torch.nn.Module, model_id: str
) -> None:
    import torch

    dtypes = {p.dtype for p in module.parameters()}
    if dtypes != {torch.float32}:
        msg = f"{model_id} loaded as {dtypes}, expected float32 on CPU"
        raise RuntimeError(msg)


class BgeM3Embedder:  # pragma: no cover - needs the ml extra and a model download
    """BGE-M3 dense embeddings (1024 dimensions) with sentence-transformers, on CPU (fp32)."""

    fake = False

    def __init__(self, model: str, revision: str, *, max_tokens: int, batch_size: int = 16) -> None:
        """Load ``model`` at ``revision``; texts are truncated to ``max_tokens``."""
        from sentence_transformers import SentenceTransformer

        self._model_id = f"{model}@{revision}"
        self._model: Any = SentenceTransformer(model, revision=revision, device="cpu")
        _check_fp32(self._model, self._model_id)
        self._model.max_seq_length = max_tokens
        self._batch_size = batch_size

    @property
    def name(self) -> str:
        """Model id and revision."""
        return self._model_id

    @property
    def dim(self) -> int:
        """Vector size."""
        return int(self._model.get_sentence_embedding_dimension())

    def release(self) -> None:
        """Drop the model so its memory can be freed."""
        self._model = None

    def encode(self, texts: list[str]) -> Vectors:
        """One L2-normalised row per text."""
        vectors = self._model.encode(
            texts,
            batch_size=self._batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=len(texts) > 100,
        )
        return np.asarray(vectors, dtype=np.float32)


class BgeReranker:  # pragma: no cover - needs the ml extra and a model download
    """bge-reranker-v2-m3 cross-encoder (CPU, fp32); logits mapped to [0, 1] with a sigmoid."""

    fake = False

    def __init__(
        self, model: str, revision: str, *, max_tokens: int = 512, batch_size: int = 8
    ) -> None:
        """Load ``model`` at ``revision``; pairs are truncated to ``max_tokens``."""
        from sentence_transformers import CrossEncoder

        self._model_id = f"{model}@{revision}"
        self._model: Any = CrossEncoder(
            model, revision=revision, device="cpu", max_length=max_tokens
        )
        _check_fp32(self._model.model, self._model_id)
        self._batch_size = batch_size

    def release(self) -> None:
        """Drop the model so its memory can be freed."""
        self._model = None

    @property
    def name(self) -> str:
        """Model id and revision."""
        return self._model_id

    def score(self, query: str, texts: list[str]) -> list[float]:
        """One relevance score in [0, 1] per text."""
        if not texts:
            return []
        import torch

        logits = self._model.predict(
            [(query, t) for t in texts],
            batch_size=self._batch_size,
            activation_fn=torch.nn.Identity(),
            convert_to_numpy=True,
        )
        return [1.0 / (1.0 + math.exp(-float(x))) for x in logits]


def token_counter(  # pragma: no cover - needs the ml extra
    model: str, revision: str
) -> Callable[[str], int]:
    """A function counting the model's tokens in a text (special tokens included)."""
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model, revision=revision)

    def count(text: str) -> int:
        return len(tokenizer(text, add_special_tokens=True)["input_ids"])

    return count
