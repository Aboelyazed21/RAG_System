"""The reasoning layer: a forward-chaining rule engine over facts read from the regulation.

Every rule names the article and the page it comes from. A rule never invents a
number: the numbers here are the ones printed in the regulation, and each rule
carries the page where its number is printed.

The engine runs before any text is composed, and a rule can BLOCK: when a
blocking rule fails the agent is not allowed to give a positive answer, it has
to explain the blocker instead.

Chaining goes through working memory (wm): a rule derives a fact and a later
rule reads it. The probation rule derives load_cap = 12, and the maximum-load
rule takes the smaller of that and the CGPA band, showing in the trace which rule
derived what.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

TOTAL_CREDITS = 136          # Article 17(1), p.16
MIN_LOAD = 9                 # Article 8(1), p.8
SUMMER_MAX = 9               # Article 8(2), p.8
PROBATION_LOAD = 12          # Article 16(5), p.14
FIELD_TRAINING_CREDITS = 68  # Article 13(3), p.10 (50 per cent of 136)
PROJECT_CREDITS = 96         # Article 13(7), p.10 (70 per cent of 136)
ATTENDANCE_MIN = 75.0        # Article 11(1), p.9
MIN_SEMESTERS = 6            # Article 17(3), p.16
GRAD_CGPA = 2.00             # Article 17(1), p.16
DISMISS_CONSECUTIVE = 4      # Article 21(1), p.18
DISMISS_TOTAL = 6            # Article 21(1), p.18

# The grade-point table, Article 16(1), p.13. Every value here is printed in the regulation:
# A+ is 4.00 and F is zero, so 4.00 is the top of the CGPA scale and 1.00 (D-) the lowest pass.
GRADE_ARTICLE, GRADE_PAGE = "16(1)", 13
GRADE_POINTS = {"A+": 4.00, "A": 3.70, "A-": 3.40, "B+": 3.20, "B": 3.00, "B-": 2.80,
                "C+": 2.60, "C": 2.40, "C-": 2.20, "D+": 2.00, "D": 1.50, "D-": 1.00,
                "F": 0.00}
# P is a pass in a pass/fail course, W is a withdrawal and Abs an absence: neither is a pass,
# and I / Con are not final grades at all (Article 16(1), p.13).
GRADE_OUTCOMES = {"P": True, "F": False, "W": False, "ABS": False, "I": None, "CON": None}
GRADE_PASS_POINTS = 1.00     # D- is the lowest grade that passes, Article 16(1), p.13

# The general classification (التقدير العام) by CGPA, Article 16(3), p.14, printed as a table:
# (low, high, Arabic name, English name). `high` is exclusive; None means open ended.
CLASSIFICATION_ARTICLE, CLASSIFICATION_PAGE = "16(3)", 14
CLASSIFICATION = [
    (3.50, None, "ممتاز", "Excellent"),
    (3.00, 3.50, "جيد جدا", "Very good"),
    (2.50, 3.00, "جيد", "Good"),
    (2.00, 2.50, "مقبول", "Pass"),
    (1.00, 2.00, "ضعيف", "Weak"),
    (0.00, 1.00, "ضعيف جدا", "Very weak"),
]

# The load cap by CGPA band, Article 8(1), p.8, as a table so a rule and an analysis read the
# same numbers: (low, high, cap, band in English, band in Arabic). `high` exclusive, None open.
LOAD_BANDS = [
    (3.00, None, 21, "CGPA 3.00 or above", "CGPA 3.00 وأعلى"),
    (2.00, 3.00, 18, "CGPA 2.00 to under 3.00", "CGPA من 2.00 لأقل من 3.00"),
    (1.00, 2.00, 15, "CGPA 1.00 to under 2.00", "CGPA من 1.00 لأقل من 2.00"),
    (0.00, 1.00, 12, "CGPA below 1.00", "CGPA أقل من 1.00"),
]


def load_cap_for(cgpa: float) -> Optional[dict]:
    """The load cap the CGPA band gives, with the band as the regulation words it."""
    if cgpa is None:
        return None
    for low, high, cap, band_en, band_ar in LOAD_BANDS:
        if cgpa >= low and (high is None or cgpa < high):
            return {"cap": cap, "band_en": band_en, "band_ar": band_ar,
                    "article": "8(1)", "page": 8}
    return None


# The scale each student number has to sit on. A value outside it is not a wrong answer to
# compute: it is a value the regulation cannot hold, so the agent refuses it and says why.
# (low, high, why in English, why in Arabic, the source that sets the scale)
SCALE = {
    "cgpa": (0.00, 4.00,
             "the grade table tops out at 4.00 for A+ and gives F zero",
             "أعلى نقاط في جدول التقديرات 4.00 (A+) وF بصفر",
             f"Art {GRADE_ARTICLE}, p.{GRADE_PAGE}"),
    "semester_gpa": (0.00, 4.00,
                     "the grade table tops out at 4.00 for A+ and gives F zero",
                     "أعلى نقاط في جدول التقديرات 4.00 (A+) وF بصفر",
                     f"Art {GRADE_ARTICLE}, p.{GRADE_PAGE}"),
    "credits_passed": (0, TOTAL_CREDITS,
                       f"the degree is {TOTAL_CREDITS} credit hours",
                       f"الدرجة {TOTAL_CREDITS} ساعة معتمدة",
                       "Art 17(1), p.16"),
    "registered_hours": (0, TOTAL_CREDITS,
                         f"the degree is {TOTAL_CREDITS} credit hours",
                         f"الدرجة {TOTAL_CREDITS} ساعة معتمدة",
                         "Art 17(1), p.16"),
    "level": (1, 4,
              "the regulation defines four levels, Freshman to Senior",
              "اللائحة فيها أربع مستويات، من الأول للرابع",
              "Art 12(1), p.10"),
    "attendance": (0, 100,
                   "attendance is a percentage of the teaching hours",
                   "الحضور نسبة مئوية من ساعات التدريس",
                   "Art 11(1), p.9"),
}

SCALE_LABELS = {
    "cgpa": "CGPA", "semester_gpa": "semester GPA", "credits_passed": "passed credit hours",
    "registered_hours": "registered credit hours", "level": "level", "attendance": "attendance",
}


def check_scale(field_name: str, value) -> Optional[dict]:
    """The scale record when the value is off the regulation's scale, else None.

    It returns the parts, not a finished sentence: the answer is written in the student's
    language, and a sentence built here in English would leak English into an Arabic answer.
    """
    scale = SCALE.get(field_name)
    if scale is None or value is None:
        return None
    low, high, why_en, why_ar, source = scale
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if low <= v <= high:
        return None
    return {"low": low, "high": high, "why_en": why_en, "why_ar": why_ar, "source": source}


def grade_points(letter: str):
    """The points the printed table gives a letter grade, or None for a grade that is not final."""
    return GRADE_POINTS.get(str(letter or "").strip().upper())


def grade_is_pass(letter: str) -> Optional[bool]:
    """True for a pass, False for a fail or a withdrawal, None when the grade is not final."""
    key = str(letter or "").strip().upper()
    if key in GRADE_OUTCOMES:
        return GRADE_OUTCOMES[key]
    points = GRADE_POINTS.get(key)
    if points is None:
        return None
    return points >= GRADE_PASS_POINTS


def classification_for(cgpa: float) -> Optional[dict]:
    """The band the CGPA falls in, from the table on p.14. None when there is no CGPA."""
    if cgpa is None:
        return None
    for low, high, name_ar, name_en in CLASSIFICATION:
        if cgpa >= low and (high is None or cgpa < high):
            if high is None:
                band_en, band_ar = f"{low:.2f} and above", f"{low:.2f} فأكثر"
            elif low <= 0.0:
                band_en, band_ar = f"below {high:.2f}", f"أقل من {high:.2f}"
            else:
                band_en = f"{low:.2f} to under {high:.2f}"
                band_ar = f"من {low:.2f} لأقل من {high:.2f}"
            return {"name_ar": name_ar, "name_en": name_en, "band_en": band_en,
                    "band_ar": band_ar, "low": low, "high": high}
    return None


@dataclass
class Premise:
    text: str
    source: str


@dataclass
class Outcome:
    rule_id: str
    title: str
    article: str
    page: int
    status: str          # pass | fail | warn | info | unknown
    severity: str        # block | warn | info
    message: str
    premises: list = field(default_factory=list)
    derived: dict = field(default_factory=dict)

    @property
    def blocks(self) -> bool:
        return self.severity == "block" and self.status == "fail"

    def why_lines(self) -> list:
        lines = [f"{self.rule_id} {self.title} -> {self.status.upper()} (Art {self.article}, p.{self.page})"]
        for p in self.premises:
            lines.append(f"    because {p.text}   [{p.source}]")
        for k, v in self.derived.items():
            lines.append(f"    derived {k} = {v}   (from {self.rule_id}, p.{self.page})")
        lines.append(f"    so: {self.message}")
        return lines


@dataclass
class Facts:
    """What the system was told about the student, and what it was asked."""
    passed: set = field(default_factory=set)
    credits_passed: Optional[int] = None
    cgpa: Optional[float] = None
    semester_gpa: Optional[float] = None
    registered_hours: Optional[int] = None
    level: Optional[int] = None              # stated level, when the student names it
    semester: str = "fall"                  # fall | spring | summer
    first_semester: bool = False
    attendance: Optional[float] = None      # per cent
    field_training_done: Optional[bool] = None
    semesters_completed: Optional[int] = None
    warnings_consecutive: Optional[int] = None
    warnings_total: Optional[int] = None
    target_course: Optional[str] = None
    remaining_to_graduate: Optional[int] = None
    graduation_possible: bool = False
    registration_check: bool = False
    audit: bool = False
    asked: str = ""                  # the intent, so a rule can state its threshold when asked about it
    # -- the hypothetical the question puts: "if I take 12 more hours at a B average" ---------
    # They are not the record and no rule reads them: the analysis layer computes with them and
    # the answer says, in the values block, that they came from the question.
    hours_more: Optional[int] = None        # credit hours the question adds
    average_grade: Optional[str] = None     # the letter average the question assumes
    target_band: Optional[str] = None       # the classification the question aims at, if named
    # -- what the student stated in the question itself -------------------
    stated_grades: dict = field(default_factory=dict)   # course code -> letter grade he named
    failed: set = field(default_factory=set)            # courses he said he failed
    # where each value came from, so the WHY trace and the answer can say it out loud:
    # "question" (stated in the question), "record" (the demo record) or absent (typed in)
    sources: dict = field(default_factory=dict)

    def source_of(self, field_name: str) -> str:
        where = self.sources.get(field_name)
        if where == "question":
            return "stated in the question"
        if where == "record":
            return "the demo record"
        return "student input"


@dataclass
class EngineRun:
    outcomes: list
    facts_derived: dict
    passes: int

    @property
    def blocked(self) -> bool:
        return any(o.blocks for o in self.outcomes)

    @property
    def blockers(self) -> list:
        return [o for o in self.outcomes if o.blocks]

    @property
    def warnings(self) -> list:
        return [o for o in self.outcomes if o.status in ("warn", "fail") and not o.blocks]

    def by_id(self, rule_id: str) -> Optional[Outcome]:
        for o in self.outcomes:
            if o.rule_id == rule_id:
                return o
        return None

    def trace(self) -> list:
        lines = []
        for o in self.outcomes:
            lines.extend(o.why_lines())
        return lines


RuleFn = Callable[["RuleEngine", Facts, dict], Optional[Outcome]]


@dataclass
class Rule:
    rule_id: str
    title: str
    article: str
    page: int
    fn: RuleFn


def rule(rule_id: str, title: str, article: str, page: int):
    def deco(fn: RuleFn) -> RuleFn:
        fn._rule = Rule(rule_id, title, article, page, fn)   # type: ignore[attr-defined]
        return fn
    return deco


# ---------------------------------------------------------------------------
# the rules
# ---------------------------------------------------------------------------
@rule("R1", "Level by passed credit hours", "12", 10)
def r_level(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    if f.credits_passed is None:
        return None
    c = f.credits_passed
    if c < 26:
        level, name = 1, "Freshman"
    elif c < 62:
        level, name = 2, "Sophomore"
    elif c < 96:
        level, name = 3, "Junior"
    else:
        level, name = 4, "Senior"
    return Outcome(
        "R1", "Level by passed credit hours", "12", 10, "info", "info",
        f"{c} passed credit hours put the student in level {level} ({name}).",
        [Premise(f"the student passed {c} credit hours", f.source_of("credits_passed")),
         Premise("Freshman 0-<26, Sophomore 26-<62, Junior 62-<96, Senior 96-<136", "Art 12(1), p.10")],
        {"level": level, "level_name": name},
    )


@rule("R2", "Academic warning and probation", "16(5)", 14)
def r_probation(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    avg, which = (f.semester_gpa, "semester GPA") if f.semester_gpa is not None else (f.cgpa, "CGPA")
    which_field = "semester_gpa" if f.semester_gpa is not None else "cgpa"
    if avg is None:
        return None
    if f.first_semester:
        return Outcome("R2", "Academic warning and probation", "16(5)", 14, "info", "info",
                       "The warning threshold does not apply to the student's first semester at the faculty.",
                       [Premise("this is the student's first semester at the faculty", f.source_of("first_semester")),
                        Premise("the rule applies to any semester other than the first", "Art 16(5), p.14")])
    if avg < GRAD_CGPA:
        return Outcome(
            "R2", "Academic warning and probation", "16(5)", 14, "warn", "warn",
            f"{which} {avg:.2f} is below {GRAD_CGPA:.2f}: the student is warned, placed under academic "
            f"probation, and may register only {PROBATION_LOAD} credit hours.",
            [Premise(f"{which} at the start of the semester is {avg:.2f}", f.source_of(which_field)),
             Premise(f"below {GRAD_CGPA:.2f} means a warning and probation at the minimum load "
                     f"({PROBATION_LOAD} h)", "Art 16(5), p.14"),
             Premise("a student under observation also has his load cut to the minimum", "Art 7(c), p.8")],
            {"probation": True, "load_cap": PROBATION_LOAD},
        )
    return Outcome("R2", "Academic warning and probation", "16(5)", 14, "pass", "info",
                   f"{which} {avg:.2f} is at or above {GRAD_CGPA:.2f}: no warning, no probation.",
                   [Premise(f"{which} is {avg:.2f}", f.source_of(which_field)),
                    Premise(f"the warning line is {GRAD_CGPA:.2f}", "Art 16(5), p.14")])


@rule("R3", "Maximum credit load", "8(1)", 8)
def r_load_max(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    if f.semester == "summer":
        return None                      # R5 owns the summer cap
    premises = []
    if f.graduation_possible:
        cap, band = 21, "the student can graduate in this same semester"
    elif f.first_semester:
        cap, band = 18, "a new student in the first semester of enrolment"
    elif f.cgpa is None:
        if f.registered_hours is None and f.asked == "load":
            return Outcome("R3", "Maximum credit load", "8(1)", 8, "info", "info",
                           "The maximum load depends on the CGPA at the start of the semester: 21 hours at "
                           "3.00 or above, 18 hours from 2.00 to under 3.00, 15 hours from 1.00 to under 2.00, "
                           "12 hours below 1.00. New students get 18 hours in their first semester, and the "
                           "minimum is 9.",
                           [Premise("the cap is 21 / 18 / 15 / 12 hours by CGPA band", "Art 8(1), p.8"),
                            Premise("the minimum is 9 credit hours", "Art 8(1), p.8")])
        if f.registered_hours is None:
            return None
        return Outcome("R3", "Maximum credit load", "8(1)", 8, "unknown", "warn",
                       "The maximum load depends on the CGPA at the start of the semester, which I was not told.",
                       [Premise("no CGPA was given", "student input"),
                        Premise("the cap is 21 / 18 / 15 / 12 hours by CGPA band", "Art 8(1), p.8")])
    else:
        band_info = load_cap_for(f.cgpa)
        cap, band = band_info["cap"], band_info["band_en"]
    premises.append(Premise(f"{band} gives a cap of {cap} credit hours", "Art 8(1), p.8"))
    derived = {"load_cap": cap}
    if "load_cap" in wm and wm["load_cap"]["value"] < cap:
        cap = wm["load_cap"]["value"]
        derived["load_cap"] = cap
        premises.append(Premise(
            f"{wm['load_cap']['rule']} already capped the load at {cap} hours",
            f"derived by {wm['load_cap']['rule']}, p.{wm['load_cap']['page']}"))
    if f.registered_hours is None:
        return Outcome("R3", "Maximum credit load", "8(1)", 8, "info", "info",
                       f"The maximum load for this student is {cap} credit hours.", premises, derived)
    status = "fail" if f.registered_hours > cap else "pass"
    return Outcome(
        "R3", "Maximum credit load", "8(1)", 8, status, "block" if status == "fail" else "info",
        (f"{f.registered_hours} registered hours exceed the cap of {cap} for this student."
         if status == "fail" else
         f"{f.registered_hours} registered hours are within the cap of {cap}."),
        [Premise(f"the student registered {f.registered_hours} credit hours", f.source_of("registered_hours"))] + premises,
        derived,
    )


@rule("R4", "Minimum credit load", "8(1)", 8)
def r_load_min(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    if f.registered_hours is None or f.semester == "summer":
        return None
    if f.registered_hours >= MIN_LOAD:
        return Outcome("R4", "Minimum credit load", "8(1)", 8, "pass", "info",
                       f"{f.registered_hours} registered hours meet the minimum of {MIN_LOAD}.",
                       [Premise(f"{f.registered_hours} hours registered", f.source_of("registered_hours")),
                        Premise(f"the minimum is {MIN_LOAD} credit hours", "Art 8(1), p.8")])
    if f.remaining_to_graduate is None:
        return Outcome("R4", "Minimum credit load", "8(1)", 8, "unknown", "warn",
                       f"{f.registered_hours} hours are below the minimum of {MIN_LOAD}. That is allowed only "
                       f"when fewer than {MIN_LOAD} hours are left to graduate, and I was not told how many "
                       f"are left.",
                       [Premise(f"{f.registered_hours} hours registered", f.source_of("registered_hours")),
                        Premise(f"minimum {MIN_LOAD}, waived only if fewer than {MIN_LOAD} hours remain",
                                "Art 8(1), p.8")])
    if f.remaining_to_graduate < MIN_LOAD:
        return Outcome("R4", "Minimum credit load", "8(1)", 8, "pass", "info",
                       f"{f.registered_hours} hours are below {MIN_LOAD}, but only "
                       f"{f.remaining_to_graduate} hours remain to graduate, so the minimum does not bind.",
                       [Premise(f"{f.remaining_to_graduate} hours left to graduate", f.source_of("remaining_to_graduate")),
                        Premise("the minimum may be crossed when fewer than 9 hours remain", "Art 8(1), p.8")])
    return Outcome("R4", "Minimum credit load", "8(1)", 8, "fail", "block",
                   f"{f.registered_hours} hours are below the minimum of {MIN_LOAD}, and "
                   f"{f.remaining_to_graduate} hours still remain to graduate.",
                   [Premise(f"{f.remaining_to_graduate} hours left to graduate", f.source_of("remaining_to_graduate")),
                    Premise(f"minimum {MIN_LOAD} credit hours", "Art 8(1), p.8")])


@rule("R5", "Summer semester cap", "8(2)", 8)
def r_summer(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    if f.semester != "summer" or f.registered_hours is None:
        return None
    status = "fail" if f.registered_hours > SUMMER_MAX else "pass"
    return Outcome("R5", "Summer semester cap", "8(2)", 8, status,
                   "block" if status == "fail" else "info",
                   (f"{f.registered_hours} hours exceed the summer maximum of {SUMMER_MAX}."
                    if status == "fail" else
                    f"{f.registered_hours} hours are within the summer maximum of {SUMMER_MAX}."),
                   [Premise(f"{f.registered_hours} hours registered in the summer semester", f.source_of("registered_hours")),
                    Premise(f"the summer maximum is {SUMMER_MAX} credit hours", "Art 8(2), p.8")])


@rule("R6", "Prerequisites must be passed first", "9(5)", 8)
def r_prereq(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    code = f.target_course
    if not code:
        return None
    g = engine.graph
    if not g.has(code):
        return Outcome("R6", "Prerequisites must be passed first", "9(5)", 8, "unknown", "warn",
                       f"{code} is not a course in this regulation, so I cannot check its prerequisites.",
                       [Premise(f"{code} was not found among the {len(g)} courses", "course graph")])
    pre = g.direct_prereqs(code)
    # A stated grade is a pass or a fail by the printed table, and R14 derived which: the passed
    # set is the courses the student named as passed plus the ones he named a passing grade for.
    graded = set((wm.get("graded_passed") or {}).get("value") or [])
    passed = set(f.passed) | graded
    # A stated grade is information even when it is a fail: "I got an F in CSB2104" tells the
    # rule that CSB2104 is not passed, which is an answer, not a missing value.
    known = bool(passed) or bool(f.stated_grades) or bool(f.failed)
    if not known and not f.registration_check:
        return None
    if not known:
        return Outcome("R6", "Prerequisites must be passed first", "9(5)", 8, "unknown", "warn",
                       f"{code} has {len(pre)} direct prerequisite(s), but I was not told which courses the "
                       f"student has passed, so I cannot check them.",
                       [Premise("no passed courses were given", "student input"),
                        Premise("a course may not be taken before its prerequisites are passed",
                                "Art 9(5), p.8")])
    if not pre:
        return Outcome("R6", "Prerequisites must be passed first", "9(5)", 8, "pass", "info",
                       f"{code} has no recorded prerequisite, so it can be registered directly.",
                       [Premise(f"no incoming prerequisite edge for {code}", "course graph")])
    missing = [p for p in pre if p["code"] not in passed]
    if missing:
        premises = [Premise(f"{m['code']} {m['title']} is a direct prerequisite of {code}",
                            f"course graph, {m['page'] or 'no page'}") for m in missing]
        premises.append(Premise("a course may not be taken before its prerequisites are passed",
                                "Art 9(5), p.8"))
        names = ", ".join(m["code"] for m in missing)
        verb = "is" if len(missing) == 1 else "are"
        return Outcome("R6", "Prerequisites must be passed first", "9(5)", 8, "fail", "block",
                       f"{code} cannot be registered: {names} {verb} not passed.", premises)
    return Outcome("R6", "Prerequisites must be passed first", "9(5)", 8, "pass", "info",
                   f"All {len(pre)} direct prerequisites of {code} are passed.",
                   [Premise(f"{p['code']} is passed", f.source_of("passed")) for p in pre]
                   + [Premise("a course may not be taken before its prerequisites are passed",
                              "Art 9(5), p.8")])


@rule("R7", "Field training entry", "13(3)", 10)
def r_field_training(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    if f.credits_passed is None:
        if f.asked == "field_training":
            return Outcome("R7", "Field training entry", "13(3)", 10, "info", "info",
                           f"Field training opens after {FIELD_TRAINING_CREDITS} passed credit hours, half of "
                           f"the {TOTAL_CREDITS} needed for the degree; it runs six weeks at 5 hours a week and "
                           f"carries no credit hours.",
                           [Premise(f"field training may start after 50 per cent of the degree, i.e. "
                                    f"{FIELD_TRAINING_CREDITS} hours", "Art 13(3), p.10"),
                            Premise("it is 5 hours over six weeks and carries no credit hours", "Art 13(1)-(2), p.10")])
        return None
    status = "pass" if f.credits_passed >= FIELD_TRAINING_CREDITS else "fail"
    return Outcome(
        "R7", "Field training entry", "13(3)", 10, status, "info" if status == "pass" else "block",
        (f"{f.credits_passed} passed hours reach the {FIELD_TRAINING_CREDITS} needed for field training."
         if status == "pass" else
         f"Field training needs {FIELD_TRAINING_CREDITS} passed credit hours; the student has "
         f"{f.credits_passed}."),
        [Premise(f"{f.credits_passed} credit hours passed", f.source_of("credits_passed")),
         Premise(f"field training may start after 50 per cent of the degree, i.e. "
                 f"{FIELD_TRAINING_CREDITS} hours", "Art 13(3), p.10")],
        {"field_training_eligible": status == "pass"},
    )


@rule("R8", "Graduation project entry", "13(7)", 10)
def r_project(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    level = wm.get("level", {}).get("value")
    if f.credits_passed is None or level is None:
        if f.asked == "project":
            return Outcome("R8", "Graduation project entry", "13(7)", 10, "info", "info",
                           f"The graduation project opens at level 4 with {PROJECT_CREDITS} passed credit hours, "
                           f"70 per cent of the degree, and is registered in the autumn or spring semester.",
                           [Premise(f"the project needs level 4 and {PROJECT_CREDITS} hours", "Art 13(7), p.10"),
                            Premise("it is registered in the main semesters", "Art 13(8), p.10")])
        return None
    problems = []
    if level < 4:
        problems.append(f"the student is in level {level} and the project is for level 4")
    if f.credits_passed < PROJECT_CREDITS:
        problems.append(f"{f.credits_passed} passed hours are below the {PROJECT_CREDITS} needed")
    level_rule = (wm.get("level") or {}).get("rule", "R1")
    premises = [Premise(f"level {level} from {f.credits_passed} passed hours",
                        f"derived by {level_rule}, p.10"),
                Premise(f"the project needs level 4 and 70 per cent of the degree, i.e. "
                        f"{PROJECT_CREDITS} hours", "Art 13(7), p.10")]
    if problems:
        return Outcome("R8", "Graduation project entry", "13(7)", 10, "fail", "block",
                       "Not eligible for the graduation project yet: " + "; ".join(problems) + ".", premises)
    return Outcome("R8", "Graduation project entry", "13(7)", 10, "pass", "info",
                   f"Eligible for the graduation project: level {level} with {f.credits_passed} passed hours.",
                   premises)


@rule("R9", "Attendance to sit the final exam", "11(1)", 9)
def r_attendance(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    if f.attendance is None:
        return None
    status = "fail" if f.attendance < ATTENDANCE_MIN else "pass"
    return Outcome(
        "R9", "Attendance to sit the final exam", "11(1)", 9, status,
        "block" if status == "fail" else "info",
        (f"{f.attendance:.0f}% attendance is below the {ATTENDANCE_MIN:.0f}% required; the student can be "
         f"barred from the final exam and recorded F."
         if status == "fail" else
         f"{f.attendance:.0f}% attendance meets the {ATTENDANCE_MIN:.0f}% requirement."),
        [Premise(f"attendance is {f.attendance:.0f} per cent", f.source_of("attendance")),
         Premise(f"{ATTENDANCE_MIN:.0f} per cent of teaching hours are required", "Art 11(1), p.9")],
    )


@rule("R10", "Graduation requirements", "17", 16)
def r_graduation(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    checks = []
    unknown = []
    if f.credits_passed is not None:
        checks.append((f.credits_passed >= TOTAL_CREDITS,
                       f"{f.credits_passed} of {TOTAL_CREDITS} credit hours passed", "Art 17(1), p.16"))
    else:
        unknown.append("credit hours passed")
    if f.cgpa is not None:
        checks.append((f.cgpa >= GRAD_CGPA, f"CGPA {f.cgpa:.2f} against the {GRAD_CGPA:.2f} minimum",
                       "Art 17(1), p.16"))
    else:
        unknown.append("CGPA")
    if f.semesters_completed is not None:
        checks.append((f.semesters_completed >= MIN_SEMESTERS,
                       f"{f.semesters_completed} of {MIN_SEMESTERS} regular semesters completed",
                       "Art 17(3), p.16"))
    else:
        unknown.append("semesters completed")
    if f.field_training_done is not None:
        checks.append((f.field_training_done, "field training done" if f.field_training_done
                       else "field training not done", "Art 17(4), p.16"))
    else:
        unknown.append("field training")
    if not checks:
        if f.asked == "graduation":
            return Outcome("R10", "Graduation requirements", "17", 16, "info", "info",
                           f"Graduation needs {TOTAL_CREDITS} credit hours with a CGPA of at least "
                           f"{GRAD_CGPA:.2f}, all the zero-credit courses passed, at least {MIN_SEMESTERS} "
                           f"regular semesters, and the field training.",
                           [Premise(f"{TOTAL_CREDITS} credit hours and CGPA {GRAD_CGPA:.2f}", "Art 17(1), p.16"),
                            Premise("all zero-credit courses must be passed", "Art 17(2), p.16"),
                            Premise(f"at least {MIN_SEMESTERS} regular semesters", "Art 17(3), p.16"),
                            Premise("field training must be completed", "Art 17(4), p.16")])
        return None
    failed = [c for c in checks if not c[0]]
    premises = [Premise(t, s) for _, t, s in checks]
    if failed:
        return Outcome("R10", "Graduation requirements", "17", 16, "fail", "block",
                       "Not eligible to graduate yet: " + "; ".join(t for _, t, _ in failed) + ".",
                       premises + [Premise("all five graduation conditions must hold", "Art 17, p.16")])
    if unknown:
        return Outcome("R10", "Graduation requirements", "17", 16, "unknown", "warn",
                       "Every condition I could check holds, but I was not told: " + ", ".join(unknown) + ".",
                       premises)
    return Outcome("R10", "Graduation requirements", "17", 16, "pass", "info",
                   "All the graduation conditions in Article 17 are met.", premises)


@rule("R11", "Dismissal risk and final chance", "21", 18)
def r_dismissal(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    consec, total = f.warnings_consecutive, f.warnings_total
    if consec is None and total is None:
        return None
    if (consec or 0) >= DISMISS_CONSECUTIVE or (total or 0) >= DISMISS_TOTAL:
        return Outcome("R11", "Dismissal risk and final chance", "21", 18, "fail", "block",
                       f"Under Article 21 the student is dismissed: {consec or 0} consecutive warnings and "
                       f"{total or 0} in total.",
                       [Premise(f"{consec or 0} consecutive warnings, {total or 0} in total", f.source_of("warnings_consecutive")),
                        Premise("four consecutive or six separate warnings mean dismissal", "Art 21(1), p.18")])
    near = (consec or 0) >= DISMISS_CONSECUTIVE - 1 or (total or 0) >= DISMISS_TOTAL - 1
    if near:
        return Outcome("R11", "Dismissal risk and final chance", "21", 18, "warn", "warn",
                       f"One more warning reaches the dismissal line ({DISMISS_CONSECUTIVE} consecutive or "
                       f"{DISMISS_TOTAL} in total).",
                       [Premise(f"{consec or 0} consecutive warnings, {total or 0} in total", f.source_of("warnings_consecutive")),
                        Premise("four consecutive or six separate warnings mean dismissal", "Art 21(1), p.18")])
    return Outcome("R11", "Dismissal risk and final chance", "21", 18, "pass", "info",
                   f"{consec or 0} consecutive and {total or 0} total warnings are below the dismissal line.",
                   [Premise(f"{consec or 0} consecutive warnings, {total or 0} in total", f.source_of("warnings_consecutive")),
                    Premise("the line is four consecutive or six separate warnings", "Art 21(1), p.18")])


@rule("R12", "Course code agrees with its level and semester", "20", 18)
def r_code_consistency(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    if not f.audit:
        return None
    g = engine.graph
    bad = []
    for code, c in sorted(g.courses.items()):
        digits = "".join(ch for ch in code if ch.isdigit())
        if len(digits) != 4 or c.level is None or c.semester is None:
            continue
        if int(digits[0]) != c.level or int(digits[1]) != c.semester:
            bad.append(f"{code} (code says level {digits[0]}, semester {digits[1]}; "
                       f"table says level {c.level}, semester {c.semester})")
    if bad:
        return Outcome("R12", "Course code agrees with its level and semester", "20", 18, "warn", "warn",
                       f"{len(bad)} course code(s) disagree with the level and semester in the tables: "
                       + "; ".join(bad[:6]) + ("..." if len(bad) > 6 else ""),
                       [Premise(f"checked all {len(g.courses)} course codes", "course graph"),
                        Premise("the thousands digit is the level and the hundreds digit is the semester",
                                "Art 20(1), p.18")])
    return Outcome("R12", "Course code agrees with its level and semester", "20", 18, "pass", "info",
                   f"All {len(g.courses)} course codes agree with the level and semester in the tables.",
                   [Premise(f"checked all {len(g.courses)} course codes", "course graph"),
                    Premise("the thousands digit is the level and the hundreds digit is the semester",
                            "Art 20(1), p.18")])


@rule("R15", "Level stated by the student", "12(1)", 10)
def r_stated_level(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    """A level the student states, against the four levels the regulation defines.

    It derives `level` into working memory, so the project rule reads it the same way it
    reads the level the passed hours give. When the two disagree the rule says so instead
    of quietly picking one.
    """
    if f.level is None:
        return None
    level = int(f.level)
    names = {1: "Freshman", 2: "Sophomore", 3: "Junior", 4: "Senior"}
    premises = [Premise(f"the student states level {level}", f.source_of("level")),
                Premise("the regulation defines four levels, Freshman to Senior", "Art 12(1), p.10")]
    # the premise says where the level came from; the message does not claim it was the question
    message = f"Level {level} ({names.get(level, '')}) is the level used for this check."
    if f.credits_passed is not None:
        from_hours = 1 if f.credits_passed < 26 else 2 if f.credits_passed < 62 else 3 if f.credits_passed < 96 else 4
        if from_hours != level:
            premises.append(Premise(
                f"the {f.credits_passed} passed hours give level {from_hours}", "derived by R1, p.10"))
            message += (f" The {f.credits_passed} passed hours give level {from_hours}, so the two do not "
                        f"agree; the level above is the one that was given.")
    return Outcome("R15", "Level stated by the student", "12(1)", 10, "info", "info", message,
                   premises, {"level": level, "level_name": names.get(level, "")})


# ---------------------------------------------------------------------------
# the classification and the grade table: the two rules a stated fact reaches
# ---------------------------------------------------------------------------
@rule("R13", "General classification from the CGPA", CLASSIFICATION_ARTICLE, CLASSIFICATION_PAGE)
def r_classification(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    """The general classification (التقدير) of a CGPA, and what that CGPA line allows."""
    band = classification_for(f.cgpa)
    if band is None:
        return None
    cgpa = float(f.cgpa)
    clears = cgpa >= GRAD_CGPA
    tail = (f"It is at or above the {GRAD_CGPA:.2f} line, so there is no warning and the graduation "
            f"CGPA condition is met." if clears else
            f"It is below the {GRAD_CGPA:.2f} line, so the student is warned, placed under probation "
            f"with the load cut to {PROBATION_LOAD} hours, and the graduation CGPA condition is not met.")
    return Outcome(
        "R13", "General classification from the CGPA", CLASSIFICATION_ARTICLE, CLASSIFICATION_PAGE,
        "info", "info",
        (f"CGPA {cgpa:.2f} falls in the band {band['band_en']}, whose general classification is "
         f"{band['name_ar']} ({band['name_en']}). {tail}"),
        [Premise(f"the CGPA at the start of the semester is {cgpa:.2f}", f.source_of("cgpa")),
         Premise(f"{band['name_ar']} ({band['name_en']}) covers {band['band_en']}",
                 f"Art {CLASSIFICATION_ARTICLE}, p.{CLASSIFICATION_PAGE}"),
         Premise(f"below {GRAD_CGPA:.2f} means a warning and probation at the minimum load "
                 f"({PROBATION_LOAD} h)", "Art 16(5), p.14"),
         Premise(f"the graduation minimum CGPA is {GRAD_CGPA:.2f}", "Art 17(1), p.16")],
        {"classification_ar": band["name_ar"], "classification_en": band["name_en"],
         "classification_band": band["band_en"]},
    )


@rule("R14", "A stated course grade against the pass line", GRADE_ARTICLE, GRADE_PAGE)
def r_stated_grades(engine, f: Facts, wm: dict) -> Optional[Outcome]:
    """A grade the student states for a course, read against the printed grade table."""
    if not f.stated_grades:
        return None
    passed, failed, premises = [], [], []
    for code, letter in sorted(f.stated_grades.items()):
        key = str(letter).strip().upper().replace("−", "-")
        verdict = grade_is_pass(key)
        if verdict is None:
            premises.append(Premise(f"{code} is stated with grade {key}, which is not a final grade",
                                    f"Art {GRADE_ARTICLE}, p.{GRADE_PAGE}"))
            continue
        points = grade_points(key)
        (passed if verdict else failed).append(code)
        shown = f"{points:.2f} points, " if points is not None else ""
        premises.append(Premise(
            f"{code} is stated with grade {key} = {shown}which "
            f"{'counts as passed' if verdict else 'does not count as passed'}",
            f"Art {GRADE_ARTICLE}, p.{GRADE_PAGE}"))
    if not premises:
        return None
    premises.append(Premise(f"a grade of D- ({GRADE_PASS_POINTS:.2f} points) is the lowest pass, and F is zero",
                            f"Art {GRADE_ARTICLE}, p.{GRADE_PAGE}"))
    return Outcome(
        "R14", "A stated course grade against the pass line", GRADE_ARTICLE, GRADE_PAGE,
        "info", "info",
        f"Stated course grades: {len(passed)} count as passed, {len(failed)} do not.",
        premises, {"graded_passed": passed, "graded_failed": failed},
    )


# Which of the student's own values each rule reads. The answer lists exactly these in its
# "values used" block, so a rule that was checked and not needed does not clutter it.
RULE_FIELDS = {
    "R1": {"credits_passed"},
    "R2": {"cgpa", "semester_gpa", "first_semester"},
    "R3": {"registered_hours", "cgpa", "first_semester"},
    "R4": {"registered_hours", "remaining_to_graduate"},
    "R5": {"registered_hours", "semester"},
    "R6": {"passed", "stated_grades"},
    "R7": {"credits_passed"},
    "R8": {"credits_passed", "level"},
    "R9": {"attendance"},
    "R10": {"credits_passed", "cgpa", "semesters_completed"},
    "R11": {"warnings_consecutive", "warnings_total"},
    "R12": set(),
    "R13": {"cgpa"},
    "R14": {"stated_grades"},
    "R15": {"level", "credits_passed"},
}


# ---------------------------------------------------------------------------
# the engine
# ---------------------------------------------------------------------------
class RuleEngine:
    """Forward chaining: run every rule, collect derived facts, run again until nothing new."""

    def __init__(self, graph, rules: Optional[list] = None):
        self.graph = graph
        self.rules: list = rules if rules is not None else [
            fn._rule for fn in (r_level, r_probation, r_load_max, r_load_min, r_summer, r_prereq,
                                r_field_training, r_project, r_attendance, r_graduation,
                                r_dismissal, r_code_consistency, r_classification, r_stated_grades,
                                r_stated_level)
        ]

    def run(self, facts: Facts) -> EngineRun:
        wm: dict = {}
        results: dict = {}
        last_version = {}
        passes = 0
        for passes in range(1, 6):
            progressed = False
            version = tuple(sorted(wm))
            for r in self.rules:
                if last_version.get(r.rule_id) == version:
                    continue
                outcome = r.fn(self, facts, wm)
                last_version[r.rule_id] = version
                if outcome is None:
                    continue
                results[r.rule_id] = outcome
                for k, v in outcome.derived.items():
                    if k not in wm or wm[k]["value"] != v:
                        wm[k] = {"value": v, "rule": r.rule_id, "page": r.page}
                        progressed = True
            if not progressed:
                break
        ordered = [results[r.rule_id] for r in self.rules if r.rule_id in results]
        return EngineRun(ordered, wm, passes)
