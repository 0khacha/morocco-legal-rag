"""Sample answers for review: a committed list of questions answered in one run."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import cast

import yaml

from morocco_legal_rag.config import Settings
from morocco_legal_rag.generate.answer import Answer, Answerer, format_answer
from morocco_legal_rag.generate.llm import FAULTS, Fault, LLMProvider, MockLLM
from morocco_legal_rag.retrieve.search import Retriever


@dataclass(frozen=True)
class SampleQuestion:
    """One sample: a title, the question and an optional MockLLM fault."""

    title: str
    question: str
    fault: Fault | None = None


def load_samples(path: Path) -> list[SampleQuestion]:
    """Read the samples YAML.

    Raises:
        ValueError: On an unknown fault mode.
    """
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    samples = []
    for item in data["samples"]:
        fault = item.get("fault")
        if fault is not None and fault not in FAULTS:
            msg = f"unknown fault {fault!r} in {path}: use one of {', '.join(FAULTS)}"
            raise ValueError(msg)
        samples.append(SampleQuestion(item["title"], item["question"], cast("Fault | None", fault)))
    return samples


def run_samples(
    samples: list[SampleQuestion],
    settings: Settings,
    retriever: Retriever,
    llm: LLMProvider | None = None,
) -> list[tuple[SampleQuestion, Answer]]:
    """Answer every sample with the same open retriever.

    A sample with a fault mode is answered by MockLLM with that fault (it shows citation
    enforcement at work); the others by ``llm`` (default: MockLLM).
    """
    plain = llm or MockLLM()
    results = []
    for sample in samples:
        provider = MockLLM(fault=sample.fault) if sample.fault else plain
        results.append((sample, Answerer(settings, retriever, provider).ask(sample.question)))
    return results


def write_samples(
    results: list[tuple[SampleQuestion, Answer]], path: Path, *, intro: list[str]
) -> None:
    """Write the answers as one Markdown file (replacing it), verbose sections included."""
    lines = ["# Sample answers", "", *intro, ""]
    for number, (sample, answer) in enumerate(results, start=1):
        title = sample.title + (f" (`--fault {sample.fault}`)" if sample.fault else "")
        lines += ["---", "", f"## {number}. {title}", "", format_answer(answer, verbose=True)]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
