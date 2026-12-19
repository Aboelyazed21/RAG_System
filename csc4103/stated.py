"""Facts the student states in the question, read before any rule runs.

The demo record answers "what is my classification" for one invented student. A
what-if question asks the same regulation about a student the question describes:
"my GPA is 3, what is my classification", "عدّيت ١٢٠ ساعة، ينفع أدخل التدريب
الميداني؟". This module is the only place that reads those numbers out of the
question, in Arabic or English, and it decides which of them the regulation
cannot hold at all.

What it does:

  * finds the value and keeps the words it came from, so the answer can quote the
    student back to himself;
  * accepts Arabic-Indic digits, the Arabic decimal separator and shadda, because
    a student types معدلي ٣٫٠ as often as my GPA is 3.0;
  * checks every number against the scale the regulation prints (`rules.SCALE`) and
    reports the ones that fall outside it instead of computing with them;
  * says nothing at all when the question states nothing, so a plain regulation
    question keeps using the record and the rules exactly as before.

A value found here overrides the record for that one answer. That is the whole
point: the record is a demo, and the question is the student's own hypothesis.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from .rules import SCALE_LABELS, check_scale
from .words import spoken_numbers, ambiguous_numbers

# ---------------------------------------------------------------------------
# reading the text the way a student types it
# ---------------------------------------------------------------------------
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_GRADE_DASHES = re.compile(r"[\u2212\u2013\u2014]")


def fold(text: str) -> str:
    """Digits, separators and marks normalised; the Arabic letters are left alone."""
    out = _DIACRITICS.sub("", str(text or ""))
    out = out.translate(_AR_DIGITS).replace("٫", ".").replace("٬", "").replace("٪", "%")
    return _GRADE_DASHES.sub("-", out)


NUM = r"\d+(?:\.\d+)?"
CODE = r"[A-Za-z]{3}\s?-?\s?\d{4}"
_CODE_FIND = re.compile(CODE)

# A letter grade as the table on p.13 prints it. Longest first, so B+ is not read as B.
GRADE = r"(?:A\+|A-|A|B\+|B-|B|C\+|C-|C|D\+|D-|D|F|W|Abs|I|P|Con)"
_GRADE_ONLY = re.compile(rf"^{GRADE}$", re.I)


def _norm_grade(raw: str) -> str:
    key = str(raw or "").strip().upper().replace("−", "-").replace("–", "-")
    return {"ABS": "ABS", "CON": "CON"}.get(key, key)


# ---------------------------------------------------------------------------
# what was found
# ---------------------------------------------------------------------------
@dataclass
class Stated:
    field: str
    value: object
    raw: str                 # the exact fragment of the question this came from

    @property
    def label(self) -> str:
        return SCALE_LABELS.get(self.field, self.field)


@dataclass
class Invalid:
    field: str
    value: object
    raw: str
    scale: dict              # low, high, why_en, why_ar and the article that sets the scale

    @property
    def label(self) -> str:
        return SCALE_LABELS.get(self.field, self.field)

    @property
    def source(self) -> str:
        return self.scale.get("source", "")


@dataclass
class StatedFacts:
    values: dict = field(default_factory=dict)        # field -> Stated
    grades: dict = field(default_factory=dict)        # course code -> Stated(grade)
    passed: list = field(default_factory=list)        # course codes named as passed
    failed: list = field(default_factory=list)        # course codes named as failed
    invalid: list = field(default_factory=list)       # values the regulation cannot hold
    questions: list = field(default_factory=list)     # (field, the words that triggered it)
    ambiguous: list = field(default_factory=list)     # spoken numbers nothing identified

    def __bool__(self) -> bool:
        return bool(self.values or self.grades or self.passed or self.failed)

    def get(self, name, default=None):
        item = self.values.get(name)
        return item.value if item is not None else default

    @property
    def fields(self) -> list:
        return sorted(self.values)


# ---------------------------------------------------------------------------
# the patterns
# ---------------------------------------------------------------------------
# Order matters inside each list: the first match wins. Every pattern captures the number
# (or the code) in group 1, and the matched text is kept as the student's own words.
CGPA_PATTERNS = [
    rf"(?:my|the)\s+(?:cumulative\s+|overall\s+|current\s+)?gpa\s*(?:is|of|=|:|at|stands\s+at)?\s*({NUM})",
    rf"(?:my\s+|the\s+)?cgpa\s*(?:is|of|=|:|at|stands\s+at)\s*({NUM})",
    rf"(?:with|having|given)\s+(?:an?\s+)?(?:cgpa|gpa)\s+(?:of\s+)?({NUM})",
    rf"({NUM})\s*(?:as\s+(?:my|the)\s+)?(?:cgpa|gpa)\b",
    rf"(?:ال)?(?:cgpa|gpa)\s*(?:هو|بتاعي|=|:)?\s*({NUM})",
    rf"معدل[يى]\s*(?:التراكم[يى])?\s*(?:هو|بتاعي|=|:)?\s*({NUM})",
    rf"(?:ال)?معدل\s*التراكم[يى]\s*(?:هو|=|:)?\s*({NUM})",
    rf"معدل[يى]\s*({NUM})",
]
SEMESTER_GPA_PATTERNS = [
    rf"semester\s+gpa\s*(?:is|of|=|:)?\s*({NUM})",
    rf"(?:gpa|معدل)\s*(?:ال)?فصل[يى]?\s*(?:is|of|=|:)?\s*({NUM})",
    rf"معدل\s*(?:ال)?فصل\s*(?:هو|=|:)?\s*({NUM})",
]
CREDITS_PASSED_PATTERNS = [
    rf"(?:passed|completed|finished|earned|done)\s*(?:of\s*)?({NUM})\s*"
    rf"(?:credit\s*hours?|credits?|hours?|hrs?|h)\b",
    rf"({NUM})\s*passed\s*(?:credit\s*hours?|credits?|hours?|hrs?)",
    rf"({NUM})\s*(?:credit\s*hours?|credits?|hours?|hrs?)\s*"
    rf"(?:passed|completed|done|so\s+far|already|under\s+my\s+belt)",
    rf"(?:عديت|عد[ّ]?يت|خلصت|اجتزت|نجحت\s*ف[يى]|معايا|معي|عندى|عندي)\s*(?:ال)?({NUM})\s*ساع",
    rf"({NUM})\s*ساع[ةه]\s*(?:معتمدة|معتمده)?\s*(?:عديتها|عد[ّ]?يتها|خلصتها|اجتزتها)",
]
REGISTERED_PATTERNS = [
    rf"(?:registering|register|registered|taking|enrolled\s+in|enrolling\s+in|a\s+load\s+of|load\s+of)"
    rf"\s*(?:for\s*)?({NUM})\s*(?:credit\s*hours?|credits?|hours?|hrs?)",
    rf"({NUM})\s*(?:credit\s*hours?|credits?|hours?)\s*(?:this\s+semester|this\s+term|registered)",
    rf"(?:اسجل|أسجل|بسجل|مسجل|سجلت|هسجل)\s*(?:ال)?({NUM})\s*ساع",
]
ATTENDANCE_PATTERNS = [
    rf"(?:attendance|حضور[يى]?|الحضور)\s*(?:is|of|=|:|rate\s+of)?\s*({NUM})\s*"
    rf"(?:%|per\s?cent|بالميه|في\s*الميه)?",
    rf"({NUM})\s*%\s*(?:attendance|حضور)",
]
LEVEL_PATTERNS = [
    rf"(?:i\s*am\s+in\s+|i'm\s+in\s+|in\s+|my\s+)?level\s*({NUM})\b",
    rf"(?:في|ف[يى]|بال)\s*(?:ال)?مستوى\s*({NUM})",
    rf"(?:ال)?مستوى\s*(الأول|الاول|الثاني|التاني|الثالث|التالت|الرابع)",
]
LEVEL_WORDS = {"الأول": 1, "الاول": 1, "الثاني": 2, "التاني": 2,
               "الثالث": 3, "التالت": 3, "الرابع": 4}
SEMESTERS_PATTERNS = [
    rf"(?:finished|completed|done)\s*({NUM})\s*(?:regular\s*)?semesters?",
    rf"(?:خلصت|أكملت|اكملت|انهيت|أنهيت)\s*({NUM})\s*(?:فصول|فصل)",
]
WARN_CONSEC_PATTERNS = [rf"({NUM})\s*consecutive\s*(?:academic\s*)?warnings?"]
WARN_TOTAL_PATTERNS = [rf"({NUM})\s*(?:total\s*)?(?:academic\s*)?warnings?"]
# The hypothetical: "if I take 12 more hours and get a B average". They are not the record and no
# rule reads them; `analysis.py` computes with them and the answer says where they came from.
HOURS_MORE_PATTERNS = [
    rf"({NUM})\s*(?:more|additional|extra)\s*(?:credit\s*hours?|credits?|hours?|hrs?)",
    rf"(?:another|additional|extra)\s*({NUM})\s*(?:credit\s*hours?|credits?|hours?|hrs?)",
    rf"({NUM})\s*ساع(?:ة|ات)\s*(?:كمان|إضافية|اضافية|زيادة|اكتر|أكتر)",
    rf"(?:كمان|إضافية|اضافية|زيادة)\s*({NUM})\s*ساع",
]
AVERAGE_GRADE_PATTERNS = [
    rf"(?:get|gets|getting|with|at|maintain|keep)\s+(?:an?\s+)?({GRADE})\s+average",
    rf"({GRADE})\s+average",
    rf"average\s+(?:of\s+|is\s+)?({GRADE})\b",
    rf"بمعدل\s+({GRADE})",
    rf"معدل(?:ي)?\s+({GRADE})\b",
]
# The classification a question aims at, when it names one ("to reach جيد جدا", "get to Very good").
TARGET_CUE_RE = re.compile(
    r"reach|get\s+to|move\s+up|raise|need\s+to\s+(?:be|get|reach)|to\s+be\s+in|aim(?:ing)?\s+for"
    r"|أوصل|اوصل|أطلع|اطلع|أرفع|ارفع|عشان\s+أ|للوصول|أجيب|اجيب", re.I)
BAND_NAMES = [
    ("جيد جدا", "Very good"), ("very good", "Very good"),
    ("ضعيف جدا", "Very weak"), ("very weak", "Very weak"),
    ("ممتاز", "Excellent"), ("excellent", "Excellent"),
    ("مقبول", "Pass"), ("\bpass\b", "Pass"),
    ("جيد", "Good"), ("\bgood\b", "Good"),
    ("ضعيف", "Weak"), ("\bweak\b", "Weak"),
]
REMAINING_PATTERNS = [
    rf"({NUM})\s*(?:credit\s*hours?|hours?|credits?)\s*(?:left|remaining|to\s+go)",
    rf"(?:left|remaining)\D{{0,10}}({NUM})\s*(?:credit\s*hours?|hours?|credits?)",
    rf"فاضل\s*({NUM})\s*ساع",
]
PASSED_PATTERNS = [
    rf"(?:passed|completed|finished|took|did)\s+((?:{CODE}[\s,]*(?:and\s+|&\s*)?)+)",
    rf"(?:passed|completed)\s+in\s+((?:{CODE}[\s,]*(?:and\s+)?)+)",
    rf"(?:نجحت|خلصت|عديت|عد[ّ]?يت|اجتزت|معايا|معي)\s*(?:في\s*)?((?:{CODE}[\s,]*(?:و\s*)?)+)",
]
FAILED_PATTERNS = [
    rf"(?:failed|didn't\s+pass|did\s+not\s+pass|flunked)\s+(?:in\s+)?((?:{CODE}[\s,]*(?:and\s+)?)+)",
    rf"(?:رسبت|سقطت|مش\s+ناجح)\s*(?:في\s*)?((?:{CODE}[\s,]*(?:و\s*)?)+)",
]
GRADE_PATTERNS = [
    rf"(?:got|scored|received|earned|had|with)\s+(?:an?\s+)?({GRADE})\s+(?:in|at|for|on)\s+({CODE})",
    rf"(?:grade|mark|result)\s+(?:of\s+)?({GRADE})\s+(?:in|at|for|on)\s+({CODE})",
    rf"({CODE})\s*(?:grade|mark|result)?\s*(?:is|was|=|:)\s*({GRADE})\b",
    rf"(?:اخدت|أخدت|جبت|حصلت\s*على|درجتي\s*في|تقديري\s*في)\s*({GRADE})\s*(?:في|ف)\s*({CODE})",
    rf"(?:درجتي|تقديري)\s*في\s*({CODE})\s*(?:هو|=|:)?\s*({GRADE})",
]
# "the field training is done", "خلصت التدريب": a fact about the student the graduation check reads
FIELD_DONE_RE = re.compile(
    r"field\s+training\s+(?:is\s+|was\s+)?(?:done|finished|completed|over)"
    r"|(?:did|finished|completed)\s+(?:my\s+)?field\s+training"
    r"|التدريب\s*(?:الميداني)?\s*(?:خلص|انتهى|انتهيت|اتعمل|عملته|تم)"
    r"|(?:خلصت|خلص|عملت|انهيت|أنهيت)\s*(?:ال)?تدريب", re.I)
SUMMER_RE = re.compile(r"\bsummer\b|صيف[يى]?|الصيفي", re.I)
FIRST_SEMESTER_RE = re.compile(r"first\s+semester|new\s+student|just\s+(joined|enrolled)|"
                               r"أول\s*فصل|اول\s*فصل|فصلي\s*الأول|فصلي\s*الاول", re.I)
FALL_RE = re.compile(r"\bfall\b|\bautumn\b|خريف", re.I)
SPRING_RE = re.compile(r"\bspring\b|ربيع", re.I)


def _first(patterns, text, cast=float):
    """(value, raw) of the first pattern that matches, or (None, "")."""
    for pattern in patterns:
        m = re.search(pattern, text, re.I)
        if not m:
            continue
        try:
            return cast(m.group(1)), m.group(0).strip()
        except (TypeError, ValueError, IndexError):
            continue
    return None, ""


def _codes(text: str) -> list:
    return sorted({m.group(0).replace(" ", "").replace("-", "").upper()
                   for m in _CODE_FIND.finditer(text)})


def _all_codes(patterns, text) -> list:
    out = []
    for pattern in patterns:
        for m in re.finditer(pattern, text, re.I):
            out.extend(_codes(m.group(0)))
    return sorted(set(out))


# ---------------------------------------------------------------------------
# the parse
# ---------------------------------------------------------------------------
def parse_stated(question: str) -> StatedFacts:
    """Everything the question itself states about the student, validated."""
    out = StatedFacts()
    text, spoken, _skipped = spoken_numbers(fold(question))  # "معدلي ثلاثة ونص" -> "معدلي 3.5"
    out.ambiguous = ambiguous_numbers(fold(question))
    if not text.strip():
        return out

    def take(field_name: str, value, raw: str) -> None:
        if value is None:
            return
        problem = check_scale(field_name, value)
        if problem is not None:
            out.invalid.append(Invalid(field_name, value, raw, problem))
            return
        out.values[field_name] = Stated(field_name, value, raw)

    # the CGPA: a semester GPA is a different number, and the rules use them differently
    sem_gpa, sem_raw = _first(SEMESTER_GPA_PATTERNS, text)
    if sem_gpa is not None:
        take("semester_gpa", sem_gpa, sem_raw)
    cgpa, cgpa_raw = _first(CGPA_PATTERNS, text)
    if cgpa is None:
        # a decimal written in words and nothing else ("اتنين فاصلة خمسة", "three point five"):
        # the regulation has exactly one decimal scale, so that is the CGPA the student means
        for item in spoken:
            if item["kind"] == "decimal" and not item["cue"] and 0 < item["value"] <= 4:
                cgpa, cgpa_raw = item["value"], item["raw"]
                break
    if cgpa is not None and sem_gpa is None:
        take("cgpa", cgpa, cgpa_raw)
    elif cgpa is not None and sem_gpa is not None:
        # "معدلي 3 ومعدل الفصل 2.8": both were stated, and both are used
        take("cgpa", cgpa, cgpa_raw)

    for field_name, patterns, cast in (
            ("credits_passed", CREDITS_PASSED_PATTERNS, int),
            ("registered_hours", REGISTERED_PATTERNS, int),
            ("attendance", ATTENDANCE_PATTERNS, float),
            ("level", LEVEL_PATTERNS, str),
            ("semesters_completed", SEMESTERS_PATTERNS, int),
            ("warnings_consecutive", WARN_CONSEC_PATTERNS, int),
            ("warnings_total", WARN_TOTAL_PATTERNS, int),
            ("remaining_to_graduate", REMAINING_PATTERNS, int)):
        value, raw = _first(patterns, text, cast)
        if field_name == "level" and value is not None:
            value = LEVEL_WORDS.get(value) if value in LEVEL_WORDS else int(value)
        take(field_name, value, raw)

    # the hypothetical the question puts, and the band it aims at
    hours_more, hm_raw = _first(HOURS_MORE_PATTERNS, text, int)
    take("hours_more", hours_more, hm_raw)
    avg_grade, ag_raw = _first(AVERAGE_GRADE_PATTERNS, text, str)
    if avg_grade:
        take("average_grade", _norm_grade(avg_grade), ag_raw)
    if TARGET_CUE_RE.search(text):
        for pattern, name in BAND_NAMES:
            if re.search(pattern, text, re.I):
                out.values["target_band"] = Stated("target_band", name, pattern)
                break

    # a semester the question names, for the load rules
    if SUMMER_RE.search(text):
        out.values["semester"] = Stated("semester", "summer", SUMMER_RE.search(text).group(0))
    elif FALL_RE.search(text):
        out.values["semester"] = Stated("semester", "fall", FALL_RE.search(text).group(0))
    elif SPRING_RE.search(text):
        out.values["semester"] = Stated("semester", "spring", SPRING_RE.search(text).group(0))
    if FIELD_DONE_RE.search(text):
        out.values["field_training_done"] = Stated("field_training_done", True,
                                                   FIELD_DONE_RE.search(text).group(0))
    if FIRST_SEMESTER_RE.search(text):
        out.values["first_semester"] = Stated("first_semester", True,
                                              FIRST_SEMESTER_RE.search(text).group(0))

    out.passed = _all_codes(PASSED_PATTERNS, text)
    out.failed = _all_codes(FAILED_PATTERNS, text)
    for pattern in GRADE_PATTERNS:
        for m in re.finditer(pattern, text, re.I):
            a, b = m.group(1), m.group(2)
            if _GRADE_ONLY.match(a):                     # grade first, code second
                grade, code = a, b
            else:
                code, grade = a, b
            code = code.replace(" ", "").replace("-", "").upper()
            key = _norm_grade(grade)
            if key and code:
                out.grades[code] = Stated("grade", key, m.group(0).strip())
    return out
