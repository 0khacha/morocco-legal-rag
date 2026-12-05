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
from pathlib import Path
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


class OnnxInt8Reranker:  # pragma: no cover - needs the ml and onnx extras and a model download
    """bge-reranker-v2-m3 exported to ONNX with int8 dynamic quantization, run by onnxruntime.

    The export (``torch.onnx``) and quantization (``onnxruntime.quantization``) run once and
    are cached under ``cache_dir``; scores go through the same sigmoid as :class:`BgeReranker`.

    Every pair is scored on its own: there is no batching. Dynamic quantization computes
    activation scales over the whole input (padding included), so in a batch a pair's score
    depends on the other pairs: on the smoke set, batches of 8 moved scores by up to 0.126
    against single pairs (the fp32 reranker: 5e-10). One pair at a time makes every score
    independent of the other candidates, and is also faster on CPU (1.4 s against 2.4 s for
    15 pairs: no padding to the longest pair).
    """

    fake = False

    def __init__(
        self,
        model: str,
        revision: str,
        *,
        cache_dir: Path,
        max_tokens: int = 512,
        threads: int = 4,
    ) -> None:
        """Export and quantize on first use, then open an onnxruntime session."""
        import onnxruntime as ort
        from transformers import AutoTokenizer

        self._model_id = f"{model}@{revision}+onnx-int8"
        self._tokenizer: Any = AutoTokenizer.from_pretrained(model, revision=revision)
        self._max_tokens = max_tokens
        folder = cache_dir / f"{model.replace('/', '--')}@{revision}"
        quantized = folder / "model_int8.onnx"
        if not quantized.is_file():
            _export_int8(model, revision, folder)
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self._session: Any = ort.InferenceSession(
            str(quantized), options, providers=["CPUExecutionProvider"]
        )
        self._inputs = {i.name for i in self._session.get_inputs()}

    @property
    def name(self) -> str:
        """Model id, revision and backend."""
        return self._model_id

    def release(self) -> None:
        """Drop the session so its memory can be freed."""
        self._session = None

    def score(self, query: str, texts: list[str]) -> list[float]:
        """One relevance score in [0, 1] per text, each pair scored on its own."""
        return [self._score_pair(query, text) for text in texts]

    def _score_pair(self, query: str, text: str) -> float:
        encoded = self._tokenizer(
            query, text, truncation=True, max_length=self._max_tokens, return_tensors="np"
        )
        feed = {k: v.astype(np.int64) for k, v in encoded.items() if k in self._inputs}
        logit = float(self._session.run(None, feed)[0].reshape(-1)[0])
        return 1.0 / (1.0 + math.exp(-logit))


class OnnxHubReranker(OnnxInt8Reranker):  # pragma: no cover - needs the onnx extra and a download
    """A cross-encoder whose Hub repo ships its own ONNX export (e.g. ``onnx/model_int8.onnx``).

    Used to benchmark other rerankers (jina-reranker-v2-base-multilingual) against the
    default without exporting them here; scored like :class:`OnnxInt8Reranker`, one pair at
    a time through a sigmoid.
    """

    def __init__(
        self,
        model: str,
        revision: str,
        *,
        onnx_file: str = "onnx/model_int8.onnx",
        max_tokens: int = 512,
        threads: int = 4,
    ) -> None:
        """Download the repo's ONNX file (cached by the Hub client) and open a session."""
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from transformers import AutoTokenizer

        self._model_id = f"{model}@{revision}+{onnx_file}"
        self._tokenizer = AutoTokenizer.from_pretrained(model, revision=revision)
        self._max_tokens = max_tokens
        path = hf_hub_download(model, onnx_file, revision=revision)
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self._session = ort.InferenceSession(path, options, providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self._session.get_inputs()}


def _export_int8(model: str, revision: str, folder: Path) -> None:  # pragma: no cover
    """Export the cross-encoder to ONNX (fp32), then quantize its weights to int8."""
    import torch
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    folder.mkdir(parents=True, exist_ok=True)
    tokenizer = AutoTokenizer.from_pretrained(model, revision=revision)
    network = AutoModelForSequenceClassification.from_pretrained(model, revision=revision)
    network.eval()
    sample = tokenizer(["query"], ["a passage of text"], return_tensors="pt")
    fp32 = folder / "model_fp32.onnx"
    batch, length = torch.export.Dim("batch"), torch.export.Dim("length")
    torch.onnx.export(
        network,
        (),
        str(fp32),
        kwargs={"input_ids": sample["input_ids"], "attention_mask": sample["attention_mask"]},
        input_names=["input_ids", "attention_mask"],
        output_names=["logits"],
        dynamic_shapes={
            "input_ids": {0: batch, 1: length},
            "attention_mask": {0: batch, 1: length},
        },
        external_data=True,
    )
    quantize_dynamic(
        str(fp32),
        str(folder / "model_int8.onnx"),
        weight_type=QuantType.QInt8,
        use_external_data_format=True,
    )
    for path in folder.glob("model_fp32.onnx*"):  # the fp32 export is only an intermediate
        path.unlink()


class CachedOnlyEmbedder:
    """Stands in for the embedder when every query's candidates are already cached.

    It carries the index's embedder name, so the manifest check passes, and refuses to encode:
    a rerank-only evaluation run then never loads the embedding model.
    """

    def __init__(self, name: str, *, fake: bool, dim: int = 0) -> None:
        """Pretend to be the embedder called ``name``."""
        self._name = name
        self._fake = fake
        self._dim = dim

    @property
    def name(self) -> str:
        """The index's embedder name."""
        return self._name

    @property
    def fake(self) -> bool:
        """Whether the index is a fake one."""
        return self._fake

    @property
    def dim(self) -> int:
        """Unknown (never encodes)."""
        return self._dim

    def encode(self, texts: list[str]) -> Vectors:
        """Never called when the cache is complete."""
        msg = "query not in the candidate cache: run without the cache-only embedder"
        raise RuntimeError(msg)


class NoReranker:
    """Stands in for the reranker when only retrieval candidates are computed."""

    def __init__(self, *, fake: bool) -> None:
        """Match the embedder's kind (fake or real) for the index check."""
        self._fake = fake

    @property
    def name(self) -> str:
        """No model."""
        return "none"

    @property
    def fake(self) -> bool:
        """Whether it stands beside a fake embedder."""
        return self._fake

    def score(self, query: str, texts: list[str]) -> list[float]:
        """Never called by a candidates-only run."""
        msg = "no reranker loaded (candidates-only run)"
        raise RuntimeError(msg)
