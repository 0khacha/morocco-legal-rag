"""HTML pieces of the UI: right-to-left Arabic with an Arabic font, escaped API text.

Every string that comes from the API (answers, quotes, titles) is HTML-escaped before it is
put in markup, so a text can never inject HTML into the page.
"""

from __future__ import annotations

import html
import re
from typing import Any, Literal

from morocco_legal_rag.ui.texts import LABELS, UiLanguage

# Noto Naskh Arabic from Google Fonts, with system Arabic fonts as fallbacks (the page still
# reads well offline).
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Naskh+Arabic:wght@400;600&display=swap');
.mlr-rtl { direction: rtl; text-align: right; unicode-bidi: plaintext;
  font-family: 'Noto Naskh Arabic', 'Amiri', 'Traditional Arabic', 'Segoe UI', serif;
  font-size: 1.15rem; line-height: 1.9; }
.mlr-ltr { direction: ltr; text-align: left; line-height: 1.6; }
.mlr-quote { border-inline-start: 3px solid #b0b7c3; padding-inline-start: 0.75rem;
  margin: 0.25rem 0 0.75rem 0; }
.mlr-banner { padding: 0.6rem 0.9rem; border-radius: 0.4rem; background: #eef3f8;
  color: #1d3557; margin-bottom: 0.8rem; }
.mlr-cite { color: #5a6b7d; font-size: 0.9em; }
.mlr-note { padding: 0.6rem 0.9rem; border-radius: 0.4rem; background: #e8f1fb;
  color: #12406b; margin: 0.5rem 0; }
.mlr-small { color: #6b7785; font-size: 0.85rem; }
/* Typed questions and example buttons take the direction of their own text. */
textarea, .stButton button p { unicode-bidi: plaintext; text-align: start; }
</style>
"""


# With Arabic labels the whole page reads right to left; French blocks keep their own dir.
RTL_PAGE_CSS = """
<style>
.stApp, [data-testid="stSidebar"] { direction: rtl; }
.stApp .mlr-ltr { direction: ltr; }
</style>
"""

ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _ltr_dates(escaped: str) -> str:
    """Keep ISO dates left to right inside Arabic text (else 2021-07-29 shows as 29-07-2021)."""
    return ISO_DATE.sub(lambda m: f'<bdi dir="ltr">{m.group(0)}</bdi>', escaped)


def _ltr_dates_plain(text: str) -> str:
    """The same for plain-text labels, with Unicode isolates (LRI ... PDI)."""
    return ISO_DATE.sub(lambda m: f"⁦{m.group(0)}⁩", text)


def block(text: str, direction: str, *, quote: bool = False, style: str = "") -> str:
    """A paragraph in its own direction; line breaks kept. ``style``: note or small."""
    css = "mlr-rtl" if direction == "rtl" else "mlr-ltr"
    if quote:
        css += " mlr-quote"
    if style:
        css += f" mlr-{style}"
    body = _ltr_dates(html.escape(text)).replace("\n", "<br>")
    return f'<div class="{css}" dir="{direction}">{body}</div>'


def paragraph(text: str, sources: list[int], direction: str) -> str:
    """An answer paragraph followed by its source numbers, [1][2]."""
    refs = "".join(f"[{n}]" for n in sources)
    css = "mlr-rtl" if direction == "rtl" else "mlr-ltr"
    body = _ltr_dates(html.escape(text)).replace(chr(10), "<br>")  # a quoted list spans lines
    return f'<div class="{css}" dir="{direction}">{body} <span class="mlr-cite">{refs}</span></div>'


def banner(ui: UiLanguage, *, privacy: Literal["answers", "rewriting"] | None = None) -> str:
    """The banner under the title, in the UI language.

    ``privacy``: what goes to the configured LLM provider (every question with its articles
    when it writes the answers; Darija and Arabizi questions when it only rewrites them), so
    the banner says that the provider receives it.
    """
    direction = "rtl" if ui == "ar" else "ltr"
    css = "mlr-banner " + ("mlr-rtl" if ui == "ar" else "mlr-ltr")
    text = html.escape(LABELS[ui]["banner"])
    if privacy is not None:
        key = "privacy_llm_answers" if privacy == "answers" else "privacy_llm"
        text += "<br>" + html.escape(LABELS[ui][key])
    return f'<div class="{css}" dir="{direction}">{text}</div>'


def found_list(
    found: list[dict[str, Any]], ui: UiLanguage, laws: dict[str, dict[str, Any]] | None = None
) -> str:
    """The articles found before the answer is ready: a heading, then one title each."""
    direction = "rtl" if ui == "ar" else "ltr"
    lines = [block(LABELS[ui]["found"], direction, style="small")]
    lines += [block(source_title(s, ui, laws), direction, style="small") for s in found]
    return "".join(lines)


def source_title(
    source: dict[str, Any], ui: UiLanguage, laws: dict[str, dict[str, Any]] | None = None
) -> str:
    """A source's one-line title: number, law, article, language, version label.

    With ``laws`` (from /laws, by law_id) the law title and the version label are in the UI
    language; without, they are the answer's.
    """
    labels = LABELS[ui]
    law = (laws or {}).get(source["law_id"])
    title, version = source["law_title"], source["version_label"]
    if law is not None:
        title = law[f"title_{ui}"]
        version = law["versions"].get(source["language"], {}).get(ui, version)
    language = labels["arabic_text"] if source["language"] == "ar" else labels["french_text"]
    if source.get("authoritative_for"):
        language = labels["authoritative"]
    comma = "، " if ui == "ar" else ", "
    if source.get("see_also_for"):
        language = f"{labels['see_also']}{comma}{language}"
    return (
        f"{source['number']}. {title}{comma}{labels['article']} "
        f"{source['article_number']} ({language}{comma}{_ltr_dates_plain(version)})"
    )


def with_law(question: str, law_title: str) -> str:
    """The question again, naming the law the user chose after a "which law?" answer."""
    return f"{question} ({law_title})"
