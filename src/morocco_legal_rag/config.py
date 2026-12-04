"""Runtime settings, loaded from environment variables and an optional ``.env`` file.

Secrets (the Gemini API key) are only ever read from the environment; they have no
default and are never logged.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from morocco_legal_rag.utils.cpu import physical_cores

# Hugging Face commits, pinned for reproducible indexes.
EMBEDDING_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"  # pragma: allowlist secret
RERANKER_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"  # pragma: allowlist secret

LLMProvider = Literal["mock", "gemini"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]
RerankerBackend = Literal["fp32", "onnx-int8"]


class Settings(BaseSettings):
    """Application settings.

    Every field can be overridden by an environment variable of the same name
    (case-insensitive), e.g. ``LLM_PROVIDER=gemini``.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
        env_ignore_empty=True,  # an empty value in .env means "use the default"
    )

    llm_provider: LLMProvider = "mock"
    gemini_api_key: SecretStr | None = None

    data_dir: Path = Path("data")
    qdrant_path: Path = Path("data") / "qdrant"

    index_dir: Path = Field(
        default=Path("data") / "index", description="BM25 indexes and the index manifest."
    )

    embedding_model: str = "BAAI/bge-m3"
    embedding_revision: str = EMBEDDING_REVISION
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    reranker_revision: str = RERANKER_REVISION
    token_cap: int = Field(default=512, ge=64, description="Max BGE-M3 tokens per embed_text.")

    bm25_ar_prefixes: bool = Field(
        default=True, description="Strip Arabic clitic prefixes (و ف ب ل ك + ال) for BM25."
    )
    bm25_fr_analyzer: bool = Field(
        default=True, description="French BM25: fold accents, split elisions, drop stopwords."
    )
    retrieve_top_n: int = Field(default=50, ge=1, description="Candidates from BM25 and dense.")
    rrf_k: int = Field(default=60, ge=1)
    rerank_candidates: int = Field(default=15, ge=1, description="Fused candidates reranked.")
    rerank_pool_extra: int = Field(
        default=3,
        ge=0,
        description="Also rerank the top N chunks of each BM25 and dense ranking (0: off). "
        "3: recall@5 81% -> 82%, false refusals 26% -> 25%, correct refusals unchanged.",
    )
    reranker_backend: RerankerBackend = Field(
        default="onnx-int8",
        description="onnx-int8 (needs the ml and onnx extras; exported once, cached) or fp32 "
        "(PyTorch). 'torch' is accepted for fp32.",
    )
    rerank_max_tokens: int = Field(
        default=256, ge=32, description="Query + chunk tokens seen by the reranker."
    )
    top_k: int = Field(default=5, ge=1, description="Results returned after reranking.")
    refusal_threshold: float = Field(
        default=0.05,
        ge=0.0,
        le=1.0,
        description="Refuse when the top rerank score is below this (named articles bypass it). "
        "0.05: the lowest threshold keeping correct refusals at 90% or more (RECOMMENDATIONS.md).",
    )
    scope_file: Path | None = Field(
        default=Path("data") / "scope" / "out_of_scope.yaml",
        description="Nearby domains that are not indexed, with trigger terms (scope check).",
    )
    scope_confident_score: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="A strong out-of-scope match refuses only when the top rerank score is "
        "below this (a confident in-scope hit always wins).",
    )
    query_rewriter: Literal["mock", "gemini", "off"] = Field(
        default="mock",
        description="Rewrite queries before retrieval (the original is searched too): mock "
        "(reviewed Darija lexicon terms, rule-based condensing), gemini (phase 10 stub), off.",
    )
    rewrite_condense: bool = Field(
        default=False,
        description="Mock rewriter: condense long questions to the question (off by default: "
        "fewer false refusals, but a second rerank pass and lower citation accuracy).",
    )
    laws_dir: Path = Field(
        default=Path("data") / "laws",
        description="Per-law settings: <law_id>/parse.yaml (how its PDFs are split).",
    )
    law_aliases: Path = Field(
        default=Path("data") / "laws" / "aliases.yaml",
        description="How users name each law; a named law restricts lookup and retrieval.",
    )
    darija_lexicon: Path = Field(
        default=Path("data") / "lexicons" / "darija_msa.yaml",
        description="Darija to MSA terms; only reviewed entries rewrite queries.",
    )

    torch_threads: int = Field(
        default_factory=physical_cores,
        ge=1,
        description="CPU threads used by the embedder and reranker (default: physical cores).",
    )

    # API and demo page (phase 8)
    api_port: int = Field(
        default=8010, ge=1, le=65535, description="Port of mlrag serve and compose's API."
    )
    ui_port: int = Field(
        default=8510, ge=1, le=65535, description="Port of mlrag ui and compose's page."
    )
    debug_search: bool = Field(
        default=False, description="Serve POST /search (retrieval debugging). Never in public."
    )
    rate_limit_per_minute: int = Field(
        default=10, ge=0, description="Questions per minute and client IP on /ask (0: no limit)."
    )
    max_question_chars: int = Field(default=1000, ge=10, description="Longest question accepted.")
    trust_forwarded_for: bool = Field(
        default=False,
        description="Take the client IP from X-Forwarded-For (behind a trusted proxy only).",
    )

    seed: int = Field(default=42, ge=0)
    log_level: LogLevel = "INFO"

    @field_validator("reranker_backend", mode="before")
    @classmethod
    def _torch_means_fp32(cls, value: object) -> object:
        """Accept the old name ``torch`` for the fp32 backend."""
        return "fp32" if isinstance(value, str) and value.lower() == "torch" else value

    @model_validator(mode="after")
    def _require_key_for_gemini(self) -> Self:
        if self.llm_provider == "gemini" and self.gemini_api_key is None:
            msg = "LLM_PROVIDER=gemini requires GEMINI_API_KEY to be set (see .env.example)."
            raise ValueError(msg)
        return self

    @property
    def raw_dir(self) -> Path:
        """Directory holding downloaded source files (gitignored)."""
        return self.data_dir / "raw"

    @property
    def processed_dir(self) -> Path:
        """Directory holding extracted text and chunks."""
        return self.data_dir / "processed"

    @property
    def manifest_path(self) -> Path:
        """Path to the source manifest."""
        return self.data_dir / "manifest.yaml"

    def for_models(self, *, fake: bool) -> Settings:
        """These settings, with the index paths for real or fake models.

        A fake index (hash embedder) lives next to the real one, in ``<index_dir>-fake`` and
        ``<qdrant_path>-fake``, so building it never touches the real index.
        """
        if not fake:
            return self
        return self.model_copy(
            update={
                "index_dir": self.index_dir.with_name(f"{self.index_dir.name}-fake"),
                "qdrant_path": self.qdrant_path.with_name(f"{self.qdrant_path.name}-fake"),
            }
        )
