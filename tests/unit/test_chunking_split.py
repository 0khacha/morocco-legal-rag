from __future__ import annotations

import itertools

import pytest

from morocco_legal_rag.chunking.split import (
    Part,
    paragraph_spans,
    split_aligned,
    split_article,
    word_count,
)

pytestmark = pytest.mark.unit


def words(n: int, word: str = "mot") -> str:
    return " ".join([word] * n)


def texts(text: str, parts: list[Part]) -> list[str]:
    return [text[p.start : p.end] for p in parts]


def assert_covers(text: str, parts: list[Part]) -> None:
    """Parts are in order, cover all words, and only whitespace lies between them."""
    assert parts[0].start == 0
    assert parts[-1].end == len(text)
    for before, after in itertools.pairwise(parts):
        assert before.end <= after.start
        assert text[before.end : after.start].strip() == ""
    assert sum(word_count(t) for t in texts(text, parts)) == word_count(text)


def test_short_article_is_one_part() -> None:
    text = "Premier alinéa.\nDeuxième alinéa."
    assert split_article(text, budget=10) == [Part(0, len(text), 0, 2)]


def test_paragraphs_are_packed_up_to_the_budget_and_never_cut() -> None:
    text = "\n".join([words(4), words(4), words(4), words(4)])
    parts = split_article(text, budget=9)
    assert [(p.paragraph_start, p.paragraph_end) for p in parts] == [(0, 2), (2, 4)]
    assert texts(text, parts) == [f"{words(4)}\n{words(4)}"] * 2
    assert_covers(text, parts)


def test_oversized_paragraph_is_cut_at_sentence_ends() -> None:
    text = f"{words(3)}. {words(3)}; {words(3)}.\n{words(2)}"
    parts = split_article(text, budget=7)
    assert texts(text, parts) == [f"{words(3)}. {words(3)};", f"{words(3)}.\n{words(2)}"]
    assert [(p.paragraph_start, p.paragraph_end) for p in parts] == [(0, 1), (0, 2)]
    assert_covers(text, parts)


def test_arabic_semicolon_ends_a_sentence() -> None:
    text = "كلمة كلمة كلمة؛ كلمة كلمة كلمة"
    assert texts(text, split_article(text, budget=4)) == ["كلمة كلمة كلمة؛", "كلمة كلمة كلمة"]


def test_sentence_over_budget_is_cut_by_words() -> None:
    text = words(7)
    parts = split_article(text, budget=3)
    assert [word_count(t) for t in texts(text, parts)] == [3, 3, 1]
    assert_covers(text, parts)


def test_part_starting_inside_a_list_carries_the_lead_in() -> None:
    lead = "Sont considérées comme fautes graves :"
    items = [f"- {words(3)} ;" for _ in range(4)]
    text = "\n".join(["Premier alinéa.", lead, *items])
    parts = split_article(text, budget=12)
    assert len(parts) > 1
    assert parts[0].lead_in is None
    assert all(p.lead_in == lead for p in parts[1:])
    assert all(lead not in t for t in texts(text, parts[1:]))
    assert_covers(text, parts)


def test_no_lead_in_when_the_part_does_not_start_with_a_list_item() -> None:
    text = "\n".join([words(5) + ":", "- " + words(5), words(5) + "."])
    parts = split_article(text, budget=7)
    assert [p.lead_in for p in parts] == [None, words(5) + ":", None]


def test_no_lead_in_when_the_list_has_no_introduction() -> None:
    text = "\n".join(["- " + words(5)] * 3)
    assert [p.lead_in for p in split_article(text, budget=7)] == [None, None, None]


def test_aligned_split_uses_the_same_paragraph_boundaries() -> None:
    ar = "\n".join([words(2, "كلمة"), words(2, "كلمة"), words(2, "كلمة")])
    fr = "\n".join([words(5), words(5), words(1)])
    result = split_aligned(ar, fr, budget=7)
    assert result is not None
    ar_parts, fr_parts = result
    ranges = [(p.paragraph_start, p.paragraph_end) for p in fr_parts]
    assert ranges == [(0, 1), (1, 3)]  # driven by the longer French version
    assert [(p.paragraph_start, p.paragraph_end) for p in ar_parts] == ranges
    assert_covers(ar, ar_parts)
    assert_covers(fr, fr_parts)


def test_aligned_split_of_short_articles_is_one_part_each() -> None:
    result = split_aligned("أ\nب", "a\nb", budget=10)
    assert result == ([Part(0, 3, 0, 2)], [Part(0, 3, 0, 2)])


def test_aligned_split_gives_up_on_different_paragraph_counts() -> None:
    assert split_aligned("أ\nب", "a", budget=10) is None


def test_aligned_split_gives_up_when_a_paragraph_needs_a_sentence_cut() -> None:
    assert split_aligned(words(3) + "\n" + words(3), words(9) + "\n" + words(1), budget=5) is None


def test_paragraph_spans() -> None:
    assert paragraph_spans("ab\n\ncde") == [(0, 2), (3, 3), (4, 7)]
