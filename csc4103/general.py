"""General mode: an ordinary conversational answer, clearly labelled as not the regulation.

The advisor answers every question about the student's academic situation from the engine, with
citations and a WHY trace. General mode is for everything else - "what does CGPA stand for in other
universities", "how do I study better" - where the honest thing is a normal answer from the model,
with a badge that says plainly it is not from the regulation and is not authoritative.

The split is deliberately one-sided. Anything that could touch the student's academic situation
goes to the advisor, and general mode refuses and hands over when a regulation question slips
through: a wrong general answer about registration would cost the student a semester.
"""
from __future__ import annotations

import re
from typing import Optional

NOT_ADVISOR = "NOT_ADVISOR"

# a page or an article reference, or a course code: a general answer may not carry any of them
_ARTICLE = re.compile(r"\barticle\s*\d+|المادة\s*\(?\s*[0-9٠-٩]|\bp\.\s*\d+|ص\.\s*\d+", re.I)
_CODE = re.compile(r"(?<![A-Z0-9])[A-Z]{3}\d{4}(?![0-9])")
# a retrieved regulation passage this strong means the question is about the regulation
ACADEMIC_SCORE = 4.0

GENERAL_SYSTEM = (
    "You are a friendly academic advisor's assistant. Answer the student's question directly and "
    "naturally, in the language of the question, in a few short paragraphs. You have no access to "
    "the university regulation here, so never cite an article, a page, a course code, or a rule "
    "number, and never state a verdict about the student's registration, CGPA, warnings or "
    "graduation. If the question is about those, reply with exactly " + NOT_ADVISOR + " and nothing "
    "else: the advisor mode will answer it from the regulation instead."
)


def looks_academic(question: str, intent: str, stated, best_score: float = 0.0) -> bool:
    """True when the question belongs to the advisor, whatever mode was asked for."""
    if intent not in ("general", "unknown"):
        return True
    if stated is not None and (getattr(stated, "values", None) or getattr(stated, "passed", None)):
        return True
    if _ARTICLE.search(question or ""):
        return True
    return float(best_score or 0.0) >= ACADEMIC_SCORE


class Generalist:
    """The general answer, from the same registry the advisor uses."""

    def __init__(self, router=None):
        self.router = router

    @property
    def available(self) -> bool:
        return bool(self.router and self.router.available("explain"))

    def answer(self, question: str, lang: str = "ar") -> Optional[dict]:
        if not self.available:
            return None
        language = "Arabic" if lang == "ar" else "English"
        prompt = (f"STUDENT QUESTION: {question}\n\nANSWER LANGUAGE: {language}\n\n"
                  "Answer it now as a general, conversational answer.")
        result = self.router.call("explain", prompt, GENERAL_SYSTEM, json_mode=False)
        if not result.ok:
            return None
        text = (result.text or "").strip()
        if not text or text.upper().startswith(NOT_ADVISOR):
            return None                     # it decided this is a regulation question: hand over
        if _ARTICLE.search(text) or _CODE.search(text):
            return None                     # it drifted into the regulation: hand over
        return {"answer": text, "model": result.name}
