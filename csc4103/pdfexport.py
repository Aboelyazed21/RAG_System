"""An answer as a PDF, written on the server: no browser print dialog, no extra dependency.

The page carries what the answer card carries - the question, the verdict, the analysis block, the
sources with their pages, and the WHY trace summary - on A4, in the student's language, right to
left when the answer is Arabic. The card edges are the same thin gold hairline the interface uses.

PyMuPDF's HTML box does the typesetting, so the Arabic is shaped and ordered properly and the
bundled Noto Sans Arabic covers the letters; the layout is a flow of blocks, and a block that does
not fit on the page it is on moves to the next one instead of being cut.
"""
from __future__ import annotations

import html
import os
from typing import Optional

import pymupdf

A4 = (595.0, 842.0)          # points: 210 x 297 mm
MARGIN = 42.0
PAD = 10.0                   # inside a card
GAP = 9.0                    # between cards
GOLD = (0.72, 0.58, 0.20)    # the hairline, on a light page
INK = "#1f2328"
MUTED = "#5b6470"

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "assets", "fonts")

CSS = """
@font-face {font-family: ar; src: url(NotoSansArabic-Regular.ttf);}
@font-face {font-family: ar; src: url(NotoSansArabic-Bold.ttf); font-weight: bold;}
* {font-family: ar; color: %(ink)s; line-height: 1.45;}
h1 {font-size: 14pt; margin: 0 0 4px 0;}
h2 {font-size: 10.5pt; margin: 0 0 3px 0; color: %(muted)s;}
p {font-size: 10pt; margin: 0 0 5px 0;}
.small {font-size: 8.5pt; color: %(muted)s;}
.gold {color: %(gold)s;}
pre {font-size: 9.5pt; margin: 0; white-space: pre-wrap;}
li {font-size: 9.5pt; margin: 0 0 3px 0;}
""" % {"ink": INK, "muted": MUTED, "gold": "#8a6d1f"}

_VERDICT_WORDS = {
    "answer": {"ar": "إجابة", "en": "Answer"},
    "blocked": {"ar": "ممنوع", "en": "Blocked"},
    "clarify": {"ar": "السؤال ناقص", "en": "Needs one value"},
    "invalid": {"ar": "قيمة غير ممكنة", "en": "Value the rules cannot hold"},
    "unknown": {"ar": "اللائحة مش بتجاوب", "en": "Not answered by the regulation"},
}


def _e(text) -> str:
    return html.escape(str(text or ""))


def _card(inner: str) -> str:
    return inner


def _blocks(payload: dict, lang: str) -> list:
    """The page as a list of cards, in the order the answer reads."""
    ar = lang == "ar"
    verdict = str(payload.get("verdict") or "").lower()
    words = _VERDICT_WORDS.get(verdict, {})
    verdict_word = words.get(lang) or words.get("en") or verdict
    out = []

    head = [f'<h1>{_e("سؤال" if ar else "Question")}: {_e(payload.get("question"))}</h1>',
            f'<p class="small gold">{_e(verdict_word)} / {_e(payload.get("intent"))}</p>']
    out.append("".join(head))

    answer = (payload.get("answer") or "").strip()
    if answer:
        paras = [p.strip() for p in answer.split("\n\n") if p.strip()]
        for para in paras:
            if para.startswith(("-", "•", "1.", "2.", "3.", "4.", "5.", "6.")) or "\n-" in para:
                items = [ln.strip().lstrip("-•").strip() for ln in para.split("\n") if ln.strip()]
                out.append("<ul>" + "".join(f"<li>{_e(i)}</li>" for i in items) + "</ul>")
            else:
                out.append(f"<p>{_e(para)}</p>")

    analysis = (payload.get("analysis_text") or "").strip()
    if analysis:
        title = "التحليل" if ar else "The analysis"
        out.append(f'<h2>{_e(title)}</h2>')
        chunk = []
        for line in analysis.split("\n"):
            chunk.append(line)
            if len(chunk) >= 9:
                out.append("<pre>" + _e("\n".join(chunk)) + "</pre>")
                chunk = []
        if chunk:
            out.append("<pre>" + _e("\n".join(chunk)) + "</pre>")

    sources = payload.get("sources") or []
    if sources:
        title = "المراجع" if ar else "Sources"
        out.append(f'<h2>{_e(title)}</h2><ul>' + "".join(
            f"<li>{_e(s)}</li>" for s in sources) + "</ul>")

    rules = payload.get("rules") or []
    if rules:
        title = "ليه (أثر القواعد)" if ar else "Why (rule trace)"
        rows = []
        for rule in rules:
            bit = f"{rule.get('id', '')} {rule.get('title', '')}".strip()
            verdict_bit = rule.get("verdict") or ""
            cite = rule.get("citation") or rule.get("source") or ""
            rows.append(f"<li>{_e(bit)} — {_e(verdict_bit)} {('· ' + _e(cite)) if cite else ''}</li>")
        out.append(f'<h2>{_e(title)}</h2><ul>' + "".join(rows) + "</ul>")

    footer = " · ".join(x for x in (payload.get("generated_by"), payload.get("generated_note")) if x)
    if footer:
        out.append(f'<p class="small">{_e(footer)}</p>')
    return [_card(b) for b in out]


def render(payload: dict, lang: Optional[str] = None, path: Optional[str] = None) -> bytes:
    """The answer as A4 pages. Returns the PDF bytes, and writes `path` when one is given."""
    lang = lang or ("ar" if (payload.get("question") or "").strip() and _is_arabic(
        payload.get("answer") or "") else "en")
    rtl = lang == "ar"
    css = CSS + ("\n* {direction: rtl; text-align: right;}\n" if rtl else "")
    archive = pymupdf.Archive(FONT_DIR) if os.path.isdir(FONT_DIR) else None
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    y = MARGIN
    top, bottom = MARGIN, A4[1] - MARGIN
    width = A4[0] - 2 * MARGIN

    for block in _blocks(payload, lang):
        room = bottom - y
        if room < 60:                                    # no room for even a small card
            page = doc.new_page(width=A4[0], height=A4[1])
            y = top
            room = bottom - y
        rect = pymupdf.Rect(MARGIN, y, MARGIN + width, bottom)
        spare, _scale = page.insert_htmlbox(rect, block, css=css, archive=archive,
                                            scale_low=0)
        if spare < 0:                                    # did not fit: start a fresh page
            page = doc.new_page(width=A4[0], height=A4[1])
            y = top
            rect = pymupdf.Rect(MARGIN, y, MARGIN + width, bottom)
            spare, _scale = page.insert_htmlbox(rect, block, css=css, archive=archive,
                                                scale_low=0)
        # the card hugs the text: measure what was actually set on the page
        boxes = [pymupdf.Rect(b[:4]) for b in page.get_text("blocks") if b[1] >= y - 1]
        if boxes:
            edge = max(b.y1 for b in boxes) + PAD
        else:
            edge = y + max(rect.height - max(spare, 0), 20) + PAD
        card = pymupdf.Rect(MARGIN, y, MARGIN + width, min(edge, bottom))
        page.draw_rect(card, color=GOLD, width=0.7, radius=0.02)
        y = card.y1 + GAP

    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    if path:
        with open(path, "wb") as fh:
            fh.write(data)
    return data


def _is_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06FF" for ch in str(text or ""))


def filename(payload: dict) -> str:
    ident = str(payload.get("id") or "answer")
    return f"csc4103-{ident}.pdf"
