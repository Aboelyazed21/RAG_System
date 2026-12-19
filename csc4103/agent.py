"""The agent: one question in, one grounded answer out.

Pipeline, in this order and no other:

    parse   -> what is being asked, about which course, with which numbers
    rules   -> forward-chain over the facts; a blocking rule can veto the answer
    retrieve-> the regulation chunks that support the answer, each with its page
    compose -> words, but only words built from the two steps above

If nothing is retrieved and no rule applies, the agent says it does not know.
If a rule fails, it explains the blocker instead of answering past it.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from typing import Optional

from .explain import Composer, cite_source, fact_lines, source_list
from .i18n import DEFAULT_LANG, scale_sentence, t
from .llm import LLMConfig
from .retriever import tokenize as tokenize_q
from .rules import RULE_FIELDS, EngineRun, Facts, RuleEngine
from .stated import StatedFacts, parse_stated

MIN_SCORE = 1.0
MIN_COVERAGE = 0.5   # the best chunk must contain at least half the question's content words

COURSE_RE = re.compile(r"\b([A-Za-z]{3})\s?-?\s?(\d{4})\b")

# "can I register", "am I eligible", "ينفع أسجل": the question is a check, so the prerequisite
# rule reports a missing passed list instead of staying quiet.
REGISTRATION_RE = re.compile(
    r"can i (register|take|enrol|enroll|study)|am i (eligible|allowed)|should i (take|register)"
    r"|do i qualify|ينفع\s*(?:أ|ا)?سجل|ينفع\s*(?:أ|ا)?خذ|ممكن\s*أسجل|أقدر\s*أسجل", re.I)

# "how many credit hours is AIN3101" asks about one course, not about the semester load.
COURSE_HOURS_RE = re.compile(
    r"(?:credit\s*hours?|credits?|hours)\s*(?:of|for|is|are|does|do|has|have)\s*[A-Za-z]{3}\s?-?\s?\d{4}"
    r"|[A-Za-z]{3}\s?-?\s?\d{4}\s*(?:have|has|is|carries|carry)?\s*(?:got\s*)?(?:\d+\s*)?"
    r"(?:credit\s*hours?|credits?|hours)",
    re.I)

INTENTS = [
    ("prereq", [r"prerequisit", r"pre-requisit", r"what .* before",
                r"register\s+(?:for\s+|in\s+)?[a-z]{3}\s?-?\s?\d{4}",
                r"متطلب", r"متطلبات", r"التسجيل في\s+[A-Za-z]{3}\s?\d{4}",
                r"(?:أسجل|اسجل|سجل)\s+(?:في\s+)?[A-Za-z]{3}\s?\d{4}"]),
    ("unlocks", [r"unlock", r"opens? up", r"what .* (open|lead)", r"بيفتح", r"يفتح"]),
    ("chain", [r"\bchain\b", r"full path", r"down to the base", r"سلسلة", r"السلسلة"]),
    ("load", [r"how many (credit )?hours", r"credit load", r"(max|min)imum load", r"overload",
              r"عبء", r"عدد الساعات", r"ساعات"]),
    ("probation", [r"probation", r"academic warning", r"under observation", r"إنذار", r"انذار", r"ملاحظة"]),
    ("project", [r"graduation project", r"مشروع التخرج", r"مشروع"]),
    ("graduation", [r"graduat", r"finish my degree", r"تخرج"]),
    ("field_training", [r"field training", r"تدريب ميداني", r"تدريب"]),
    # "my GPA is 3, what is my classification" is not a load question and not a probation one.
    # A question that names the CGPA and nothing else - "معدلي 3", "my GPA is 3.2" - is a
    # classification question too: the band is what the number means, and the load cap that
    # follows from it is a consequence, not the answer.
    ("classification", [r"classif", r"what (is|'s|s) my (grade|standing|rating)", r"my standing",
                         r"do(es)? (that|it|this) qualify", r"general grade", r"honou?rs?",
                         r"تقدير[يى]?", r"التقدير العام", r"امتياز", r"ممتاز", r"جيد جدا",
                         r"مقبول", r"ضعيف", r"ترتيب[يى]",
                         r"معدل[يى]", r"(?:^|[^\w])معدل(?:[^\w]|$)", r"\bcgpa\b", r"\bgpa\b"]),
    ("dismissal", [r"dismiss", r"expel", r"فصل من الكلية", r"الفصل من"]),
    ("level", [r"what level", r"which level", r"my level", r"مستوى"]),
    ("attendance", [r"attendance", r"absence", r"غياب", r"حضور"]),
    ("code", [r"course code", r"code system", r"نظام الكود", r"كود"]),
    ("passing", [r"pass(ing)? mark", r"fail a course", r"درجة النجاح", r"رسوب"]),
]

# The rules that can decide a question: a failing one of these can block the answer.
RELEVANT = {
    # a registration question is not only the prerequisite: the load it lands in, the minimum
    # load and the standing that caps it all bear on the same semester.
    "prereq": {"R6", "R14", "R2", "R3", "R4", "R5"},
    "unlocks": {"R6"},
    "chain": {"R6"},
    "load": {"R2", "R3", "R4", "R5"},
    "probation": {"R2", "R11"},
    "graduation": {"R1", "R7", "R10"},
    "field_training": {"R1", "R7"},
    "project": {"R1", "R8"},
    "dismissal": {"R2", "R11"},
    "level": {"R1", "R15"},
    "classification": {"R13", "R1", "R2", "R3"},
    "attendance": {"R9"},
    "code": {"R12"},
    "passing": set(),
    "general": set(),
}

# The rules whose own sentence leads the answer for each intent. The others in RELEVANT are read
# for the verdict and for the analysis, and only print when they fail or warn: a registration
# answer should not open with three lines saying the load and the minimum are fine.
HEADLINE = {
    "prereq": {"R6", "R14"},
    "unlocks": {"R6"},
    "chain": {"R6"},
    "load": {"R2", "R3", "R4", "R5"},
    "probation": {"R2", "R11"},
    "graduation": {"R1", "R7", "R10"},
    "field_training": {"R1", "R7"},
    "project": {"R1", "R8"},
    "dismissal": {"R2", "R11"},
    "level": {"R1", "R15"},
    "classification": {"R13", "R1", "R2"},
    "attendance": {"R9"},
    "code": {"R12"},
    "passing": set(),
    "general": set(),
}

# The rules a question with no named intent is read against, by the kind of analysis it gets.
# Without this the answer prints every rule the demo record fires, including ones nobody asked.
# The rule that opens the answer when a question names no intent but its numbers fall in a case.
CASE_HEADLINE = {
    "registration": {"R6", "R14"},
    "classification": {"R13", "R1", "R2"},
    "projection": {"R13", "R1", "R2"},
    "graduation": {"R1", "R7", "R8", "R10"},
    "progress": {"R1", "R7", "R8"},
    "load": {"R2", "R3", "R4", "R5"},
}

CASE_RULES = {
    "load": {"R2", "R3", "R4", "R5"},
    "classification": {"R13", "R1", "R2", "R3"},
    "graduation": {"R1", "R7", "R8", "R10"},
    "progress": {"R1", "R7", "R8"},
    "registration": {"R6", "R14", "R2", "R3", "R4", "R5"},
    "projection": {"R13", "R14", "R1", "R2"},
}

# The rules that shape the consequences of an answer without deciding it. They are read by the
# analysis layer (what a block costs, what is left to graduate), never by the verdict: a
# registration question must not turn into a refusal because the student is 51 hours short of
# a degree he is not applying for today.
CONTEXT = {
    "prereq": {"R1", "R7", "R8", "R10", "R13"},
    "unlocks": {"R1", "R10"},
    "chain": {"R1", "R10"},
    "load": {"R1", "R2", "R10", "R13"},
    "probation": {"R3", "R13"},
    "graduation": {"R2", "R3"},
    "classification": {"R10", "R4"},
    "field_training": {"R10"},
    "project": {"R10", "R7"},
    "level": {"R8"},
    "general": set(),
}


# Words a student uses that the regulation prints under another name. They are added to the
# retrieval query only; the answer is still quoted from the retrieved text.
QUERY_EXPANSION = [
    (r"امتياز|ممتاز|تقدير|درجات|grade|gpa points|نقاط التقدير|letter", "النقاط التقدير النسبة المئوية للدرجة"),
    (r"رسوب|نجاح|ناجح|راسب", "النجاح الرسوب التقدير"),
]
_BIDI = re.compile(r"[\u202a-\u202e\u200e\u200f\u2066-\u2069]")


def expand_query(q: str) -> str:
    extra = [e for pat, e in QUERY_EXPANSION if re.search(pat, q, re.I)]
    # a grade-table question is matched on the table's own headings, not on filler words like "مادة"
    return " ".join(extra) if extra else q


def passage_window(text: str, terms: set, max_chars: int = 1500) -> str:
    """The lines of a retrieved page around the best match, with PDF bidi marks removed."""
    from .retriever import tokenize
    lines = [re.sub(r"\s{2,}", "  ", _BIDI.sub("", ln)).strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    if not lines:
        return ""
    score = [len(terms & set(tokenize(ln))) for ln in lines]
    best = max(range(len(lines)), key=lambda i: score[i])
    start = max(0, best - 1)
    out, total = [], 0
    for ln in lines[start:]:
        if total + len(ln) > max_chars:
            break
        out.append(ln)
        total += len(ln) + 1
    return "\n".join(out)


def find_courses(text: str) -> list:
    return [f"{a.upper()}{b}" for a, b in COURSE_RE.findall(text)]


# The course a question is about: the one it names after "register for", not simply the first
# code in it. "I passed CSB2104 and AIN3102, can I register for AIN4102?" is about AIN4102.
TARGET_PATTERNS = [
    r"(?:register|registering|enrol|enroll|sign\s+up|take|taking|study)\s+(?:for\s+|in\s+|into\s+)?"
    r"([A-Za-z]{3}\s?-?\s?\d{4})",
    r"(?:أسجل|اسجل|أسجّل|سجل|أخذ|اخد|أدر[سش]|ادر[سش])\s*(?:في\s*|ف\s*)?([A-Za-z]{3}\s?-?\s?\d{4})",
    r"(?:prerequisites?\s+of|متطلبات?\s+)([A-Za-z]{3}\s?-?\s?\d{4})",
]


def find_target_course(question: str, courses: list) -> Optional[str]:
    """The course the question is about, or the first one it names."""
    for pattern in TARGET_PATTERNS:
        m = re.search(pattern, question, re.I)
        if m:
            return m.group(1).replace(" ", "").replace("-", "").upper()
    return courses[0] if courses else None


def _first(patterns, text, cast=float):
    for p in patterns:
        m = re.search(p, text, re.I)
        if m:
            try:
                return cast(m.group(1))
            except (TypeError, ValueError):
                continue
    return None


# the facts the answer may quote back to the student, in the order they are listed
FACT_ORDER = ["cgpa", "semester_gpa", "credits_passed", "level", "registered_hours", "attendance",
              "semesters_completed", "warnings_consecutive", "warnings_total",
              "remaining_to_graduate", "passed", "failed", "stated_grades", "semester", "first_semester"]


def parse_numbers(q: str) -> dict:
    """Kept for callers that predate `stated.py`: the numbers the question itself states.

    The reading is done by `stated.parse_stated`, which handles the Arabic-Indic digits,
    the Arabic decimal separator and the grade letters; this only reshapes the result into
    the flat dict the old pipeline used.
    """
    stated = parse_stated(q)
    out = {name: item.value for name, item in stated.values.items()
           if name not in ("semester", "first_semester")}
    if stated.values.get("semester") is not None:
        out["semester"] = stated.values["semester"].value
    if stated.values.get("first_semester") is not None:
        out["first_semester"] = True
    if stated.passed:
        out["passed_courses"] = stated.passed
    return out


def detect_intent(q: str, courses: list) -> str:
    low = q.lower()
    if courses and COURSE_HOURS_RE.search(q):
        return "general"      # a fact about one course, not a question about the semester load
    for name, patterns in INTENTS:
        if any(re.search(p, low) for p in patterns):
            return name
    if courses:
        return "general"
    return "general"


@dataclass
class Answer:
    question: str
    intent: str
    verdict: str                 # answer | blocked | unknown
    text: str
    sections: dict
    citations: list = field(default_factory=list)
    trace: list = field(default_factory=list)
    hits: list = field(default_factory=list)
    run: Optional[EngineRun] = None
    facts: Optional[Facts] = None
    generated_by: str = "template"       # "model" when the LLM wrote the explanation
    generated_note: str = ""             # provider and model, or why the templates answered

    def why(self) -> str:
        return "\n".join(self.trace)


class Agent:
    def __init__(self, graph, retriever, engine: Optional[RuleEngine] = None,
                 composer: Optional[Composer] = None, lang: str = DEFAULT_LANG):
        self.graph = graph
        self.retriever = retriever
        self.engine = engine or RuleEngine(graph)
        self.composer = composer or Composer(lang)

    @property
    def lang(self) -> str:
        return self.composer.lang

    # -- graph answers ----------------------------------------------------
    def _graph_answer(self, intent: str, code: str, lang: str = "en") -> Optional[dict]:
        g = self.graph
        if not g.has(code):
            return None
        if lang == "ar":
            from . import arabic as AR
            return AR.graph_answer(intent, code, g)
        if intent == "prereq":
            pre = g.direct_prereqs(code)
            if not pre:
                text = (f"{code} {g.title(code)} has no prerequisite recorded in the regulation, so it can be "
                        f"registered on its own.")
            else:
                lines = [f"The direct prerequisites of {code} {g.title(code)} are:"]
                for p in pre:
                    tag = "documented" if p["kind"] == "documented" else "study plan only"
                    lines.append(f"- {p['code']} {p['title']} ({tag}, {p['page'] or 'no page'})")
                if g.dangling.get(code):
                    lines.append(f"- and {', '.join(g.dangling[code])}, which is printed as a prerequisite but is "
                                 f"not a course in this regulation")
                text = "\n".join(lines)
            cites = [f"{p['page']}, course {p['code']}" for p in pre if p["page"]]
            return {"text": text, "citations": cites}
        if intent == "chain":
            return {"text": "Full prerequisite chain of " + code + " down to the base courses:\n"
                            + "\n".join(g.chain_tree(code)), "citations": []}
        if intent == "unlocks":
            up = g.unlocks(code)
            if not up:
                text = f"Nothing in this regulation lists {code} as a prerequisite, so it unlocks no course."
            else:
                lines = [f"{code} {g.title(code)} is a prerequisite, directly or through a chain, of "
                         f"{len(up)} course(s):"]
                for depth, c in up:
                    lines.append(f"- {'  ' * (depth - 1)}{c} {g.title(c)} (step {depth})")
                text = "\n".join(lines)
            return {"text": text, "citations": []}
        return None

    # -- facts the question itself states ---------------------------------
    def _base_facts(self, facts: Optional[Facts]) -> Facts:
        """A per-answer copy: a value stated in one question must not leak into the next."""
        f = copy.copy(facts) if facts is not None else Facts()
        f.passed = set(f.passed or set())
        f.failed = set(f.failed or set())
        f.stated_grades = dict(f.stated_grades or {})
        f.sources = dict(f.sources or {})
        return f

    def _apply_stated(self, facts: Facts, stated: StatedFacts) -> list:
        """Let the question's own values win over the record, and record where each one came from.

        Returns the course codes the student named that this regulation does not have.
        """
        for name, item in stated.values.items():
            if name == "semester":
                facts.semester = item.value
            elif name == "first_semester":
                facts.first_semester = True
            else:
                setattr(facts, name, item.value)
            facts.sources[name] = "question"
        ignored = []
        named = set(stated.passed) | set(stated.failed) | set(stated.grades)
        if named:
            ignored = sorted(c for c in named if not self.graph.has(c))
        if stated.passed:
            # A what-if counts the courses it names and no others: the record's list is a demo,
            # and answering a hypothesis with it would be answering a different question.
            facts.passed = {c for c in stated.passed if self.graph.has(c)}
            facts.sources["passed"] = "question"
        if stated.failed:
            facts.passed -= set(stated.failed)
            facts.failed |= set(stated.failed)
            facts.sources["failed"] = "question"
        if stated.grades:
            facts.stated_grades = {c: item.value for c, item in stated.grades.items()
                                   if self.graph.has(c)}
            facts.sources["stated_grades"] = "question"
            # A stated grade that is a fail removes the course from the passed set: the question
            # says it was not passed, and the record saying otherwise is the demo record's problem.
            from .rules import grade_is_pass
            failed_here = {c for c, item in stated.grades.items()
                           if grade_is_pass(item.value) is False and self.graph.has(c)}
            passed_here = {c for c, item in stated.grades.items()
                           if grade_is_pass(item.value) is True and self.graph.has(c)}
            if failed_here:
                facts.passed -= failed_here
                facts.failed |= failed_here
                facts.sources["failed"] = "question"
            if passed_here:
                facts.passed |= passed_here
                facts.failed -= passed_here
                facts.sources["passed"] = "question"
        return ignored

    def _facts_block(self, facts: Facts, stated: StatedFacts, record_values: dict,
                     only: Optional[set] = None) -> list:
        """What the answer used, with the record's value beside every value the question replaced.

        `only` is the set of fields the rules that answered actually read, so the block lists the
        values behind this answer and not everything the record happens to hold.
        """
        items = []

        def add(field_name, value, source, record_value=None):
            item = {"field": field_name, "value": value, "source": source}
            if record_value is not None:
                item["record_value"] = record_value
            items.append(item)

        for name in ("cgpa", "semester_gpa", "credits_passed", "level", "registered_hours",
                     "attendance", "semesters_completed", "warnings_consecutive", "warnings_total",
                     "remaining_to_graduate", "hours_more", "average_grade", "target_band",
                     "field_training_done"):
            value = getattr(facts, name, None)
            if value is None or (only is not None and name not in only):
                continue
            source = facts.sources.get(name, "input")
            old = record_values.get(name)
            add(name, value, source,
                old if source == "question" and old is not None and old != value else None)
        if facts.stated_grades and (only is None or "stated_grades" in only):
            add("stated_grades", dict(facts.stated_grades), "question")
        if facts.passed and (only is None or "passed" in only):
            source = facts.sources.get("passed", "input")
            old = record_values.get("passed") or set()
            add("passed", len(facts.passed), source,
                len(old) if source == "question" and old else None)
        if facts.failed and (only is None or "failed" in only):
            add("failed", sorted(facts.failed), "question")
        if (facts.semester == "summer" or facts.sources.get("semester") == "question") \
                and (only is None or "semester" in only):
            add("semester", facts.semester, facts.sources.get("semester", "input"))
        if facts.first_semester and (only is None or "first_semester" in only):
            add("first_semester", True, facts.sources.get("first_semester", "input"))
        return items

    def _clarify(self, intent: str, facts: Facts, lang: str) -> Optional[dict]:
        """One short question, when the answer needs a value that was neither stated nor recorded.

        The question comes with the facts the engine already knows, so the student is not left
        with a bare "tell me more": the prerequisite list and its page are shown first, and the
        one missing value is asked for after it.
        """
        if intent == "classification" and facts.cgpa is None:
            return {"question": t(lang, "clarify_cgpa_semester" if facts.semester_gpa is not None
                                  else "clarify_cgpa"),
                    "lead": "", "sources": [cite_source("Art 16(3), p.14")]}
        if intent == "level" and facts.credits_passed is None and facts.level is None:
            return {"question": t(lang, "clarify_level"), "lead": "",
                    "sources": [cite_source("Art 12(1), p.10")]}
        if (facts.registration_check and facts.target_course and not facts.passed
                and not facts.stated_grades and not facts.failed
                and self.graph.has(facts.target_course)):
            pre = self.graph.direct_prereqs(facts.target_course)
            if pre:
                known = self._graph_answer("prereq", facts.target_course, lang) or {}
                return {"question": t(lang, "clarify_passed", code=facts.target_course,
                                      pre=", ".join(p["code"] for p in pre)),
                        "lead": known.get("text", ""),
                        "sources": list(known.get("citations") or []) + [cite_source("Art 9(5), p.8")]}
        return None

    def _pack(self, question: str, intent: str, sections: dict, facts: Facts,
              run: Optional[EngineRun], hits: list, composer, lang: str,
              force_template: bool = False) -> Answer:
        """Render the sections and wrap them in an Answer, for every path through this method."""
        sections.setdefault("lang", lang)
        sections.setdefault("question", question)
        sections.setdefault("intent", intent)
        # `force_template` is for the retrieval path, where the model has already written the
        # prose: rendering it again would be a second API call for the same words.
        text = Composer.render(composer, sections) if force_template else composer.render(sections)
        if sections.get("generated_by") != "model":
            sections["generated_by"] = getattr(composer, "last_path", "template")
        if not sections.get("generated_note"):
            sections["generated_note"] = (getattr(composer, "last_reason", "")
                                          or "LLM off (CSC4103_LLM is not 1)")
        return Answer(question=question, intent=intent, verdict=sections["verdict"], text=text,
                      sections=sections, citations=sections.get("sources") or [],
                      trace=sections.get("trace") or [], hits=hits, run=run, facts=facts,
                      generated_by=sections["generated_by"],
                      generated_note=sections["generated_note"])

    def _refusal(self, question: str, intent: str, verdict: str, answer: str, meaning: str,
                 next_step: str, sources: list, trace: list, facts: Facts, items: list,
                 composer, lang: str) -> Answer:
        """An answer the engine gives without running a rule: a rejected value, or a question."""
        sections = {
            "verdict": verdict, "answer": answer, "meaning": meaning, "next": next_step,
            "sources": sources, "trace": trace, "blocked": False, "relevant": [],
            "mode": "input", "facts_used": items, "fact_lines": fact_lines(items, lang),
            "analysis": None, "analysis_text": "",
            "payload": {"question": question, "verdict": verdict,
                        "language": "Arabic" if lang == "ar" else "English",
                        "record": {}, "stated": [], "rules": [], "passages": []},
        }
        return self._pack(question, intent, sections, facts, None, [], composer, lang)

    def _rejected(self, question: str, intent: str, stated: StatedFacts, facts: Facts,
                  composer, lang: str) -> Answer:
        """A value the regulation cannot hold: say what is wrong, cite the scale, compute nothing."""
        bad = stated.invalid
        reasons = [scale_sentence(lang, item.field, item.value, item.scale) for item in bad]
        answer = t(lang, "invalid_prefix") + reasons[0]
        for extra in reasons[1:]:
            answer += "\n" + extra
        sources = []
        for item in bad:
            cite = cite_source(item.source)
            if cite not in sources:
                sources.append(cite)
        trace = [("INPUT CHECK قراءة أرقام السؤال: قيمة بره مقياس اللائحة، فالفحص وقف قبل أي قاعدة."
                  if lang == "ar" else
                  "INPUT CHECK the question states a value outside the regulation's own scale, "
                  "so the check stopped before any rule ran.")]
        for item in bad:
            trace += [f"    {scale_sentence('en', item.field, item.value, item.scale)}",
                      f"    {item.source}"]
        trace.append("    " + ("مفيش تقدير ولا فحص اتحسب من القيمة دي."
                               if lang == "ar" else "no classification and no check was computed from it."))
        return self._refusal(question, intent, "invalid", answer, t(lang, "invalid_meaning"),
                             t(lang, "invalid_next"), sources, trace, facts, [], composer, lang)

    # -- the pipeline -----------------------------------------------------
    def answer(self, question: str, facts: Optional[Facts] = None,
               lang: Optional[str] = None) -> Answer:
        lang = lang or self.composer.lang
        # a per-call copy, so one request in Arabic cannot change the next request's language
        composer = self.composer if lang == self.composer.lang else copy.copy(self.composer)
        composer.lang = lang
        facts = self._base_facts(facts)
        stated = parse_stated(question)
        courses = find_courses(question)
        intent = detect_intent(question, courses)
        record_values = {name: getattr(facts, name, None) for name in
                         ("cgpa", "semester_gpa", "credits_passed", "level", "registered_hours",
                          "attendance", "semesters_completed", "warnings_consecutive",
                          "warnings_total", "remaining_to_graduate")}
        record_values["passed"] = set(facts.passed)

        # A value the regulation cannot hold is not a question to answer: it is a mistake to
        # report, with the article that sets the scale, before any rule reads it.
        if stated.invalid:
            return self._rejected(question, intent, stated, facts, composer, lang)

        ignored = self._apply_stated(facts, stated)
        target = find_target_course(question, courses)
        if target:
            facts.target_course = target
        if intent == "code":
            facts.audit = True
        if REGISTRATION_RE.search(question):
            facts.registration_check = True

        query = question
        if facts.target_course and self.graph.has(facts.target_course):
            query += " " + self.graph.title(facts.target_course)

        facts.asked = intent
        run = self.engine.run(facts)
        # the values a clarifying question is about are the ones the student typed, no others
        items = self._facts_block(facts, stated, record_values, only=set(stated.values))

        # A value the answer needs that was neither stated nor recorded: ask for it, once.
        clarify = self._clarify(intent, facts, lang)
        if clarify is None and getattr(stated, "ambiguous", None) and intent in ("general", "unknown"):
            # "تلاتة" on its own: a number was spoken but nothing said what it is. Ask.
            clarify = self._clarify("classification", facts, lang)
        if clarify:
            answer = clarify["question"]
            if clarify["lead"]:
                answer = clarify["lead"] + "\n\n" + answer
            return self._refusal(
                question, intent, "clarify", answer, t(lang, "clarify_meaning"),
                t(lang, "clarify_next"), clarify["sources"],
                [("NEEDS ONE VALUE السؤال ناقصه رقم واحد، فمش هخمّنه." if lang == "ar" else
                  "NEEDS ONE VALUE the question needs one value that was neither stated nor recorded, "
                  "and the engine does not guess it.")],
                facts, items, composer, lang)

        # No rule is attached to a general question: it falls through to retrieval and is
        # answered from the retrieved regulation text, never from the rules that happen to pass.
        # A question that names an article is a regulation question even when it also states a
        # number, so it is answered from the article, not from the rules that number triggers.
        names_article = bool(re.search(r"\barticle\s*\d+|المادة\s*\(?\s*[0-9٠-٩]+", question, re.I))
        retrieval_mode = (intent == "general" and (not stated or names_article)
                          and not facts.registration_check)
        if retrieval_mode:
            query = expand_query(query)
        hits = self.retriever.search(query, k=8 if retrieval_mode else 4)
        if retrieval_mode:
            named = [c for c in courses if self.graph.has(c)]
            if named:
                first = [h for h in hits if h.chunk.get("kind") == "course" and h.chunk.get("code") == named[0]]
                if not first:
                    first = [h for h in self.retriever.search(named[0] + " " + self.graph.title(named[0]), k=8)
                             if h.chunk.get("kind") == "course" and h.chunk.get("code") == named[0]]
                hits = first[:1] + [h for h in hits if h not in first]
            hits = hits[:4]
        graph_answer = None
        graph_code = (facts.target_course if facts.target_course and self.graph.has(facts.target_course)
                      else (courses[0] if courses else None))
        if graph_code and intent in ("prereq", "chain", "unlocks"):
            graph_answer = self._graph_answer(intent, graph_code, lang)

        relevant = RELEVANT.get(intent, set())
        headline = HEADLINE.get(intent)
        # A question that asks about a course's own structure ("what are the prerequisites of
        # AIN4102", "what does CSB1101 unlock") is a question about the regulation, not about this
        # student. R6 judges the student's record, so it may only decide the answer when he asked
        # about his own case: a registration question, or one that names courses he passed or
        # failed. Without this, a loaded record turns a request for the prerequisite list into a
        # refusal he never asked for. The graph answer is the evidence for this question, and the
        # registration analysis does not apply to it.
        structure_only = (intent in ("prereq", "chain", "unlocks")
                          and not (facts.registration_check or stated.passed or stated.failed))
        if structure_only:
            relevant = set(relevant) - {"R6"}
            headline = set(headline or ()) - {"R6"}
        if intent == "classification":
            # A classification question asks about one CGPA. The load cap only joins in when the
            # question itself states a load; otherwise the record's load would answer a question
            # nobody asked, and could turn a classification into a "blocked".
            relevant = {"R13", "R1", "R2"} | ({"R3"} if "registered_hours" in stated.values else set())
        if not relevant and not retrieval_mode and not structure_only:
            # A question with no named intent is read by the domain its numbers fall in: a stated
            # load is a load question, not every rule the demo record happens to fire.
            from .analysis import case_of
            case = case_of(facts, run, intent, self.graph)
            relevant = CASE_RULES.get(case) or {o.rule_id for o in run.outcomes}
            headline = headline or CASE_HEADLINE.get(case)
        rel_outcomes = [o for o in run.outcomes if o.rule_id in relevant]
        blocked = any(o.blocks for o in rel_outcomes)
        strong_evidence = bool(graph_answer) or any(
            o.status in ("pass", "fail", "warn") for o in rel_outcomes)
        top_is_course = bool(retrieval_mode and hits and hits[0].chunk.get("kind") == "course"
                             and hits[0].chunk.get("code") in courses)
        weak_retrieval = (not hits or hits[0].score < MIN_SCORE
                          or (hits[0].coverage < MIN_COVERAGE and not top_is_course))
        if retrieval_mode:
            strong_evidence = False

        # The values behind this answer: what the rules that answered read, plus whatever the
        # student typed, so his own numbers are always shown back to him with their source.
        used_fields = set(stated.values)
        for outcome in rel_outcomes:
            used_fields |= RULE_FIELDS.get(outcome.rule_id, set())
        items = self._facts_block(facts, stated, record_values, only=used_fields)

        sections = composer.compose(question, intent, facts, run, hits, self.graph,
                                    graph_answer=graph_answer, relevant=relevant, facts_used=items,
                                    stated=stated,
                                    analyse=not retrieval_mode and not structure_only,
                                    headline=headline)
        if ignored:
            sections["fact_lines"].append(
                ("- " + ("مقررات مالهاش وجود في اللائحة دي، فاتشالت من الفحص: " if lang == "ar"
                         else "not courses in this regulation, so they were left out of the check: ")
                 + ", ".join(ignored)))

        unknown_codes = [c for c in courses if not self.graph.has(c)]
        if unknown_codes and not strong_evidence and intent in ("prereq", "chain", "unlocks", "general"):
            code = unknown_codes[0]
            sections["verdict"] = "unknown"
            sections["answer"] = t(lang, "unknown_course", code=code, n=len(self.graph.courses))
            sections["meaning"] = t(lang, "unknown_meaning")
            sections["next"] = t(lang, "unknown_course_next")
            sections["sources"] = []
            blocked = False

        if blocked:
            sections["verdict"] = "blocked"
            # The analysis lead opens with its own refusal ("You cannot register ..."), so the
            # fixed sentence is only added when nothing has said it yet.
            if not sections.get("analysis_text"):
                sections["answer"] = (t(lang, "blocked_prefix") + sections["answer"]).strip()
                sections["answer_lead"] = (t(lang, "blocked_prefix")
                                           + sections["answer_lead"]).strip()
        elif not strong_evidence and weak_retrieval:
            sections["verdict"] = "unknown"
            sections["answer"] = t(lang, "unknown_answer")
            sections["meaning"] = t(lang, "unknown_meaning")
            sections["next"] = t(lang, "unknown_next")
            sections["sources"] = []

        llm_client = getattr(composer, "client", None) if retrieval_mode else None
        llm_note = None
        # The model may rephrase an answer. It may not rephrase a refusal, and it may not
        # turn "not in the regulation" into an answer: the verdict the student sees is the
        # engine's, in both directions.
        if (llm_client is not None and sections["verdict"] != "unknown"
                and hits and hits[0].score >= MIN_SCORE and not unknown_codes):
            from .llm import phrase_from_passages
            sent = []
            for h in hits[:4]:
                c = h.chunk
                if c["kind"] == "article":
                    txt = f"{c.get('text_ar', '')}\n{c.get('text_en', '')}"
                elif c["kind"] == "course":
                    txt = c["text"]
                else:
                    txt = passage_window(c["text"], set(tokenize_q(query)), 1800)
                sent.append({"citation": h.citation(), "text": txt[:1800], "hit": h,
                             "cite_short": ("ص." if lang == "ar" else "p.") + str(c.get("page"))})
            status, phrased, reason, quotes = phrase_from_passages(
                llm_client, question, sent, "Arabic (Egyptian colloquial, plain)" if lang == "ar" else "English")
            llm_note = (status, phrased, reason, sent, quotes)
            note = f"{llm_client.name}: {status}, {reason}"
            if status == "not_in_regulation":
                # The engine matched these passages above its own threshold, so its answer stands.
                # The model's refusal is recorded in the trace, it does not overwrite the verdict.
                note += " (the engine's answer stands)"
            sections["generated_note"] = note
        if retrieval_mode and sections["verdict"] != "unknown" and hits:
            top = hits[0]
            c = top.chunk
            if c["kind"] == "page":
                terms = set(tokenize_q(query))
                body = passage_window(c["text"], terms)
                note = ("النص ده مستخرج من ملف الـPDF وممكن حروفه تتكسر؛ الصفحة المطبوعة في لوحة الدليل هي الأصل."
                        if lang == "ar" else "Extracted from the PDF; the printed page is the original.")
                quote = f"من ص.{c['page']}:\n{body}\n\n{note}"
            else:
                from .explain import quote_chunk
                quote = quote_chunk(top, lang, self.graph)
            intro = ("مفيش قاعدة في المحرك بتخص السؤال ده، فالإجابة من أقرب نص مسترجع من اللائحة:"
                     if lang == "ar" else "No rule applies to this question, so this is answered from the closest retrieved passage:")
            sections["answer"] = intro + "\n" + quote
            sections["meaning"] = ("ده نص من اللائحة مش حكم من قاعدة؛ راجع الصفحة المذكورة للتأكد."
                                   if lang == "ar" else "This is regulation text, not a rule verdict; check the cited page.")
            sections["next"] = ("- لو محتاج حكم على حالتك، اسأل بصيغة فيها المقرر أو الأرقام."
                                if lang == "ar" else "- For a verdict on your case, include the course or the numbers.")
            sections["sources"] = source_list([top])
            sections["verdict"] = "answer"
            sections["mode"] = "retrieval"
            sections["trace"] = [
                ("RETRIEVAL استرجاع: مفيش قاعدة اتطبقت على السؤال، والإجابة من أعلى مقطع مسترجع من اللائحة (مش من قاعدة)."
                 if lang == "ar" else "RETRIEVAL no rule applied; the answer is the top retrieved passage."),
                f"    أعلى مقطع: ص.{c['page']} · نوع {c['kind']} · BM25 {top.score} · تغطية {top.coverage}",
                f"    الاستعلام بعد التوسيع: {query}",
            ] + [f"    مقطع {i}: ص.{h.chunk.get('page')} · BM25 {h.score}" for i, h in enumerate(hits[1:], 2)]
            sections["relevant"] = []
            if llm_note and llm_note[0] == "ok":
                sections["answer"] = llm_note[1]
                sections["sources"] = source_list([s_["hit"] for s_ in llm_note[3]])
                sections["generated_by"] = "model"
            if llm_note:
                sections["trace"] += [
                    f"    الموديل ({llm_client.name}): {llm_note[0]} · {llm_note[2]}",
                    "    المقاطع اللي اتبعتت للموديل (دي الدليل الوحيد):"]
                sections["trace"] += [f"      [{i}] {s_['citation']}" for i, s_ in enumerate(llm_note[3], 1)]
                if llm_note[4]:
                    sections["trace"].append("    اقتباسات الموديل بعد التحقق إنها موجودة حرفيًا في المقاطع:")
                    sections["trace"] += [f"      [{n}] «{q}»" for n, q in llm_note[4]]
        elif retrieval_mode:
            sections["mode"] = "retrieval"
            sections["trace"] = [f"RETRIEVAL استرجاع: مفيش قاعدة اتطبقت، ومفيش مقطع فوق حد الثقة (BM25 ≥ {MIN_SCORE} وتغطية ≥ {MIN_COVERAGE}) فالسؤال ده مش في اللائحة."]
            if llm_note and llm_note[0] == "not_in_regulation":
                sections["trace"] = ["RETRIEVAL استرجاع: مفيش قاعدة اتطبقت، والموديل اترفض يجاوب من المقاطع فالسؤال ده مش في اللائحة.",
                                     f"    الموديل ({llm_client.name}): {llm_note[0]} · {llm_note[2]}",
                                     "    المقاطع اللي اتبعتت للموديل:"] + [
                    f"      [{i}] {s_['citation']}" for i, s_ in enumerate(llm_note[3], 1)]
        return self._pack(question, intent, sections, facts, run, hits, composer, lang,
                          force_template=bool(llm_note))


def build_agent(use_embeddings: bool = False, lang: str = DEFAULT_LANG,
                composer: Optional[Composer] = None) -> Agent:
    from .corpus import load_graph
    from .explain import LLMComposer
    from .retriever import build_retriever
    if composer is None:
        config = LLMConfig.from_env()
        if config.enabled:
            # The registry decides who analyses, who writes and who reviews. Each role falls back
            # inside itself, and when no model of a role can be called the engine's own text answers
            # that role - so a missing key, a dead endpoint or a bad reply never costs an answer.
            from .models import Registry, RoleRouter
            router = RoleRouter(Registry.load())
            composer = (LLMComposer(lang=lang, config=config, router=router)
                        if router.available("explain") else Composer(lang))
        else:
            composer = Composer(lang)
    return Agent(load_graph(), build_retriever(use_embeddings=use_embeddings),
                 composer=composer, lang=lang)
