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

SPACE_PRESET: dict[str, object] = {
    "rerank_query": "msa",
    "rerank_candidates": 15,
    "rerank_pool_extra": 1,
    "rerank_pool_max": 20,
}
"""Defaults under ``SPACE_MODE=true`` (a slow CPU: a free Space, a 2-OCPU ARM instance):
fewer reranked chunks. A setting given explicitly (environment, ``.env``, arguments) still
wins.

15 candidates and 1 pool extra per ranking instead of 3: within one question of the default
Recall@5 on the 151 reviewed questions (109/124 against 110/124), about 16% fewer reranked
pairs on Gemini questions. 10 or 12 candidates lost 6 or 4 questions. The cap (20) bounds
the worst case; the largest pool measured was 19.

``rerank_query=msa``: a Gemini rewrite is reranked once (against its MSA query) instead of
twice. On 2 cores it halves the Darija and Arabizi rerank time (median 8.0 s to 4.0 s) for
2 of 26 answerable Darija and Arabizi questions in Recall@5 (24 to 22, drafts included; no
change on the 14 reviewed ones). See docs/DEPLOY.md."""

# Hugging Face commits, pinned for reproducible indexes.
EMBEDDING_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"  # pragma: allowlist secret
RERANKER_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"  # pragma: allowlist secret

LLMProvider = Literal["auto", "gemini", "mock"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]
RerankerBackend = Literal["fp32", "onnx-int8", "onnx-hub"]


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

    llm_provider: LLMProvider = Field(
        default="auto",
        description="Who writes answers (CLI, API, page, evaluations): auto (Gemini with "
        "GEMINI_API_KEY, else the extractive fallback), gemini (requires the key) or mock (the "
        "extractive answerer only: tests, CI, offline runs). With Gemini, the CLI, API and page "
        "fall back to extractive answers, with a notice, when it is unavailable.",
    )
    gemini_api_key: SecretStr | None = None
    mistral_api_key: SecretStr | None = Field(
        default=None, description="Mistral API key, for JUDGE_PROVIDER=mistral."
    )
    groq_api_key: SecretStr | None = Field(
        default=None, description="Groq API key, for JUDGE_PROVIDER=groq."
    )
    judge_provider: Literal["groq", "mistral"] = Field(
        default="groq", description="Who runs the answer judge (mlrag judge): groq or mistral."
    )
    judge_model: str = Field(
        default="openai/gpt-oss-120b",
        description="Exact model id of the answer judge; each verdict also records the model "
        "and system fingerprint the provider reports.",
    )
    judge_rpm: float = Field(
        default=30.0, gt=0, description="Requests per minute the judge provider allows."
    )
    judge_tpm: float | None = Field(
        default=8000.0,
        gt=0,
        description="Tokens per minute the judge provider allows (Groq free tier, gpt-oss-120b: "
        "8000); the judge waits after each call so its tokens fit. Empty: no token pacing.",
    )
    judge_cache: Path | None = Field(
        default=Path("data") / "cache" / "judgements.jsonl",
        description="Judge verdicts cached on disk (model + prompt version + judged text).",
    )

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
    rerank_query: Literal["all", "rewrites", "msa"] = Field(
        default="rewrites",
        description="What the reranker scores the candidates against when an LLM rewrote the "
        "query (best score kept): all (the question and each rewrite: 3 passes with Gemini); "
        "rewrites (the MSA and French rewrites, not the typed question: 2 passes); msa (the "
        "MSA rewrite only: 1 pass). The typed question is still searched (BM25, dense) in "
        "every mode. Lexicon rewrites always use all.",
    )
    rerank_pool_max: int = Field(
        default=0,
        ge=0,
        description="At most this many chunks go to the reranker, pool extras included, best "
        "fused first (0: no cap).",
    )
    answer_cache_size: int = Field(
        default=256,
        ge=0,
        description="The API keeps the last N answers in memory and answers a repeated "
        "question from them (0: off). Answers made with a fallback rewrite are not kept.",
    )
    embedding_cache_size: int = Field(
        default=1024,
        ge=0,
        description="Query embeddings kept in memory by the retriever (0: off).",
    )
    space_mode: bool = Field(
        default=False,
        description="Fast defaults for a slow CPU such as a free Hugging Face Space (see "
        "SPACE_PRESET); settings given explicitly still win. The container sets it in space "
        "mode.",
    )
    reranker_backend: RerankerBackend = Field(
        default="onnx-int8",
        description="onnx-int8 (needs the ml and onnx extras; exported once, cached), fp32 "
        "(PyTorch), or onnx-hub (the int8 ONNX file the model's Hub repo ships, for models "
        "such as jina-reranker-v2 that cannot be exported here). 'torch' is accepted for fp32.",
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
        "0.05: the lowest threshold keeping correct refusals at 90% or more (docs/EVAL_LOG.md).",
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
    query_rewriter: Literal["auto", "mock", "gemini", "gemini+lexicon", "off"] = Field(
        default="auto",
        description="Rewrite queries before retrieval (the original is searched too): auto "
        "(gemini when GEMINI_API_KEY is set, mock otherwise); mock (reviewed Darija lexicon "
        "terms, rule-based condensing); gemini (Darija and Arabizi rewritten by Gemini into "
        "an MSA and a French query, the lexicon as fallback); gemini+lexicon (both rewrites "
        "searched); off. See docs/RETRIEVAL.md for why gemini alone is the default.",
    )

    @property
    def active_llm(self) -> Literal["gemini", "mock"]:
        """``LLM_PROVIDER`` with ``auto`` resolved: gemini with a key, mock without."""
        if self.llm_provider == "auto":
            return "gemini" if self.gemini_api_key is not None else "mock"
        return self.llm_provider

    @property
    def active_rewriter(self) -> str:
        """``QUERY_REWRITER`` with ``auto`` resolved: gemini with a key, mock without."""
        if self.query_rewriter == "auto":
            return "gemini" if self.gemini_api_key is not None else "mock"
        return self.query_rewriter

    gemini_model: str = Field(
        default="gemini-2.5-flash", description="Gemini model of the query rewriter."
    )
    gemini_timeout: float = Field(
        default=8.0, gt=0, description="Seconds before a Gemini rewrite falls back to the lexicon."
    )
    gemini_rate_limit_wait: float = Field(
        default=0.0,
        ge=0,
        description="Seconds a Gemini call (rewrite or answer) may wait in all after a rate "
        "limit (HTTP 429), retrying with exponential backoff, before falling back to the lexicon "
        "or refusing. 0: no wait (normal use). mlrag eval and eval-rewrite wait up to 60 s.",
    )
    gemini_answer_model: str = Field(
        default="gemini-3.5-flash-lite",
        description="Gemini model that writes answers when LLM_PROVIDER=gemini.",
    )
    gemini_answer_timeout: float = Field(
        default=30.0, gt=0, description="Seconds per Gemini answer call before refusing."
    )
    gemini_answer_thinking_budget: int = Field(
        default=1024,
        ge=-1,
        description="Thinking tokens Gemini may use per answer (0: off; -1: the model decides).",
    )
    generation_cache: Path | None = Field(
        default=Path("data") / "cache" / "generations.jsonl",
        description="Gemini answers cached on disk (model + thinking budget + full request), "
        "so evaluations are reproducible and spend no quota twice.",
    )
    rewrite_cache: Path | None = Field(
        default=Path("data") / "cache" / "rewrites.jsonl",
        description="LLM rewrites cached on disk (question + model + prompt version), so "
        "evaluations are reproducible and cheap. Empty: no cache.",
    )
    rewrite_llm_long_french: bool = Field(
        default=False,
        description="Also send long French or Arabic questions (15+ words) to the LLM "
        "rewriter, not only Darija and Arabizi.",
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

    # API and web page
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

    @model_validator(mode="before")
    @classmethod
    def _space_preset(cls, data: object) -> object:
        """Under ``SPACE_MODE``, fill the settings not given explicitly from the preset."""
        if not isinstance(data, dict):
            return data
        flag = data.get("space_mode")
        if flag is True or str(flag).strip().lower() in ("1", "true", "yes", "on"):
            data = {**SPACE_PRESET, **data}
        return data

    @model_validator(mode="after")
    def _require_key_for_gemini(self) -> Self:
        if self.llm_provider == "gemini" and self.gemini_api_key is None:
            msg = "LLM_PROVIDER=gemini requires GEMINI_API_KEY to be set (see .env.example)."
            raise ValueError(msg)
        if self.query_rewriter.startswith("gemini") and self.gemini_api_key is None:
            msg = (
                f"QUERY_REWRITER={self.query_rewriter} requires GEMINI_API_KEY to be set "
                "(see .env.example)."
            )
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
