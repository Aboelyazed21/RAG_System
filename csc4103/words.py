"""Numbers the student writes in words, turned into digits - but only where the words say what
the number is.

The parsers in `stated.py` read digits. A student types "معدلي ثلاثة ونص" or "my gpa is three
point five", and the number is right there, spelled out. This module rewrites a spoken number into
digits before those parsers run, and it refuses to guess: a number is only rewritten when the words
around it name what it is - a CGPA ("معدل", "تقدير", "gpa", "average") or hours ("ساعة", "hours",
"credit") - or when it is written as a decimal, which in this regulation can only be a CGPA.

So "معدلي ثلاثة ونص" becomes "معدلي 3.5" and is read as a CGPA. A bare "تلاتة" stays a word, and
the answer keeps asking which value the student meant instead of inventing one.
"""
from __future__ import annotations

import re
from typing import Optional

# ---------------------------------------------------------------------------
# the words
# ---------------------------------------------------------------------------
# Keys are written in the normalised form `_norm` produces: alef unified to ا, ى to ي, ة to ه,
# diacritics and tatweel gone. Both spellings people actually type are listed.
_AR_ONES = {
    "واحد": 1, "واحده": 1, "اتنين": 2, "اثنين": 2, "تنين": 2,
    "تلاته": 3, "ثلاثه": 3, "تلات": 3, "ثلاث": 3,
    "اربعه": 4, "أربعه": 4, "اربع": 4, "خمسه": 5, "خمس": 5,
    "سته": 6, "ست": 6, "سبعه": 7, "سبع": 7,
    "تمانيه": 8, "تمنيه": 8, "تمان": 8, "تمن": 8, "تسعه": 9, "تسع": 9,
    "عشره": 10, "عشر": 10, "حداشر": 11, "حدعشر": 11, "اتناشر": 12, "اتنعشر": 12,
    "تلتاشر": 13, "تلاتاشر": 13, "اربعطاشر": 14, "خمستاشر": 15,
}
_AR_TENS = {
    "عشرين": 20, "تلاتين": 30, "ثلاثين": 30, "اربعين": 40, "خمسين": 50,
    "ستين": 60, "سبعين": 70, "تمانين": 80, "تسعين": 90,
}
_AR_HUNDREDS = {"ميه": 100, "مايه": 100, "مائه": 100, "ميتين": 200}
_EN_ONES = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19,
}
_EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
            "seventy": 70, "eighty": 80, "ninety": 90}
_VALUES = {}
_VALUES.update(_AR_ONES)
_VALUES.update(_AR_TENS)
_VALUES.update(_AR_HUNDREDS)
_VALUES.update(_EN_ONES)
_VALUES.update(_EN_TENS)
_VALUES["hundred"] = 100

_HALVES = {"نص", "ونص", "half", "a half"}
_QUARTERS = {"ربع", "وربع", "quarter"}
_DECIMAL_WORDS = {"فاصله", "فاصله", "نقطه", "point", "dot", "."}
_CONNECTORS = {"و", "and", "and-a"}

# what the surrounding words have to say for a spoken number to be a number
_CUE_BEFORE = re.compile(
    r"معدل|تقدير|درج|cgpa|gpa|average|grade|ساع|hour|credit|مستوي|level|semester|فصل|فصول", re.I)
_CUE_AFTER = re.compile(
    r"^\s*(?:ساع|ساعات|سنه|hours?|hrs?|credits?|مستوي|level|semester|فصل|فصول|%|بالميه)", re.I)

_TOKEN_RE = re.compile(r"\S+")


def _norm(token: str) -> str:
    """One token as the lexicon spells it: no marks, no punctuation, unified letters."""
    out = token.strip().strip("،,.!?؛:؛«»\"'()[]{}؟-")
    out = re.sub(r"[\u064B-\u0652\u0640]", "", out)
    out = out.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")
    return out.lower()


def _split_connector(word: str) -> tuple:
    """("و", "عشرين") -> ("عشرين", True) so "مية وعشرين" composes to 120."""
    if word.startswith("و") and word[1:] in _VALUES or word.startswith("و") and word[1:] in _HALVES:
        return word[1:], True
    return word, False


def _sum(tokens: list) -> Optional[float]:
    if not tokens:
        return None
    total = 0.0
    for word in tokens:
        if word not in _VALUES:
            return None
        total += _VALUES[word]
    return total


def _compose(words: list) -> Optional[float]:
    """A run of number words as one value: "مية وعشرين" -> 120, "تلاته ونص" -> 3.5, "three point
    five" -> 3.5. None when the run is not a number this module is willing to read."""
    words = [w for w in words if w not in _CONNECTORS]
    if not words:
        return None
    if any(w in _DECIMAL_WORDS for w in words):
        at = next(i for i, w in enumerate(words) if w in _DECIMAL_WORDS)
        left, right = words[:at], words[at + 1:]
        whole = _sum(left) if left else 0.0
        if whole is None or not right:
            return None
        digits = []
        for w in right:                      # each word after the point is one digit
            if w in _VALUES and _VALUES[w] < 10:
                digits.append(str(int(_VALUES[w])))
            else:
                return None
        return round(whole + float("0." + "".join(digits)), 4)
    fraction = 0.0
    core = []
    for w in words:
        if w in _HALVES:
            fraction += 0.5
        elif w in _QUARTERS:
            fraction += 0.25
        else:
            core.append(w)
    whole = _sum(core) if core else None
    if whole is None:
        return None
    return round(whole + fraction, 4)


def _has_decimal_marker(words: list) -> bool:
    return any(w in _DECIMAL_WORDS or w in _HALVES or w in _QUARTERS for w in words)


def _fmt(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else ("%g" % value)


def spoken_numbers(text: str) -> tuple:
    """(the text with its spoken numbers in digits, one record per number that was rewritten).

    A record is {"value", "raw" (the words as typed), "kind": "decimal" | "plain", "cue": the cue
    that allowed it or "" when only the decimal rule allowed it}.
    """
    if not text:
        return text, [], []
    # "two and a half" and "a half" are one number, so they reach the lexicon as one word
    text = re.sub(r"\band\s+a\s+half\b", " and half", text, flags=re.I)
    text = re.sub(r"(?<![A-Za-z])a\s+half\b", " half", text, flags=re.I)
    tokens = list(_TOKEN_RE.finditer(text))
    others_digits = len(re.findall(r"\d", text)) > 0
    out, cursor, i, rewrites, skipped = [], 0, 0, [], []
    while i < len(tokens):
        word, _ = _split_connector(_norm(tokens[i].group(0)))
        if word not in _VALUES and word not in _HALVES and word not in _QUARTERS \
                and word not in _DECIMAL_WORDS:
            i += 1
            continue
        # a run of number words, connectors allowed between them
        run, j, words = [], i, []
        while j < len(tokens):
            raw = _norm(tokens[j].group(0))
            if raw in _CONNECTORS:
                words.append(raw)
                run.append(j)
                j += 1
                continue
            core, _conn = _split_connector(raw)
            if core in _VALUES or core in _HALVES or core in _QUARTERS or core in _DECIMAL_WORDS:
                words.append(core)
                run.append(j)
                j += 1
                continue
            break
        value = _compose(words)
        if value is None:
            i = j if j > i else i + 1
            continue
        start, end = tokens[run[0]].start(), tokens[run[-1]].end()
        before, after = text[max(0, start - 30):start], text[end:end + 20]
        allowed = bool(_CUE_BEFORE.search(before) or _CUE_AFTER.search(after))
        if not allowed and _has_decimal_marker(words) and not others_digits and 0 < value <= 4:
            allowed = True                   # a decimal in this regulation is a CGPA, nothing else
        if not allowed:
            skipped.append({"value": value, "raw": text[start:end], "kind":
                            "decimal" if _has_decimal_marker(words) else "plain"})
        if allowed:
            raw = text[start:end]
            out.append(text[cursor:start])
            out.append(_fmt(value))
            cursor = end
            rewrites.append({"value": value, "raw": raw, "kind":
                             "decimal" if _has_decimal_marker(words) else "plain",
                             "cue": (before[-12:] + after[:12]).strip() if (
                                 _CUE_BEFORE.search(before) or _CUE_AFTER.search(after)) else ""})
        i = j
    out.append(text[cursor:])
    return "".join(out), rewrites, skipped


def spoken_to_digits(text: str) -> str:
    """Just the rewritten text, for callers that do not need the record of what changed."""
    return spoken_numbers(text)[0]


def ambiguous_numbers(text: str) -> list:
    """The spoken numbers the text contains but that the words around them do not identify."""
    return spoken_numbers(text)[2]
