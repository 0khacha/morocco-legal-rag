"""Pair the Arabic and French versions of each article and flag stale French text.

The Arabic version is authoritative. The two PDFs need not be consolidated to the same date
(for the Code du travail: Arabic to 2026, French to 2011), so each article gets
``fr_version_mismatch`` with the reasons behind it:

* the article exists in only one version;
* the two versions differ in status: one has text and the other is empty or noted as
  repealed (article 256 of the Code du travail);
* an Arabic amendment footnote reports a change made after the French version's date. A
  footnote applies to an article when its marker is in the article, or when it names the
  article ("تم تغيير وتتميم المادة 32"). The date comes from the footnote itself or from
  the amending law's entry in the manifest;
* the article uses a multi-word term that an amendment after the French version's date
  substituted throughout the law ("تم إحلال تسمية "X" محل تسمية "Y"").

A single-word substitution (e.g. "المشغل") is not applied law-wide: it is too common to
locate, and only the article carrying the footnote is flagged.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import date

from morocco_legal_rag.ingest.normalize import search_text
from morocco_legal_rag.schemas import AmendingText, Article, Language, ParsedArticle

_AMENDMENT = re.compile(r"تم\s+(?:تغيير|تتميم|إحلال|نسخ|حذف|تعديل)|حلت|نسخت|غيرت|أضيفت")
# (?!\d): without it, "المادة 11 من القانون" backtracks to "1" and names article 1.
_ARTICLE_REF = re.compile(r"(?<!بمقتضى )المادة\s+(\d+)(?!\d)(?!\s+من\s+(?:ال)?(?:قانون|ظهير))")
_LAW_REF = re.compile(r"القانون\s+(?:رقم\s+)?(\d+(?:\.\d+)+)")
_YEAR = re.compile(r"\b(19\d{2}|20\d{2})\b")
_SUBSTITUTION = re.compile(r"إحلال\s+(?:تسمية|عبارة)\s+\"([^\"]+)\"\s+محل")
# A note repeals the article itself only when it starts with the repeal ("Abrogé par ...");
# notes saying that a text the article cites was repealed do not count.
_FR_REPEALED = re.compile(r"^\s*abrog", re.IGNORECASE)
_AR_REPEALED = re.compile(r"^\s*(?:تم\s+)?(?:نسخ|إلغاء|ألغيت|ملغاة)")


def align_articles(
    ar: Iterable[ParsedArticle],
    fr: Iterable[ParsedArticle],
    *,
    ar_footnotes: Iterable[str] = (),
    fr_version_date: date | None,
    amendments: Iterable[AmendingText] = (),
    counts_as_amendment: Callable[[str], bool] | None = None,
) -> list[Article]:
    """Pair articles by number, Arabic order first.

    Args:
        ar: Arabic articles.
        fr: French articles.
        ar_footnotes: Every footnote of the Arabic document, to find amendment notes that
            name an article without carrying a marker in it.
        fr_version_date: Date the French text is consolidated to; None if unknown, in which
            case every dated amendment counts as possibly missing from the French text.
        amendments: Amending laws listed in the manifest, to date notes that only give a
            law number.
        counts_as_amendment: If given, an amendment note flags an article only when this
            returns True for it (see :func:`this_law_filter`); None keeps every note.

    Returns:
        One :class:`Article` per article number.
    """
    by_ar = {a.article_number: a for a in ar}
    by_fr = {a.article_number: a for a in fr}
    law_years = {a.law_number: a.bo_date.year for a in amendments if isinstance(a.bo_date, date)}
    keep = counts_as_amendment or (lambda _note: True)
    notes = [n for n in ar_footnotes if keep(n)]
    named = _notes_naming_articles(notes)
    substitutions = _law_wide_substitutions(notes)
    cutoff = fr_version_date.year if fr_version_date else None

    numbers = list(by_ar) + [n for n in by_fr if n not in by_ar]
    result = []
    for number in numbers:
        a, f = by_ar.get(number), by_fr.get(number)
        reasons = _mismatch_reasons(
            a, f, named.get(number, []), substitutions, law_years, cutoff, keep
        )
        law_id = (a or f).law_id  # type: ignore[union-attr]  # one of them always exists
        result.append(
            Article(
                law_id=law_id,
                article_number=number,
                text_ar=a.text if a else None,
                text_fr=f.text if f else None,
                search_text_ar=a.search_text if a else None,
                search_text_fr=f.search_text if f else None,
                hierarchy_path_ar=list(a.hierarchy_path) if a else [],
                hierarchy_path_fr=list(f.hierarchy_path) if f else [],
                pages_ar=(a.page_start, a.page_end) if a else None,
                pages_fr=(f.page_start, f.page_end) if f else None,
                paragraph_pages_ar=list(a.paragraph_pages) if a else [],
                paragraph_pages_fr=list(f.paragraph_pages) if f else [],
                notes_ar=list(a.notes) if a else [],
                notes_fr=list(f.notes) if f else [],
                related_ids=list(
                    dict.fromkeys([*(a.related_ids if a else []), *(f.related_ids if f else [])])
                ),
                ocr_ar=a.ocr if a else False,
                ocr_fr=f.ocr if f else False,
                fr_version_mismatch=bool(reasons),
                fr_mismatch_reasons=reasons,
            )
        )
    return result


def _notes_naming_articles(notes: Iterable[str]) -> dict[str, list[str]]:
    named: dict[str, list[str]] = defaultdict(list)
    for note in notes:
        if _AMENDMENT.search(note):
            for number in dict.fromkeys(_ARTICLE_REF.findall(note)):
                named[number].append(note)
    return named


def _law_wide_substitutions(notes: Iterable[str]) -> list[tuple[str, str]]:
    """(folded new term, note) for multi-word term substitutions."""
    found = []
    for note in notes:
        for term in _SUBSTITUTION.findall(note):
            if len(term.split()) > 1:
                found.append((search_text(term, Language.AR), note))
    return found


def _amendment_year(note: str, law_years: dict[str, int]) -> int | None:
    years = [int(y) for y in _YEAR.findall(note)]
    years += [law_years[n] for n in _LAW_REF.findall(note) if n in law_years]
    return max(years) if years else None


def _describe(note: str, year: int | None) -> str:
    laws = _LAW_REF.findall(note)
    law = f"law {laws[0]}" if laws else "an amendment"
    when = f" ({year})" if year else " (date unknown)"
    return f"amended by {law}{when}: {note[:120]}"


def _mismatch_reasons(
    ar: ParsedArticle | None,
    fr: ParsedArticle | None,
    named_notes: list[str],
    substitutions: list[tuple[str, str]],
    law_years: dict[str, int],
    cutoff: int | None,
    keep: Callable[[str], bool] = lambda _note: True,
) -> list[str]:
    if ar is None:
        return ["no Arabic version of this article"]
    if fr is None:
        return ["no French version of this article"]

    reasons: list[str] = []
    ar_repealed = not ar.text.strip() or any(_AR_REPEALED.search(n) for n in ar.notes)
    fr_repealed = not fr.text.strip() or any(_FR_REPEALED.search(n) for n in fr.notes)
    if ar_repealed != fr_repealed:
        which = "French" if fr_repealed else "Arabic"
        reasons.append(f"status differs: the {which} version is empty or noted as repealed")

    for note in dict.fromkeys([*ar.notes, *named_notes]):
        if not _AMENDMENT.search(note) or not keep(note):
            continue
        year = _amendment_year(note, law_years)
        if cutoff is None or year is None or year > cutoff:
            reasons.append(_describe(note, year))

    for term, note in substitutions:
        year = _amendment_year(note, law_years)
        if term in ar.search_text and (cutoff is None or year is None or year > cutoff):
            reasons.append(f"uses a term substituted law-wide ({year}): {note[:120]}")
    return list(dict.fromkeys(reasons))


# A footnote that names another text: a law, dahir, decree, code or collection.
_OTHER_TEXT = re.compile(r"(?:القانون|ظهير|مرسوم|المرسوم|مجموعة|مدونة)\s")


def this_law_filter(this_law: Iterable[str]) -> Callable[[str], bool]:
    """Count an amendment note only when it concerns this law.

    It names this law or its dahir (one of the ``this_law`` patterns), or it names no other
    text (an amendment applied to the article itself, such as a term substitution). A note
    about another law (an article of law 2-00 that this law amends, the penal code it
    refers to) does not flag the article.
    """
    patterns = [re.compile(p) for p in this_law]

    def keep(note: str) -> bool:
        return any(p.search(note) for p in patterns) or not _OTHER_TEXT.search(note)

    return keep
