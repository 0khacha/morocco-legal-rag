"""The FastAPI application.

The embedder, the reranker and the index are loaded once, at startup, in one process
(local Qdrant holds a file lock, so there is one worker). If loading fails (no index, a
stale one, a missing model), the app still starts: ``/health`` answers and ``/ready`` says
why it is not ready, so a container's health check shows the cause.

Endpoints: ``GET /health`` (alive), ``GET /ready`` (models and index loaded), ``GET /laws``
(the indexed texts, their titles and version labels), ``POST /ask`` (an answer with its
sources, or a refusal), ``GET /articles/{law_id}/{number}`` (an article in every indexed
language), ``GET /queue`` (busy / waiting), and ``POST /search`` only when ``DEBUG_SEARCH``
is true.

One question is answered at a time (the models are CPU-bound and memory is the limit):
others wait, and ``/queue`` says so. ``/ask`` is rate-limited per client IP
(``RATE_LIMIT_PER_MINUTE``). Logs record the answer language, the outcome, the laws cited
and timings, never the question text.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from morocco_legal_rag import __version__
from morocco_legal_rag.api.ratelimit import RateLimiter
from morocco_legal_rag.api.schemas import (
    ArticleOut,
    ArticleText,
    AskRequest,
    AskResponse,
    QueueOut,
    SearchHit,
    SearchRequest,
    answer_out,
    direction,
)
from morocco_legal_rag.article_ref import canonical_article_number
from morocco_legal_rag.config import Settings
from morocco_legal_rag.generate.answer import Answerer, version_label
from morocco_legal_rag.generate.llm import MockLLM
from morocco_legal_rag.schemas import Language

log = logging.getLogger(__name__)

if TYPE_CHECKING:
    from morocco_legal_rag.index.models import Embedder, Reranker
    from morocco_legal_rag.retrieve.search import Retriever


@dataclass
class Service:
    """What the endpoints use, set up at startup."""

    settings: Settings
    fake: bool
    retriever: Retriever | None = None
    answerer: Answerer | None = None
    embedder: Embedder | None = None
    reranker: Reranker | None = None
    error: str | None = None
    laws: list[dict[str, Any]] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        """Models and index are loaded."""
        return self.answerer is not None and self.error is None


def load_service(settings: Settings, *, fake: bool = False) -> Service:
    """Load the models and open the index; on failure, record why."""
    from morocco_legal_rag.cli import _models
    from morocco_legal_rag.index.store import IndexUnavailableError
    from morocco_legal_rag.retrieve.search import Retriever

    service = Service(settings.for_models(fake=fake), fake)
    try:
        service.embedder, service.reranker = _models(service.settings, fake)
        service.retriever = Retriever.open(service.settings, service.embedder, service.reranker)
    except (IndexUnavailableError, OSError, ImportError) as error:
        service.error = str(error)
        return service
    service.answerer = Answerer(service.settings, service.retriever, MockLLM())
    service.laws = describe_laws(service)
    return service


def close_service(service: Service) -> None:
    """Release the index and the models."""
    from morocco_legal_rag.cli import _release

    if service.retriever is not None:
        service.retriever.close()
    if service.embedder is not None and service.reranker is not None:
        _release(service.embedder, service.reranker)


def describe_laws(service: Service) -> list[dict[str, Any]]:
    """The indexed texts: id, titles, type and the version label of each language."""
    from morocco_legal_rag.manifest import load_manifest

    assert service.answerer is not None
    indexed = service.answerer.laws
    documents = load_manifest(service.settings.manifest_path).documents
    laws = []
    for law_id, titles in indexed.items():
        entries = [d for d in documents if d.law_id == law_id]
        versions = {
            d.language.value: {
                "fr": version_label(d.version_date, Language.FR),
                "ar": version_label(d.version_date, Language.AR),
            }
            for d in entries
        }
        laws.append(
            {
                "law_id": law_id,
                "title_fr": titles["fr"],
                "title_ar": titles["ar"],
                "text_type": entries[0].text_type if entries else "law",
                "languages": sorted(versions),
                "versions": versions,
            }
        )
    return laws


def create_app(
    settings: Settings | None = None,
    *,
    fake: bool = False,
    service: Service | None = None,
) -> FastAPI:
    """The application; ``service`` (already loaded) is for tests."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owned = service is None
        app.state.service = service or load_service(settings or Settings(), fake=fake)
        app.state.limiter = RateLimiter(app.state.service.settings.rate_limit_per_minute)
        try:
            yield
        finally:
            if owned:
                close_service(app.state.service)

    app = FastAPI(
        title="Moroccan law RAG",
        version=__version__,
        summary="Answers about Moroccan law with exact citations (French, Arabic, Darija).",
        lifespan=lifespan,
    )

    lock = asyncio.Semaphore(1)
    queue = {"busy": 0, "waiting": 0}

    def svc_or_503() -> Service:
        svc: Service = app.state.service
        if not svc.ready:
            raise HTTPException(status_code=503, detail=svc.error or "not ready")
        return svc

    def client_ip(request: Request, svc: Service) -> str:
        forwarded = request.headers.get("x-forwarded-for")
        if svc.settings.trust_forwarded_for and forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    @app.get("/health")
    def health() -> dict[str, str]:
        """The process is alive."""
        return {"status": "ok"}

    @app.get("/ready", response_model=None)
    def ready() -> dict[str, Any] | JSONResponse:
        """Models and index are loaded; 503 with the reason otherwise."""
        svc: Service = app.state.service
        if not svc.ready:
            return JSONResponse(
                status_code=503, content={"status": "unavailable", "detail": svc.error}
            )
        assert svc.retriever is not None
        return {
            "status": "ready",
            "laws": [law["law_id"] for law in svc.laws],
            "chunks": len(svc.retriever.chunks),
            "fake_models": svc.fake,
        }

    @app.get("/laws", response_model=None)
    def laws() -> list[dict[str, Any]] | JSONResponse:
        """The indexed texts with their titles and version labels."""
        svc: Service = app.state.service
        if not svc.ready:
            return JSONResponse(
                status_code=503, content={"status": "unavailable", "detail": svc.error}
            )
        return svc.laws

    @app.get("/queue")
    def queue_state() -> QueueOut:
        """Whether a question is being answered, and how many are waiting."""
        return QueueOut(busy=queue["busy"] > 0, waiting=queue["waiting"])

    @app.post("/ask")
    async def ask(body: AskRequest, request: Request) -> AskResponse:
        """Answer a question with exact citations, or refuse with the reason."""
        svc = svc_or_503()
        question = body.question.strip()
        if len(question) > svc.settings.max_question_chars:
            raise HTTPException(
                status_code=422,
                detail=f"question longer than {svc.settings.max_question_chars} characters",
            )
        retry = app.state.limiter.check(client_ip(request, svc))
        if retry is not None:
            raise HTTPException(
                status_code=429,
                detail="too many questions: try again in a minute",
                headers={"Retry-After": str(int(retry) + 1)},
            )
        assert svc.answerer is not None and svc.retriever is not None
        queue["waiting"] += 1
        started = False
        try:
            async with lock:
                started = True
                queue["waiting"] -= 1
                queue["busy"] += 1
                try:
                    answer = await run_in_threadpool(svc.answerer.ask, question)
                finally:
                    queue["busy"] -= 1
        finally:
            if not started:  # cancelled while waiting
                queue["waiting"] -= 1
        out = answer_out(answer, svc.retriever, svc.answerer.laws)
        log.info(
            "ask: language=%s refused=%s kind=%s laws=%s ms=%.0f",
            out.answer_language.value,
            out.refused,
            out.refusal_kind,
            sorted({s.law_id for s in out.sources if s.quote}),
            sum(out.timings_ms.values()),
        )
        return out

    @app.get("/articles/{law_id}/{number}")
    def article(law_id: str, number: str) -> ArticleOut:
        """An article in every indexed language (its parts joined), for "open the article"."""
        svc = svc_or_503()
        assert svc.retriever is not None and svc.answerer is not None
        try:
            canonical = canonical_article_number(number)
        except ValueError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        parts = [
            c
            for c in svc.retriever.chunks.values()
            if c.metadata.law_id == law_id and c.metadata.article_number == canonical
        ]
        if not parts:
            raise HTTPException(status_code=404, detail=f"no article {canonical} in {law_id}")
        versions = []
        for language in (Language.AR, Language.FR):
            own = sorted(
                (c for c in parts if c.metadata.language is language), key=lambda c: c.part
            )
            if not own:
                continue
            meta = own[0].metadata
            hierarchy = (
                meta.hierarchy_path_ar if language is Language.AR else meta.hierarchy_path_fr
            )
            versions.append(
                ArticleText(
                    language=language,
                    direction=direction(language),
                    text="\n".join(c.text for c in own),
                    hierarchy=list(hierarchy),
                    version_label_fr=version_label(meta.version_date, Language.FR),
                    version_label_ar=version_label(meta.version_date, Language.AR),
                )
            )
        titles = svc.answerer.laws.get(law_id, {"fr": law_id, "ar": law_id})
        related = list(dict.fromkeys(r for c in parts for r in c.metadata.related_ids))
        return ArticleOut(
            law_id=law_id,
            article_number=canonical,
            title_fr=titles["fr"],
            title_ar=titles["ar"],
            versions=versions,
            related_ids=related,
        )

    @app.post("/search")
    async def search(body: SearchRequest) -> list[SearchHit]:
        """Retrieval only, for debugging; 404 unless DEBUG_SEARCH is true."""
        svc = svc_or_503()
        # Never on a Hugging Face Space (SPACE_ID is set there), whatever DEBUG_SEARCH says.
        if not svc.settings.debug_search or os.environ.get("SPACE_ID"):
            raise HTTPException(status_code=404, detail="Not Found")
        assert svc.retriever is not None
        retriever = svc.retriever
        async with lock:
            result = await run_in_threadpool(retriever.search, body.query, top_k=body.top_k)
        return [
            SearchHit(
                chunk_id=h.chunk.chunk_id,
                law_id=h.chunk.metadata.law_id,
                article_number=h.chunk.metadata.article_number,
                language=h.chunk.metadata.language,
                score=h.score,
                lookup=h.lookup,
                snippet=" ".join(h.chunk.text.split())[:200],
            )
            for h in result.hits
        ]

    return app
