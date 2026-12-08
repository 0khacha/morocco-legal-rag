"""The OpenAI-compatible adapter against a fake ``/chat/completions`` server on localhost.

The requests go through the real HTTP call (``urllib``) to a server in this process: no
network, no provider.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from test_generate import HOURS_FR, StubRetriever, chunk, excerpts
from test_llm_rewrite import lexicon

from morocco_legal_rag.config import Settings
from morocco_legal_rag.generate.answer import Answerer
from morocco_legal_rag.generate.llm import LLMStopError, LLMUnavailableError, make_llm
from morocco_legal_rag.generate.prompt import ANSWER_PROMPT_VERSION, build_request
from morocco_legal_rag.generate.remote import ChatLLM, GenerationCache
from morocco_legal_rag.llm.chat import OpenAICompatibleChat, to_json_schema
from morocco_legal_rag.llm.http import http_post
from morocco_legal_rag.retrieve.llm_rewrite import LLMRewriter, RewriteCache
from morocco_legal_rag.retrieve.rewrite import MockRewriter, make_rewriter, rewrite_query
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.unit

KEY = "test-key-never-logged"
MODEL = "some-org/some-model"
FR_ID = "code-du-travail:fr:art-184:p01"
GOOD = {
    "refuse": False,
    "paragraphs": [
        {
            "text": "La durée normale est de 44 heures par semaine.",
            "citations": [{"chunk_id": FR_ID, "quote": "44 heures par semaine"}],
        }
    ],
}
REWRITE = {
    "language": "darija",
    "msa_query": "هل يجوز للمشغل فصل الأجير دون مبرر مقبول؟",
    "fr_query": "L'employeur peut-il licencier un salarié sans motif valable ?",
    "confidence": 0.9,
}


def completion(content: str, *, finish: str = "stop") -> dict[str, Any]:
    """A ``/chat/completions`` response."""
    return {
        "id": "chatcmpl-1",
        "model": MODEL + "-served",
        "system_fingerprint": "fp_1",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": finish,
            }
        ],
        "usage": {
            "prompt_tokens": 800,
            "completion_tokens": 50,
            "completion_tokens_details": {"reasoning_tokens": 20},
        },
    }


class Server:
    """Answers each POST with the next queued (status, body); records what it received."""

    def __init__(self) -> None:
        self.replies: list[tuple[int, dict[str, Any]]] = []
        self.requests: list[tuple[str, dict[str, str], dict[str, Any]]] = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers["Content-Length"])
                body = json.loads(self.rfile.read(length))
                server.requests.append((self.path, dict(self.headers.items()), body))
                status, reply = server.replies.pop(0)
                data = json.dumps(reply).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base_url = f"http://127.0.0.1:{self.httpd.server_address[1]}/v1"

    def queue(self, *replies: tuple[int, dict[str, Any]]) -> None:
        self.replies += replies


@pytest.fixture
def server() -> Iterator[Server]:
    fake = Server()
    thread = threading.Thread(target=fake.httpd.serve_forever, daemon=True)
    thread.start()
    yield fake
    fake.httpd.shutdown()
    fake.httpd.server_close()


def chat(server: Server, **kwargs: Any) -> OpenAICompatibleChat:
    kwargs.setdefault("api_key", KEY)
    kwargs.setdefault("sleep", lambda seconds: None)
    return OpenAICompatibleChat(
        base_url=server.base_url + "/", model=MODEL, timeout=5.0, post=http_post, **kwargs
    )


def request() -> Any:
    return build_request("Quelle est la durée du travail ?", excerpts(), Language.FR)


def test_an_answer_is_requested_as_json_with_the_key_in_a_header(
    server: Server, tmp_path: Path
) -> None:
    server.queue((200, completion(json.dumps(GOOD, ensure_ascii=False))))
    llm = ChatLLM(
        chat(server, extra_body={"reasoning_effort": "low"}),
        cache=GenerationCache(tmp_path / "generations.jsonl"),
    )
    req = request()

    assert json.loads(llm.generate(req)) == GOOD

    ((path, headers, body),) = server.requests
    assert path == "/v1/chat/completions"
    assert headers["Authorization"] == f"Bearer {KEY}"
    assert headers["User-Agent"] == "morocco-legal-rag"
    assert body["model"] == MODEL and body["temperature"] == 0
    assert body["response_format"] == {"type": "json_object"}
    assert body["reasoning_effort"] == "low"
    system, user = body["messages"]
    assert system["role"] == "system" and system["content"].startswith(req.system)
    assert '"paragraphs"' in system["content"]  # the schema, for json_object mode
    assert user == {"role": "user", "content": req.user}
    assert llm.name == f"openai_compatible:{MODEL}:{ANSWER_PROMPT_VERSION}"
    assert (llm.usage.prompt, llm.usage.output, llm.usage.thoughts) == (800, 50, 20)
    assert llm.usage_line().startswith(f"1 {MODEL} calls (0 retries")
    # Cached: a second run (even a new process) makes no call.
    again = ChatLLM(
        chat(server, extra_body={"reasoning_effort": "low"}),
        cache=GenerationCache(tmp_path / "generations.jsonl"),
    )
    assert json.loads(again.generate(req)) == GOOD and again.cache_hits == 1
    # Other extra fields are another model configuration: another cache entry.
    assert again.key(req) != ChatLLM(chat(server), cache=GenerationCache(None)).key(req)


def test_json_schema_mode_and_no_key_for_a_local_server(server: Server) -> None:
    server.queue((200, completion("```json\n" + json.dumps(GOOD) + "\n```")))
    local = ChatLLM(
        chat(server, api_key=None, json_mode="json_schema"), cache=GenerationCache(None)
    )

    assert json.loads(local.generate(request())) == GOOD  # the code fence is removed

    ((_, headers, body),) = server.requests
    assert "Authorization" not in headers
    schema = body["response_format"]["json_schema"]["schema"]
    assert schema["type"] == "object" and schema["additionalProperties"] is False
    item = schema["properties"]["paragraphs"]["items"]
    assert item["properties"]["citations"]["items"]["properties"]["quote"] == {"type": "string"}
    assert "propertyOrdering" not in json.dumps(schema)
    assert "JSON schema" not in body["messages"][0]["content"]


def test_the_gemini_style_schema_becomes_json_schema() -> None:
    schema = {"type": "OBJECT", "properties": {"a": {"type": "ARRAY", "items": {"type": "STRING"}}}}
    assert to_json_schema(schema) == {
        "type": "object",
        "properties": {"a": {"type": "array", "items": {"type": "string"}}},
        "additionalProperties": False,
    }


def test_the_whole_answer_path_cites_the_article(server: Server) -> None:
    server.queue((200, completion(json.dumps(GOOD, ensure_ascii=False))))
    llm = ChatLLM(chat(server), cache=GenerationCache(None))
    retriever = StubRetriever([chunk(Language.FR, HOURS_FR)], score=0.9)

    answer = Answerer(Settings(), retriever, llm).ask("Quelle est la durée du travail ?")  # type: ignore[arg-type]

    assert not answer.refused and answer.paragraphs[0].chunk_ids == [FR_ID]


@pytest.mark.parametrize(
    ("status", "error", "stops"),
    [
        (503, {"error": {"message": "overloaded"}}, False),
        (401, {"error": {"message": "Invalid API key"}}, True),
        (429, {"error": {"message": "Rate limit reached: tokens per day (TPD)"}}, True),
    ],
)
def test_provider_errors_become_a_fallback_or_a_stop(
    server: Server, status: int, error: dict[str, Any], stops: bool
) -> None:
    server.queue((status, error))
    llm = ChatLLM(chat(server), cache=GenerationCache(None), transient_retry=False)
    expected = LLMStopError if stops else LLMUnavailableError
    with pytest.raises(expected) as raised:
        llm.generate(request())
    assert KEY not in str(raised.value) and llm.failures == 1


def test_a_rate_limit_is_retried_then_answered(server: Server) -> None:
    server.queue((429, {"error": {"message": "slow down"}}), (200, completion(json.dumps(GOOD))))
    waits: list[float] = []
    llm = ChatLLM(
        chat(server, rate_limit_wait=30.0, sleep=waits.append), cache=GenerationCache(None)
    )
    assert json.loads(llm.generate(request())) == GOOD
    assert waits == [2.0] and llm.stats.retries == 1 and len(server.requests) == 2


def test_an_empty_reply_is_unavailable(server: Server) -> None:
    server.queue((200, completion("", finish="length")))
    llm = ChatLLM(chat(server), cache=GenerationCache(None), transient_retry=False)
    with pytest.raises(LLMUnavailableError, match="empty answer"):
        llm.generate(request())


def test_the_rewriter_uses_the_same_client(server: Server, tmp_path: Path) -> None:
    server.queue((200, completion(json.dumps(REWRITE, ensure_ascii=False))))
    rewriter = LLMRewriter(
        chat(server),
        fallback=MockRewriter(),
        cache=RewriteCache(tmp_path / "rewrites.jsonl"),
    )
    _, rewrite = rewrite_query("واش يقدر الباطرون يجريني بلا سبب؟", lexicon(), rewriter)
    assert rewrite is not None and rewrite.kinds == ("llm",)
    assert REWRITE["msa_query"] in rewrite.queries
    assert rewriter.name.startswith(f"openai_compatible:{MODEL}:")
    ((_, _, body),) = server.requests
    assert body["messages"][1]["content"] == "واش يقدر الباطرون يجريني بلا سبب؟"


def test_the_factories_build_the_openai_compatible_client_from_settings(tmp_path: Path) -> None:
    settings = Settings(
        llm_provider="openai_compatible",
        llm_base_url="http://localhost:11434/v1",
        llm_model="answer-model",
        rewriter_model="rewrite-model",
        llm_extra_body={"reasoning_effort": "low"},
        openai_compatible_json_mode="json_schema",
        generation_cache=tmp_path / "g.jsonl",
    )
    llm = make_llm(settings)
    assert isinstance(llm, ChatLLM) and isinstance(llm.chat, OpenAICompatibleChat)
    assert llm.chat.url == "http://localhost:11434/v1/chat/completions"
    assert llm.model == "answer-model" and llm.chat.json_mode == "json_schema"
    assert llm.chat.extra_body == {"reasoning_effort": "low"} and llm.chat.timeout == 15.0
    rewriter = make_rewriter(settings)
    assert isinstance(rewriter, LLMRewriter) and rewriter.model == "rewrite-model"
    assert rewriter.chat.timeout == 8.0  # type: ignore[attr-defined]
