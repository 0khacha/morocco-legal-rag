"""Runtime settings, loaded from environment variables and an optional ``.env`` file.

The LLM is the operator's choice: ``LLM_PROVIDER`` (openai_compatible or gemini),
``LLM_BASE_URL``, ``LLM_MODEL`` and ``LLM_API_KEY``, with ``REWRITER_*`` and ``JUDGE_*``
overrides; no provider is the default (extractive answers). Secrets (API keys) are only ever
read from the environment; they have no default and are never logged. Former names
(``GEMINI_API_KEY``, ``GEMINI_ANSWER_MODEL``...) still work, with a deprecation warning
(:data:`LEGACY_NAMES`).
"""

from __future__ import annotations

import logging
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Self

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

log = logging.getLogger(__name__)

LLMProvider = Literal["openai_compatible", "gemini", "mock"]
JsonMode = Literal["json_object", "json_schema", "none"]

LEGACY_NAMES: dict[str, str] = {
    "gemini_api_key": "llm_api_key",  # pragma: allowlist secret
    "gemini_answer_model": "llm_model",
    "gemini_answer_timeout": "llm_timeout",
    "gemini_rate_limit_wait": "llm_rate_limit_wait",
    "gemini_answer_thinking_budget": "gemini_thinking_budget",
    "gemini_model": "rewriter_model",
    "gemini_timeout": "rewriter_timeout",
}
"""Former setting names and their replacements (a value given under both: the new one wins)."""

LEGACY_FIELDS = (*LEGACY_NAMES, "groq_api_key", "mistral_api_key")
"""Settings fields kept only to read former names; never set after validation."""

LEGACY_JUDGES: dict[str, dict[str, Any]] = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "key": "groq_api_key",
        "extra_body": {"reasoning_effort": "medium", "include_reasoning": False},
        "tpm": 8000.0,
    },
    "mistral": {"base_url": "https://api.mistral.ai/v1", "key": "mistral_api_key"},
}
"""The judge providers of the former ``JUDGE_PROVIDER`` (groq, mistral), as the generic
settings they stand for. Only used to read old configurations."""

# What an old configuration got without naming a model (kept for old configurations only).
_LEGACY_ANSWER_MODEL = "gemini-3.5-flash-lite"
_LEGACY_REWRITER_MODEL = "gemini-2.5-flash"
_LEGACY_JUDGE_MODEL = "openai/gpt-oss-120b"
_warned: set[str] = set()


def _deprecated(message: str) -> None:
    """Warn once per process about a former setting name or value."""
    if message in _warned:
        return
    _warned.add(message)
    warnings.warn(message, DeprecationWarning, stacklevel=4)
    log.warning("deprecated setting: %s", message)


@dataclass(frozen=True)
class LLMEndpoint:
    """One role's LLM (answers, rewriter, judge), as the settings resolve it."""

    provider: Literal["openai_compatible", "gemini"]
    base_url: str | None
    model: str
    api_key: str | None = field(repr=False)
    extra_body: dict[str, Any]
    timeout: float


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

    # --- LLM provider (answers); REWRITER_* and JUDGE_* default to these -----------------
    llm_provider: LLMProvider | None = Field(
        default=None,
        description="Who writes the answers: openai_compatible (any /chat/completions API, "
        "hosted or local), gemini, or mock (extractive answers only: tests, CI, offline). "
        "Empty: no LLM, every answer is extractive and says so. The CLI, API and page fall "
        "back to extractive answers, with a notice, when the provider gives no response.",
    )
    llm_base_url: str | None = Field(
        default=None,
        description="API root of the provider, e.g. https://host/v1 for openai_compatible "
        "(/chat/completions is added). Required for openai_compatible; gemini has its own.",
    )
    llm_model: str | None = Field(
        default=None, description="Model id, exactly as the provider names it. Required."
    )
    llm_api_key: SecretStr | None = Field(
        default=None,
        description="API key, sent in a header and never logged. Required for gemini; "
        "openai_compatible servers that need none (local ones) may leave it empty.",
    )
    llm_timeout: float = Field(
        default=15.0,
        gt=0,
        description="Seconds per answer call before the extractive fallback (p99 of the "
        "evaluated answer calls: 12 s).",
    )
    llm_rate_limit_wait: float = Field(
        default=0.0,
        ge=0,
        description="Seconds an LLM call (rewrite or answer) may wait in all after a rate "
        "limit (HTTP 429), retrying with exponential backoff, before falling back. 0: no wait "
        "(normal use). mlrag eval and eval-rewrite wait up to 60 s.",
    )
    llm_extra_body: dict[str, Any] = Field(
        default_factory=dict,
        description="openai_compatible only: JSON object merged into every request (provider "
        'options such as {"reasoning_effort": "low"}). Part of the cache keys.',
    )

    # --- query rewriter model (Darija and Arabizi); empty: the LLM_* value ---------------
    rewriter_provider: LLMProvider | None = Field(
        default=None, description="Provider of the rewriter (empty: LLM_PROVIDER)."
    )
    rewriter_base_url: str | None = Field(
        default=None, description="Its API root (empty: LLM_BASE_URL, same provider only)."
    )
    rewriter_model: str | None = Field(
        default=None, description="Its model (empty: LLM_MODEL, same provider only)."
    )
    rewriter_api_key: SecretStr | None = Field(
        default=None, description="Its key (empty: LLM_API_KEY, same provider only)."
    )
    rewriter_timeout: float = Field(
        default=8.0, gt=0, description="Seconds before a rewrite falls back to the lexicon."
    )
    rewriter_extra_body: dict[str, Any] | None = Field(
        default=None, description="openai_compatible request fields (empty: LLM_EXTRA_BODY)."
    )

    # --- answer judge (mlrag judge); empty: the LLM_* value ------------------------------
    judge_provider: LLMProvider | None = Field(
        default=None, description="Provider of the answer judge (empty: LLM_PROVIDER)."
    )
    judge_base_url: str | None = Field(
        default=None, description="Its API root (empty: LLM_BASE_URL, same provider only)."
    )
    judge_model: str | None = Field(
        default=None,
        description="Its model (empty: LLM_MODEL, same provider only); each verdict records "
        "it with the model and system fingerprint the provider reports.",
    )
    judge_api_key: SecretStr | None = Field(
        default=None, description="Its key (empty: LLM_API_KEY, same provider only)."
    )
    judge_timeout: float = Field(default=90.0, gt=0, description="Seconds per judge request.")
    judge_extra_body: dict[str, Any] | None = Field(
        default=None, description="openai_compatible request fields (empty: LLM_EXTRA_BODY)."
    )
    judge_rpm: float = Field(
        default=30.0, gt=0, description="Requests per minute the judge's provider allows."
    )
    judge_tpm: float | None = Field(
        default=None,
        gt=0,
        description="Tokens per minute the judge's provider allows; the judge waits after "
        "each call so its tokens fit. Empty: no token pacing.",
    )
    judge_cache: Path | None = Field(
        default=Path("data") / "cache" / "judgements.jsonl",
        description="Judge verdicts cached on disk (model + prompt version + judged text).",
    )

    # --- provider adapter knobs ------------------------------------------------------------
    openai_compatible_json_mode: JsonMode = Field(
        default="json_object",
        description="How an openai_compatible provider is asked for JSON: json_object "
        "(response_format json_object; the schema goes in the prompt), json_schema (the "
        "schema goes in response_format; LM Studio needs it), or none (prompt only).",
    )
    gemini_thinking_budget: int = Field(
        default=1024,
        ge=-1,
        description="gemini only: thinking tokens per answer (-1: the model decides). "
        "gemini-3.5-flash-lite refuses 0, and 256 or less means no thinking, which cited "
        "the wrong article more often (docs/EVAL_LOG.md).",
    )
    gemini_rewriter_thinking_budget: int | None = Field(
        default=0,
        ge=-1,
        description="gemini only: thinking tokens per rewrite (0: off; -1: the model decides; "
        "empty: the model's default). Part of the rewrite cache key unless empty.",
    )

    # --- deprecated names, read once and moved to the new ones (see LEGACY_NAMES) ---------
    gemini_api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    gemini_answer_model: str | None = Field(default=None, exclude=True)
    gemini_answer_timeout: float | None = Field(default=None, exclude=True)
    gemini_answer_thinking_budget: int | None = Field(default=None, exclude=True)
    gemini_model: str | None = Field(default=None, exclude=True)
    gemini_timeout: float | None = Field(default=None, exclude=True)
    gemini_rate_limit_wait: float | None = Field(default=None, exclude=True)
    groq_api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    mistral_api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)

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
    rerank_candidates_agree: int = Field(
        default=0,
        ge=0,
        description="Rerank only this many fused candidates (pool extras included) when the "
        "question's BM25 and dense rankings have the same top RERANK_AGREE_TOP chunks, in any "
        "order (0: off, always RERANK_CANDIDATES). Off: on the golden set the top 3 never "
        "agree (0 of 477 candidate sets), so it saves nothing.",
    )
    rerank_agree_top: int = Field(
        default=3, ge=1, description="How many top chunks BM25 and dense must share."
    )
    parallel_retrieval: bool = Field(
        default=True,
        description="Search the question as typed (embedding, BM25) while the Gemini rewrite "
        "is on its way, instead of after it (same candidates, less waiting).",
    )
    sources_first: bool = Field(
        default=True,
        description="The answer stream (POST /ask/stream, used by the page) sends the articles "
        "found as soon as retrieval ends, before the answer is written and its citations "
        "checked.",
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
    query_rewriter: Literal["auto", "mock", "llm", "llm+lexicon", "off"] = Field(
        default="auto",
        description="Rewrite queries before retrieval (the original is searched too): auto "
        "(llm when a rewriter model is configured, mock otherwise); mock (reviewed Darija "
        "lexicon terms, rule-based condensing); llm (Darija and Arabizi rewritten by the "
        "rewriter model into an MSA and a French query, the lexicon as fallback); llm+lexicon "
        "(both rewrites searched); off. See docs/RETRIEVAL.md for why llm alone is the default.",
    )

    @property
    def answer_endpoint(self) -> LLMEndpoint | None:
        """The answer model's provider, model, URL and key (None: extractive answers)."""
        return self._endpoint(
            self.llm_provider,
            self.llm_base_url,
            self.llm_model,
            self.llm_api_key,
            self.llm_extra_body,
            self.llm_timeout,
        )

    @property
    def rewriter_endpoint(self) -> LLMEndpoint | None:
        """The rewriter model (each ``REWRITER_*`` setting, or its ``LLM_*`` value)."""
        return self._role_endpoint(
            self.rewriter_provider,
            self.rewriter_base_url,
            self.rewriter_model,
            self.rewriter_api_key,
            self.rewriter_extra_body,
            self.rewriter_timeout,
        )

    @property
    def judge_endpoint(self) -> LLMEndpoint | None:
        """The judge model (each ``JUDGE_*`` setting, or its ``LLM_*`` value)."""
        return self._role_endpoint(
            self.judge_provider,
            self.judge_base_url,
            self.judge_model,
            self.judge_api_key,
            self.judge_extra_body,
            self.judge_timeout,
        )

    def _role_endpoint(
        self,
        provider: LLMProvider | None,
        base_url: str | None,
        model: str | None,
        api_key: SecretStr | None,
        extra_body: dict[str, Any] | None,
        timeout: float,
    ) -> LLMEndpoint | None:
        """A role's settings; the empty ones inherit ``LLM_*`` when the provider is the same."""
        same = provider is None or provider == self.llm_provider
        return self._endpoint(
            provider or self.llm_provider,
            base_url or (self.llm_base_url if same else None),
            model or (self.llm_model if same else None),
            api_key or (self.llm_api_key if same else None),
            extra_body if extra_body is not None else self.llm_extra_body,
            timeout,
        )

    @staticmethod
    def _endpoint(
        provider: LLMProvider | None,
        base_url: str | None,
        model: str | None,
        api_key: SecretStr | None,
        extra_body: dict[str, Any],
        timeout: float,
    ) -> LLMEndpoint | None:
        if provider is None or provider == "mock":
            return None
        return LLMEndpoint(
            provider=provider,
            base_url=base_url,
            model=model or "",
            api_key=api_key.get_secret_value() if api_key is not None else None,
            extra_body=dict(extra_body),
            timeout=timeout,
        )

    @property
    def active_llm(self) -> Literal["openai_compatible", "gemini", "mock"]:
        """Who writes answers: the configured provider, or mock (extractive) without one."""
        endpoint = self.answer_endpoint
        return "mock" if endpoint is None else endpoint.provider

    @property
    def active_rewriter(self) -> str:
        """``QUERY_REWRITER`` with ``auto`` resolved: llm with a rewriter model, mock without."""
        if self.query_rewriter == "auto":
            return "llm" if self.rewriter_endpoint is not None else "mock"
        return self.query_rewriter

    generation_cache: Path | None = Field(
        default=Path("data") / "cache" / "generations.jsonl",
        description="LLM answers cached on disk (provider, model, its knobs and the full "
        "request), so evaluations are reproducible and spend no quota twice.",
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

    @model_validator(mode="before")
    @classmethod
    def _former_names(cls, data: object) -> object:
        """Move former setting names and values to the current ones, with a warning."""
        if not isinstance(data, dict):
            return data
        return migrate_legacy(data)

    @model_validator(mode="after")
    def _check_llm_settings(self) -> Self:
        for role, endpoint in (
            ("LLM", self.answer_endpoint),
            ("REWRITER", self.rewriter_endpoint),
            ("JUDGE", self.judge_endpoint),
        ):
            if endpoint is None:
                continue
            provider = endpoint.provider
            if provider == "gemini" and not endpoint.api_key:
                msg = (
                    f"{role}_PROVIDER=gemini requires {role}_API_KEY (formerly "
                    "GEMINI_API_KEY; see .env.example)."
                )
                raise ValueError(msg)
            if not endpoint.model:
                msg = f"{role}_PROVIDER={provider} requires {role}_MODEL (see .env.example)."
                raise ValueError(msg)
            if provider == "openai_compatible" and not endpoint.base_url:
                msg = (
                    f"{role}_PROVIDER=openai_compatible requires {role}_BASE_URL "
                    "(see .env.example)."
                )
                raise ValueError(msg)
        if self.query_rewriter.startswith("llm") and self.rewriter_endpoint is None:
            msg = (
                f"QUERY_REWRITER={self.query_rewriter} requires a rewriter model: set "
                "LLM_PROVIDER (or REWRITER_PROVIDER) and its model (see .env.example)."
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


def _given(data: dict[str, Any], name: str) -> bool:
    value = data.get(name)
    return value is not None and value != ""


def migrate_legacy(data: dict[str, Any]) -> dict[str, Any]:
    """Settings input with the former names and values replaced by the current ones.

    Each former name in use is warned about once per process. An old configuration (a
    Gemini key and no provider, or ``JUDGE_PROVIDER=groq``) keeps working as before,
    models included.
    """
    data = dict(data)
    legacy_gemini = _given(data, "gemini_api_key")
    for old, new in LEGACY_NAMES.items():
        if _given(data, old):
            _deprecated(f"{old.upper()} is deprecated: use {new.upper()}")
            if not _given(data, new):
                data[new] = data[old]
        data.pop(old, None)

    provider = data.get("llm_provider")
    if provider == "auto":
        _deprecated(
            "LLM_PROVIDER=auto is deprecated: set LLM_PROVIDER (openai_compatible or gemini), "
            "or leave it empty for extractive answers"
        )
        provider = "gemini" if legacy_gemini else None
        data["llm_provider"] = provider
    elif not _given(data, "llm_provider") and legacy_gemini:
        _deprecated("GEMINI_API_KEY without LLM_PROVIDER is deprecated: set LLM_PROVIDER=gemini")
        provider = data["llm_provider"] = "gemini"
    if legacy_gemini and provider == "gemini":
        if not _given(data, "llm_model"):
            _deprecated(f"no LLM_MODEL: the former default {_LEGACY_ANSWER_MODEL} is used")
            data["llm_model"] = _LEGACY_ANSWER_MODEL
        if not _given(data, "rewriter_model") and not _given(data, "rewriter_provider"):
            _deprecated(f"no REWRITER_MODEL: the former default {_LEGACY_REWRITER_MODEL} is used")
            data["rewriter_model"] = _LEGACY_REWRITER_MODEL

    rewriter = data.get("query_rewriter")
    if isinstance(rewriter, str) and rewriter.startswith("gemini"):
        current = rewriter.replace("gemini", "llm", 1)
        _deprecated(f"QUERY_REWRITER={rewriter} is deprecated: use {current}")
        data["query_rewriter"] = current

    judge = data.get("judge_provider")
    legacy_judge = judge if judge in LEGACY_JUDGES else None
    configured = any(
        _given(data, name)
        for name in ("judge_provider", "judge_base_url", "judge_model", "judge_api_key")
    )
    if legacy_judge is None and not configured and _given(data, "groq_api_key"):
        legacy_judge = "groq"  # the former default judge
    if legacy_judge is not None:
        spec = LEGACY_JUDGES[legacy_judge]
        _deprecated(
            f"JUDGE_PROVIDER={legacy_judge} (or {spec['key'].upper()} alone) is deprecated: set "
            f"JUDGE_PROVIDER=openai_compatible, JUDGE_BASE_URL={spec['base_url']}, "
            "JUDGE_MODEL and JUDGE_API_KEY"
        )
        data["judge_provider"] = "openai_compatible"
        if not _given(data, "judge_base_url"):
            data["judge_base_url"] = spec["base_url"]
        if not _given(data, "judge_api_key") and _given(data, spec["key"]):
            data["judge_api_key"] = data[spec["key"]]
        if not _given(data, "judge_model"):
            data["judge_model"] = _LEGACY_JUDGE_MODEL
        if data.get("judge_extra_body") is None and "extra_body" in spec:
            data["judge_extra_body"] = spec["extra_body"]
        if not _given(data, "judge_tpm") and "tpm" in spec:
            data["judge_tpm"] = spec["tpm"]
    for name in ("groq_api_key", "mistral_api_key"):
        if _given(data, name) and legacy_judge is None:
            _deprecated(f"{name.upper()} is deprecated and unused: use JUDGE_API_KEY")
        data.pop(name, None)
    return data
