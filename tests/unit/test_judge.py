from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

from morocco_legal_rag.evaluation.judge import (
    NOT_JUDGED_YET,
    PROVIDERS,
    ChatJudge,
    JudgeCache,
    JudgeItem,
    JudgeStopError,
    JudgeUnavailableError,
    items_from_report,
    parse_verdict,
    render_item,
)
from morocco_legal_rag.evaluation.judge_report import (
    calibration_agreement,
    cohen_kappa,
    export_calibration,
    judge_items,
    summary,
    write_calibration_report,
    write_judge_report,
)
from morocco_legal_rag.gemini_http import GeminiUnavailableError, http_error

pytestmark = pytest.mark.unit

KEY = "mistral-test-key"  # pragma: allowlist secret
ANSWER = {
    "language": "fr",
    "paragraphs": [
        {
            "text": "La durée normale est de 44 heures par semaine.",
            "citations": [{"chunk_id": "code-du-travail:fr:art-184:p01", "quote": "44 heures"}],
        },
        {
            "text": "Elle peut être répartie sur la semaine.",
            "citations": [{"chunk_id": "code-du-travail:fr:art-185:p01", "quote": "répartie"}],
        },
    ],
}


def item(**overrides: Any) -> JudgeItem:
    data: dict[str, Any] = {
        "id": "gemini-x:g001",
        "system": "gemini-x",
        "question": "Quelle est la durée du travail ?",
        "language": "fr",
        "key_facts": ["44 heures par semaine", "2288 heures par an"],
        "answer": ANSWER,
    }
    return JudgeItem(**{**data, **overrides})


def verdict_json(*, second_supported: bool = True, facts: tuple[bool, ...] = (True, False)) -> str:
    return json.dumps(
        {
            "paragraphs": [
                {"index": 1, "supported": True, "unsupported": []},
                {
                    "index": 2,
                    "supported": second_supported,
                    "unsupported": [] if second_supported else ["répartition non citée"],
                },
            ],
            "key_facts": [{"index": n, "covered": c} for n, c in enumerate(facts, start=1)],
            "language_ok": True,
            "computed_amount": False,
            "reasons": "ok",
        }
    )


def mistral(text: str) -> dict[str, Any]:
    return {
        "choices": [{"message": {"content": text}}],
        "usage": {"prompt_tokens": 500, "completion_tokens": 80},
    }


class FakePost:
    def __init__(self, *results: dict[str, Any] | Exception) -> None:
        self.results = list(results)
        self.calls: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def __call__(
        self, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
    ) -> dict[str, Any]:
        self.calls.append((url, headers, body))
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(round(seconds, 3))
        self.now += seconds


def judge(
    post: FakePost, tmp_path: Path, clock: Clock | None = None, tpm: float | None = None
) -> ChatJudge:
    clock = clock or Clock()
    return ChatJudge(
        KEY,
        provider="groq",
        model="openai/gpt-oss-120b",
        cache=JudgeCache(tmp_path / "judgements.jsonl"),
        rpm=50,
        tpm=tpm,
        post=post,
        sleep=clock.sleep,
        clock=clock.time,
    )


def test_the_judged_text_shows_each_paragraph_with_its_own_quotes() -> None:
    text = render_item(item())
    assert "1. 44 heures par semaine" in text and "2. 2288 heures par an" in text
    assert text.index("Paragraph 2:") > text.index('"44 heures"')  # quotes follow their paragraph
    assert text.index("Expected key facts:") > text.index("Paragraph 2:")  # facts after the answer
    assert render_item(item(key_facts=[])).count("(none)") == 1


def test_faithful_and_complete_are_derived_from_the_details() -> None:
    v = parse_verdict(verdict_json(second_supported=False), paragraphs=2, facts=2)
    assert v["faithful"] is False and v["complete"] is False
    assert v["paragraphs"][1]["unsupported"] == ["répartition non citée"]
    ok = parse_verdict(verdict_json(facts=(True, True)), paragraphs=2, facts=2)
    assert ok["faithful"] and ok["complete"]
    assert parse_verdict(verdict_json(facts=()), paragraphs=2, facts=0)["complete"]


@pytest.mark.parametrize(
    ("text", "paragraphs", "facts", "message"),
    [
        ("not json", 2, 2, "not JSON"),
        (verdict_json(), 3, 2, "paragraphs"),
        (verdict_json(), 2, 3, "key facts"),
    ],
)
def test_a_verdict_for_another_answer_is_rejected(
    text: str, paragraphs: int, facts: int, message: str
) -> None:
    with pytest.raises(JudgeUnavailableError, match=message):
        parse_verdict(text, paragraphs, facts)


def test_the_request_is_paced_cached_and_carries_the_key_in_a_header(tmp_path: Path) -> None:
    clock = Clock()
    post = FakePost(mistral(verdict_json()), mistral(verdict_json(facts=(True, True))))
    j = judge(post, tmp_path, clock)

    first = j.judge(item())
    second = j.judge(item(id="gemini-x:g002", question="Autre question ?"))

    url, headers, body = post.calls[0]
    assert url == PROVIDERS["groq"].endpoint and headers["Authorization"] == f"Bearer {KEY}"
    assert body["model"] == "openai/gpt-oss-120b" and body["temperature"] == 0
    assert body["response_format"] == {"type": "json_object"}
    assert body["reasoning_effort"] == "medium" and body["include_reasoning"] is False
    assert "French" in body["messages"][0]["content"]
    assert clock.sleeps == [1.2]  # 50 requests per minute: 1.2 s apart
    assert first["complete"] is False and second["complete"] is True
    assert first["model"] == "groq:openai/gpt-oss-120b:v3"
    again = judge(FakePost(), tmp_path)  # reloads the cache: no call
    assert again.judge(item()) == first and again.cache_hits == 1


def test_cache_only_reports_the_cached_verdicts_and_calls_nothing(tmp_path: Path) -> None:
    judge(FakePost(mistral(verdict_json())), tmp_path).judge(item())  # one verdict cached
    offline = ChatJudge(
        KEY,
        provider="groq",
        model="openai/gpt-oss-120b",
        cache=JudgeCache(tmp_path / "judgements.jsonl"),
        post=FakePost(),  # any call would fail
        cache_only=True,
    )
    results = judge_items([item(), item(id="gemini-x:g002", question="Autre ?")], offline)
    assert "verdict" in results[0] and results[1]["error"] == NOT_JUDGED_YET
    md, js = write_judge_report(results, tmp_path / "judge", judge_name="j", usage="u", note="P")
    assert "**P**" in md.read_text(encoding="utf-8")
    assert json.loads(js.read_text(encoding="utf-8"))["note"] == "P"


def test_the_tokens_of_each_call_fit_the_per_minute_budget(tmp_path: Path) -> None:
    clock = Clock()
    post = FakePost(mistral(verdict_json()), mistral(verdict_json(facts=(True, True))))
    j = judge(post, tmp_path, clock, tpm=8000)
    j.judge(item())
    j.judge(item(id="gemini-x:g002", question="Autre question ?"))
    # 580 tokens at 85% of 8000 per minute: 5.1 s before the next call
    assert clock.sleeps == [pytest.approx(60 * 580 / 6800, abs=0.01)]
    assert j.tokens == {"prompt": 1000, "completion": 160, "reasoning": 0}


def test_a_groq_daily_limit_stops_the_run(tmp_path: Path) -> None:
    body = json.dumps(
        {
            "error": {
                "message": "Rate limit reached for model `openai/gpt-oss-120b` on tokens per "
                "day (TPD): Limit 200000, Used 199000, Requested 2100.",
                "code": "rate_limit_exceeded",
            }
        }
    )
    assert http_error(429, body).daily_limit
    per_minute = body.replace("per day (TPD)", "per minute (TPM)")
    assert http_error(429, per_minute).rate_limited
    j = judge(FakePost(http_error(429, body)), tmp_path)
    with pytest.raises(JudgeStopError, match="daily"):
        j.judge(item())
    with pytest.raises(ValueError, match="unknown judge provider"):
        ChatJudge(KEY, provider="x", model="m", cache=JudgeCache(None))


def test_a_rate_limit_is_retried_and_a_failure_is_reported(tmp_path: Path) -> None:
    limit = GeminiUnavailableError("rate limit (HTTP 429)", rate_limited=True)
    post = FakePost(limit, mistral(verdict_json()))
    j = judge(post, tmp_path)
    assert j.judge(item())["faithful"]
    assert j.stats.calls == 2 and j.stats.retries == 1
    flaky = judge(FakePost(GeminiUnavailableError("HTTP 500")), tmp_path)
    results = judge_items([item(id="gemini-x:g009", question="Q9 ?")], flaky)
    assert results[0]["error"] == "HTTP 500" and "verdict" not in results[0]
    unpaid = GeminiUnavailableError("HTTP 402: You need a subscription", permanent=True)
    with pytest.raises(JudgeStopError, match="subscription"):
        judge_items([item(id="gemini-x:g010", question="Q10 ?")], judge(FakePost(unpaid), tmp_path))


def _report() -> dict[str, Any]:
    def row(rid: str, cited: list[str], answer: dict[str, Any] | None) -> dict[str, Any]:
        return {
            "id": rid,
            "question": f"question {rid}",
            "language": "fr",
            "type": "single",
            "expected": ["code-du-travail:184"],
            "cited": cited,
            "answer": answer,
        }

    return {
        "settings": {"llm": "gemini:gemini-3.5-flash-lite:v2"},
        "rows": [
            row("g001", ["code-du-travail:184"], ANSWER),
            row("g002", ["code-du-travail:185"], ANSWER),
            row("g003", [], None),  # refused: nothing to judge
        ],
    }


def test_items_come_from_the_rows_that_kept_their_answer() -> None:
    items = items_from_report(_report(), {"g001": ["44 heures"]})
    assert [i.id for i in items] == ["gemini-3.5-flash-lite:g001", "gemini-3.5-flash-lite:g002"]
    assert items[0].key_facts == ["44 heures"] and items[1].key_facts == []
    assert [i.meta["outcome"] for i in items] == ["correct", "wrong"]
    mock = items_from_report({**_report(), "settings": {"llm": "mock-quotes-list-v1"}}, {})
    assert mock[0].system == "mock"


def _results(n: int, unfaithful: set[int]) -> list[dict[str, Any]]:
    out = []
    for i in range(n):
        system = "mock" if i % 2 else "lite"
        faithful = i not in unfaithful
        out.append(
            {
                "id": f"{system}:g{i:03d}",
                "system": system,
                "question": f"question {i}",
                "language": "fr",
                "key_facts": ["fait"],
                "answer": ANSWER,
                "outcome": "correct",
                "verdict": {
                    "faithful": faithful,
                    "complete": True,
                    "language_ok": True,
                    "computed_amount": False,
                    "paragraphs": [
                        {
                            "index": 1,
                            "supported": faithful,
                            "unsupported": [] if faithful else ["x"],
                        }
                    ],
                    "key_facts": [],
                    "reasons": "",
                },
            }
        )
    return out


def test_the_calibration_sheet_is_blind_and_keeps_the_required_answers(tmp_path: Path) -> None:
    results = _results(60, unfaithful={4, 10, 20, 31})
    out = tmp_path / "judge_calibration.csv"

    key_path, chosen = export_calibration(results, out, size=30, must=["mock:g001"])

    assert len(chosen) == 30 and "mock:g001" in {r["id"] for r in chosen}
    assert sum(not r["verdict"]["faithful"] for r in chosen) >= 3
    assert {r["system"] for r in chosen} == {"mock", "lite"}
    text = out.read_text(encoding="utf-8-sig")
    assert "mock" not in text and "lite" not in text and 'faithful": ' not in text
    rows = list(csv.DictReader(out.open(encoding="utf-8-sig")))
    assert rows[0]["faithful (yes/no)"] == "" and "Quote (code-du-travail" in rows[0]["answer"]
    key = json.loads(key_path.read_text(encoding="utf-8"))
    assert [k["row"] for k in key] == list(range(1, 31))
    assert {k["id"] for k in key} == {r["id"] for r in chosen}
    with pytest.raises(ValueError, match="not judged"):
        export_calibration(results, out, must=["mock:g999"])


def test_the_calibration_draw_skips_the_trial_set_and_flags_known_cases(tmp_path: Path) -> None:
    results = _results(60, unfaithful={4, 10, 20, 31, 40, 50})
    unfaithful = [r["id"] for r in results if not r["verdict"]["faithful"]]
    trial = unfaithful[:3]  # the prompt was tuned on these
    known = unfaithful[0]  # ...but this design example is kept, scored apart
    out = tmp_path / "judge_calibration.csv"

    key_path, chosen = export_calibration(
        results, out, size=30, known=[known], exclude=trial, min_unfaithful=3
    )

    ids = {r["id"] for r in chosen}
    assert len(chosen) == 30 and known in ids and not ids & set(trial[1:])
    counted = [r for r in chosen if r["id"] != known]
    assert sum(not r["verdict"]["faithful"] for r in counted) >= 3  # the known case not counted
    key = json.loads(key_path.read_text(encoding="utf-8"))
    assert [k["id"] for k in key if k["known_case"]] == [known]
    with pytest.raises(ValueError, match="required and excluded"):
        export_calibration(results, out, must=[trial[1]], exclude=trial)


def test_the_report_counts_verdicts_per_system(tmp_path: Path) -> None:
    results = _results(4, unfaithful={1})
    results.append({**results[0], "id": "lite:g100", "error": "HTTP 500"})
    del results[-1]["verdict"]
    s = summary(results)
    assert s["mock"]["faithful"] == [False, True] and s["lite"]["failed"] == 1
    md, js = write_judge_report(results, tmp_path / "judge", judge_name="j", usage="u")
    text = md.read_text(encoding="utf-8")
    assert "Not calibrated yet" in text and "`mock:g001`: x" in text and "lite:g100" in text
    assert len(json.loads(js.read_text(encoding="utf-8"))["items"]) == 5


def test_kappa_matches_a_worked_example() -> None:
    # 10 pairs: 4 yes/yes, 1 yes/no, 2 no/yes, 3 no/no -> po 0.7, pe 0.5, kappa 0.4
    pairs = [(True, True)] * 4 + [(True, False)] + [(False, True)] * 2 + [(False, False)] * 3
    assert cohen_kappa(pairs) == pytest.approx(0.4)
    assert cohen_kappa([(True, True)] * 3) is None  # chance agreement 1: undefined


def test_the_agreement_report_keeps_the_known_case_apart(tmp_path: Path) -> None:
    results = _results(12, unfaithful={2, 5})
    out = tmp_path / "cal.csv"
    known = results[2]["id"]
    key_path, _ = export_calibration(results, out, size=6, known=[known], min_unfaithful=1)
    rows = list(csv.DictReader(out.open(encoding="utf-8-sig")))
    key = {str(k["row"]): k for k in json.loads(key_path.read_text(encoding="utf-8"))}
    for r in rows:  # the annotator agrees on faithful except on one counted row, says complete=no
        judge_says = key[r["row"]]["verdict"]["faithful"]
        flip = r["row"] == next(n for n, k in key.items() if not k["known_case"])
        r["faithful (yes/no)"] = "yes" if judge_says != flip else "no"
        r["complete (yes/no)"] = "no"
        r["notes"] = "why"
    with out.open("w", encoding="utf-8-sig", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    result = calibration_agreement(out, key_path)

    assert [e["id"] for e in result["known"]] == [known] and len(result["counted"]) == 5
    assert result["labels"]["faithful"]["agreement"] == pytest.approx(4 / 5)
    assert len(result["labels"]["faithful"]["disagreements"]) == 1
    assert result["labels"]["complete"]["agreement"] == 0  # the fixture's judge says complete
    md = write_calibration_report(result, tmp_path / "cal.md", title="T", annotator="A", judge="J")
    text = md.read_text(encoding="utf-8")
    assert "Known case (not counted)" in text and "| why |" in text
    rows[0]["faithful (yes/no)"] = ""
    with out.open("w", encoding="utf-8-sig", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with pytest.raises(ValueError, match="not yes or no"):
        calibration_agreement(out, key_path)


def test_the_agreement_can_score_later_verdicts(tmp_path: Path) -> None:
    results = _results(8, unfaithful={1})
    out = tmp_path / "cal.csv"
    key_path, chosen = export_calibration(results, out, size=4, min_unfaithful=1)
    rows = list(csv.DictReader(out.open(encoding="utf-8-sig")))
    for r in rows:
        r["faithful (yes/no)"], r["complete (yes/no)"] = "yes", "yes"
    with out.open("w", encoding="utf-8-sig", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    later = {r["id"]: {**r["verdict"], "faithful": True} for r in chosen}

    assert calibration_agreement(out, key_path)["labels"]["faithful"]["agreement"] < 1
    assert calibration_agreement(out, key_path, verdicts=later)["labels"]["faithful"][
        "agreement"
    ] == pytest.approx(1)
    with pytest.raises(ValueError, match="no verdict"):
        calibration_agreement(out, key_path, verdicts={})
