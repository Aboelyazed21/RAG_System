"""The analysis layer: several rules reasoned over together, every number computed here.

A single rule answers a single question ("is this prerequisite passed?"). A student
who asks whether he can register a course needs more than that: which rule actually
holds him out, what the other rules do to the same semester, what passing the
missing course would open, what it costs him on the graduation clock, and what he
should do first. That reasoning is arithmetic over the regulation's own tables plus
the course graph, so it is computed here and never written by a model.

What this module may and may not do:

  * it reads the numbers the engine already uses (`rules.TOTAL_CREDITS`,
    `rules.CLASSIFICATION`, `rules.GRADE_POINTS`, `rules.LOAD_BANDS`) and the facts
    and outcomes of the run, so an analysis figure can never drift from the rule
    that states the same figure;
  * it never decides the verdict: `agent.py` still decides blocked / answer /
    unknown / invalid / clarify from the rule outcomes, and this layer only explains
    what the rules mean together;
  * it names the article and the page on every line it writes, in the shape
    `explain.cite_source` turns into a Sources entry;
  * it says which value it had to assume and how the answer would change without
    it, instead of picking one.

The four things a finding can be:

    interaction   how the rules that fired bear on each other, and which one binds
    chain         what is blocked, what else the same gap blocks, what passing it opens
    numbers       the arithmetic, with the terms written out
    unknown       a value the conclusion depends on and nobody gave
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from math import ceil
from typing import Optional

from .graph import first_page
from .rules import (CLASSIFICATION, CLASSIFICATION_ARTICLE, CLASSIFICATION_PAGE,
                    FIELD_TRAINING_CREDITS, GRADE_ARTICLE, GRADE_PAGE, GRADE_POINTS, GRAD_CGPA,
                    MIN_LOAD, MIN_SEMESTERS, PROBATION_LOAD, PROJECT_CREDITS, SUMMER_MAX,
                    TOTAL_CREDITS, classification_for, load_cap_for)

ART_LOAD = "Art 8(1), p.8"
ART_SUMMER = "Art 8(2), p.8"
ART_PREREQ = "Art 9(5), p.8"
ART_CHANGE = "Art 10(1), p.9"
ART_WITHDRAW = "Art 10(2), p.9"
ART_ATTENDANCE = "Art 11(1), p.9"
ART_LEVEL = "Art 12(1), p.10"
ART_FIELD = "Art 13(3), p.10"
ART_PROJECT = "Art 13(7), p.10"
ART_PROJECT_SEM = "Art 13(8), p.10"
ART_GRADE = f"Art {GRADE_ARTICLE}, p.{GRADE_PAGE}"
ART_BAND = f"Art {CLASSIFICATION_ARTICLE}, p.{CLASSIFICATION_PAGE}"
ART_PROBATION = "Art 16(5), p.14"
ART_GRAD = "Art 17(1), p.16"
ART_GRAD_SEM = "Art 17(3), p.16"
ART_DISMISS = "Art 21(1), p.18"

MAX_POINTS = max(GRADE_POINTS.values())        # 4.00, the top of the printed table


_AR_CITE = re.compile(r"Art\s+([\w().-]+),\s*p\.(\d+)")


def _ar(text: str) -> str:
    """A citation inside an Arabic sentence reads Arabic: 'Art 9(5), p.8' -> 'المادة 9(5)، ص.8'.

    The identifiers themselves do not change, so the sources list stays identical in both
    languages and a reader can compare an Arabic answer with the English one.
    """
    return _AR_CITE.sub(lambda m: f"المادة {m.group(1)}، ص.{m.group(2)}", str(text or ""))


def _ar_pl(n, one: str, two: str, many: str) -> str:
    n = int(n)
    return one if n == 1 else (two if n == 2 else f"{n} {many}")


def _pl(n, one: str, many: str = "") -> str:
    """`1 hour` / `3 hours`: a count and its word, so the prose does not read like a form."""
    return f"{n} {one if int(n) == 1 else (many or one + 's')}"


def _n(value, digits: int = 2) -> str:
    """A number the way the answer prints it: two decimals for points, whole for hours."""
    if value is None:
        return "-"
    if isinstance(value, float) and abs(value - round(value)) < 1e-9 and digits == 0:
        return str(int(round(value)))
    return f"{value:.{digits}f}"


@dataclass
class Finding:
    """One piece of reasoning, in both languages, with the sources it rests on."""
    key: str
    title: tuple                 # (English, Arabic)
    lines: list = field(default_factory=list)     # [(English, Arabic), ...]
    cites: list = field(default_factory=list)
    rules: list = field(default_factory=list)

    def add(self, en: str, ar: str, cite: str = "") -> "Finding":
        self.lines.append((en, _ar(ar)))
        if cite and cite not in self.cites:
            self.cites.append(cite)
        return self


@dataclass
class Step:
    """One ordered action: what to do, the article behind it, and the rule it closes."""
    text: tuple                  # (English, Arabic)
    cite: str = ""
    rule: str = ""


@dataclass
class Analysis:
    case: str
    # (English, Arabic) one or two sentences; None means "not decided yet", ("", "") means the
    # rule's own sentence already opens the answer and a lead would only repeat it.
    lead: Optional[tuple] = None
    findings: list = field(default_factory=list)
    plan: list = field(default_factory=list)
    unknowns: list = field(default_factory=list)  # [(English, Arabic, cite)]
    numbers: dict = field(default_factory=dict)

    # -- building ---------------------------------------------------------
    def add(self, key: str, title_en: str, title_ar: str, rules: Optional[list] = None) -> Finding:
        found = Finding(key, (title_en, title_ar), rules=list(rules or []))
        self.findings.append(found)
        return found

    def step(self, en: str, ar: str, cite: str = "", rule: str = "") -> None:
        self.plan.append(Step((en, _ar(ar)), cite, rule))

    def unknown(self, en: str, ar: str, cite: str = "") -> None:
        self.unknowns.append((en, _ar(ar), cite))

    # -- reading it back --------------------------------------------------
    @property
    def empty(self) -> bool:
        return not (self.findings or self.plan or self.unknowns)

    def cites(self) -> list:
        out = []
        for f in self.findings:
            for c in f.cites:
                if c not in out:
                    out.append(c)
        for s in self.plan:
            if s.cite and s.cite not in out:
                out.append(s.cite)
        for _, _, c in self.unknowns:
            if c and c not in out:
                out.append(c)
        return out

    def _lang(self, pair, lang: str) -> str:
        if not pair:
            return ""
        # `_ar` is idempotent: a citation that is already Arabic is left alone
        return _ar(pair[1]) if lang == "ar" else pair[0]

    def render(self, lang: str = "en") -> str:
        """The block as the answer prints it: numbered findings, then what is still missing."""
        if self.empty:
            return ""
        out = []
        for i, f in enumerate(self.findings, 1):
            title = self._lang(f.title, lang)
            out.append(f"{i}. {title}")
            for line in f.lines:
                out.append(f"- {self._lang(line, lang)}")
            out.append("")
        if self.unknowns:
            head = "ما ينقصني منك" if lang == "ar" else "What this depends on"
            out.append(f"{len(self.findings) + 1}. {head}")
            for en, ar, _cite in self.unknowns:
                out.append(f"- {ar if lang == 'ar' else en}")
            out.append("")
        return "\n".join(out).strip()

    def to_dict(self, lang: str = "en") -> dict:
        """The structured form the API and the WHY page read. Prose in the answer's language."""
        return {
            "case": self.case,
            "lead": self._lang(self.lead, lang),
            "findings": [{"key": f.key, "title": self._lang(f.title, lang),
                          "lines": [self._lang(line, lang) for line in f.lines],
                          "cites": list(f.cites), "rules": list(f.rules)}
                         for f in self.findings],
            "plan": [{"text": self._lang(s.text, lang), "cite": s.cite, "rule": s.rule}
                     for s in self.plan],
            "unknowns": [{"text": ar if lang == "ar" else en, "cite": c}
                         for en, ar, c in self.unknowns],
            "numbers": dict(self.numbers),
        }

    def payload_text(self, lang: str = "en") -> str:
        """The analysis as the phrasing brief shows it: facts the model may repeat, not rewrite."""
        lines = [f"ANALYSIS CASE: {self.case}"]
        for i, f in enumerate(self.findings, 1):
            lines.append(f"- {self._lang(f.title, lang)}")
            for line in f.lines:
                lines.append(f"    {self._lang(line, lang)}")
        if self.plan:
            lines.append("- PLAN (fixed order, fixed citations):")
            for s in self.plan:
                lines.append(f"    {self._lang(s.text, lang)}")
        if self.unknowns:
            lines.append("- DEPENDS ON A VALUE NOT GIVEN:")
            for en, ar, _ in self.unknowns:
                lines.append(f"    {ar if lang == 'ar' else en}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# the arithmetic: the regulation's own tables, applied to the student's numbers
# ---------------------------------------------------------------------------
def project_cgpa(cgpa: float, graded_hours: int, new_hours: int, average: float) -> dict:
    """The CGPA after `new_hours` more hours at `average` points, with the terms written out."""
    base = float(cgpa) * int(graded_hours)
    gained = float(average) * int(new_hours)
    total = int(graded_hours) + int(new_hours)
    value = (base + gained) / total if total else float(cgpa)
    return {"cgpa": round(value, 4), "base_points": base, "gained_points": gained,
            "total_hours": total, "terms": f"({_n(cgpa)} x {graded_hours} + {_n(average)} x "
                                           f"{new_hours}) / {total} = {_n(value)}"}


def needed_average(cgpa: float, graded_hours: int, new_hours: int, target: float) -> dict:
    """The average the next `new_hours` need for `target`, and whether the scale can reach it."""
    total = int(graded_hours) + int(new_hours)
    need = (float(target) * total - float(cgpa) * int(graded_hours)) / int(new_hours)
    reachable = need <= MAX_POINTS
    out = {"average": round(need, 4), "reachable": reachable,
           "terms": f"({_n(target)} x {total} - {_n(cgpa)} x {graded_hours}) / {new_hours} "
                    f"= {_n(need)}"}
    if not reachable:
        # the fewest hours that reach the target even at the top of the table
        if target > cgpa:
            out["min_hours"] = ceil(int(graded_hours) * (target - float(cgpa)) / (MAX_POINTS - target))
        else:
            out["min_hours"] = 0
    return out


def next_band(cgpa: float) -> Optional[dict]:
    """The classification band above the one this CGPA sits in, or None at the top."""
    for i, (low, high, name_ar, name_en) in enumerate(CLASSIFICATION):
        if float(cgpa) >= low and (high is None or float(cgpa) < high):
            if i == 0:
                return None
            low2 = CLASSIFICATION[i - 1][0]
            return {"low": low2, "name_ar": CLASSIFICATION[i - 1][2],
                    "name_en": CLASSIFICATION[i - 1][3]}
    return None


def band_of(cgpa: float) -> Optional[dict]:
    return classification_for(cgpa)


def semesters_needed(remaining: int, cap: int) -> int:
    return int(ceil(remaining / cap)) if remaining and cap else 0


def _credits(graph, code: str) -> int:
    return int(graph.credits(code) or 0)


def registration_order(graph, passed: set, target: str) -> list:
    """The courses to take, in the order the graph allows, to reach `target`.

    Each layer holds the courses whose prerequisites are all passed or in an earlier
    layer. It is the plan a student needs, computed from the graph rather than guessed,
    and it is empty when the target is already reachable.
    """
    # The course being asked about is never "already passed": it is the one the plan ends with.
    known = set(passed or set()) - {target}
    need = {target} if graph.has(target) else set()
    stack = list(graph.pred[target]) if graph.has(target) else []
    while stack:
        code = stack.pop()
        if code in known or not graph.has(code):
            continue
        need.add(code)
        stack.extend(graph.pred[code])
    layers: list[list[str]] = []
    done = set(known)
    while need:
        layer = sorted(c for c in need if all(p in done or not graph.has(p) for p in graph.pred[c]))
        if not layer:                      # a cycle the data should not have: stop, do not loop
            layers.append(sorted(need))
            break
        layers.append(layer)
        done |= set(layer)
        need -= set(layer)
    return layers


# ---------------------------------------------------------------------------
# the builder
# ---------------------------------------------------------------------------
def case_of(facts, run, intent: str, graph=None) -> str:
    """Which kind of analysis this question gets.

    The question decides, not whichever rule happened to fire: the demo record carries a load, so
    a classification question would otherwise be answered as a load question.
    """
    by_id = {o.rule_id: o for o in (run.outcomes if run is not None else [])}
    projection = bool(facts.hours_more is not None or facts.average_grade is not None
                      or facts.target_band is not None)
    registration = bool(facts.target_course
                        and (graph is None or graph.has(facts.target_course))
                        and (facts.registration_check or intent in ("prereq", "chain", "unlocks")
                             or by_id.get("R6") is not None))
    if projection:
        return "projection"
    if registration:
        return "registration"
    # A load the question itself stated is a load question even when the CGPA is what it names:
    # "can I register 15 hours with a CGPA of 1.99" asks about the 15 hours. The demo record's
    # 18 hours are not: they are not a reason to answer a classification question with a cap.
    if (intent == "load" or facts.sources.get("registered_hours") == "question") \
            and (by_id.get("R3") or by_id.get("R5")):
        return "load"
    if intent == "classification" or (intent == "probation" and facts.cgpa is not None):
        return "classification"
    if intent == "graduation":
        return "graduation"
    if intent in ("field_training", "project", "level"):
        return "progress"
    if intent == "general":
        stated = {k for k, where in (facts.sources or {}).items() if where == "question"}
        if stated & {"cgpa", "semester_gpa"} and by_id.get("R13") is not None:
            return "classification"
        if stated & {"credits_passed", "semesters_completed", "field_training_done"} \
                and by_id.get("R10") is not None:
            return "graduation"
    return "general"


def build_analysis(facts, run, graph, intent: str, stated=None,
                   lang: str = "en") -> Optional[Analysis]:
    """The whole analysis for one answer, or None when there is nothing to reason over."""
    if run is None:
        return None
    by_id = {o.rule_id: o for o in run.outcomes}
    if not by_id:
        return None

    a = Analysis(case="general")
    remaining = (TOTAL_CREDITS - facts.credits_passed) if facts.credits_passed is not None else None
    cap_info = load_cap_for(facts.cgpa) if facts.cgpa is not None else None
    derived = run.facts_derived.get("load_cap") or {}
    cap = derived.get("value") if derived else (cap_info or {}).get("cap")
    cap_rule = derived.get("rule") if derived else None
    probation = bool(facts.cgpa is not None and facts.cgpa < GRAD_CGPA and not facts.first_semester)

    a.numbers.update({
        "remaining_hours": remaining,
        "load_cap": cap,
        "cap_rule": cap_rule,
        "credits_passed": facts.credits_passed,
        "cgpa": facts.cgpa,
        "registered_hours": facts.registered_hours,
    })

    a.case = case_of(facts, run, intent, graph)
    if a.case == "projection":
        _projection(a, facts, by_id, remaining, cap)
    elif a.case == "registration":
        _registration(a, facts, graph, by_id, remaining, cap, cap_rule, probation)
    elif a.case == "classification":
        _classification(a, facts, by_id, remaining, cap)
    elif a.case == "graduation":
        _graduation(a, facts, graph, by_id, remaining, cap)
    elif a.case == "progress":
        _progress(a, facts, graph, by_id, remaining, cap, intent)
    elif a.case == "load":
        _load(a, facts, by_id, remaining, cap, cap_rule, probation)
    else:
        _general(a, facts, by_id, remaining, cap)

    # A case that computed nothing worth reading is no analysis: the answer keeps its own shape.
    if a.empty:
        return None
    _lead(a, facts, graph, by_id)
    return a


# -- registration: one rule holds the course out, the others shape the semester ----------
def _registration(a: Analysis, facts, graph, by_id: dict, remaining, cap, cap_rule, probation) -> None:
    target = facts.target_course
    title = graph.title(target)
    title_ar = (graph.courses[target].title_ar or title) if graph.has(target) else title
    r6 = by_id.get("R6")
    missing = [p for p in graph.direct_prereqs(target) if p["code"] not in set(facts.passed or set())]
    if r6 is not None and not r6.blocks:
        missing = []

    inter = a.add("interaction", "How the rules interact", "إزاي القواعد بتشتغل مع بعض",
                  rules=["R6"] + (["R3"] if cap else []) + (["R2"] if probation else []))
    if missing:
        names = ", ".join(f"{m['code']} {m['title']}" for m in missing)
        names_ar = ", ".join(
            f"{m['code']} {(graph.courses[m['code']].title_ar or m['title']) if graph.has(m['code']) else m['title']}"
            for m in missing)
        inter.add(f"R6 is the rule that holds {target} out: {names} is not passed "
                  f"({ART_PREREQ}). No other rule can change that this semester, because a "
                  f"prerequisite is a condition on the course itself.",
                  f"القاعدة اللي بتمنع {target} هي R6: {names_ar} لسه متعدّاش ({ART_PREREQ}). مفيش "
                  f"قاعدة تانية تقدر تغيّر ده الفصل، لأن المتطلب السابق شرط على المقرر نفسه.",
                  ART_PREREQ)
    else:
        inter.add(f"R6 finds every prerequisite of {target} passed, so the course itself is open "
                  f"({ART_PREREQ}); what is left to check is the semester around it.",
                  f"R6 لقى كل متطلبات {target} متعدّية، فالمقرر نفسه مفتوح ({ART_PREREQ})؛ اللي فاضل "
                  f"هو الفصل اللي حواليه.",
                  ART_PREREQ)
    if cap:
        who_en = ("R2 cut it to the minimum load because the CGPA is below 2.00 (Art 16(5), p.14)"
                  if cap_rule == "R2" else f"the CGPA band sets it ({ART_LOAD})")
        who_ar = ("R2 قصّتها للحد الأدنى لأن الـCGPA أقل من 2.00 (المادة 16(5)، ص.14)"
                  if cap_rule == "R2" else f"شريحة الـCGPA هي اللي بتحددها ({ART_LOAD})")
        inter.add(f"The load cap for this semester is {cap} hours: {who_en}. It limits what you can add "
                  f"beside the retake; it is not what blocks {target}.",
                  f"الحد الأقصى للساعات الفصل ده {cap} ساعة: {who_ar}. بيحدد إيه اللي تقدر تضيفه جانب "
                  f"الإعادة، ومش هو اللي بيمنع {target}.",
                  ART_PROBATION if cap_rule == "R2" else ART_LOAD)
    if remaining is not None:
        inter.add(f"The graduation requirement is a separate clock: {facts.credits_passed} of "
                  f"{TOTAL_CREDITS} hours passed, {remaining} left ({ART_GRAD}). A prerequisite "
                  f"blocked now is a semester added later, so the two rules meet on the calendar, "
                  f"not on this course.",
                  f"شرط التخرج ساعة تانية لوحده: عدّيت {facts.credits_passed} من {TOTAL_CREDITS} ساعة، "
                  f"وفاضل {remaining} ({ART_GRAD}). المتطلب اللي بيتأجل الفصل ده بيأخر فصل كامل بعدين، "
                  f"فالقاعدتين بيتقابلوا في الجدول الزمني مش في المقرر.",
                  ART_GRAD)

    # -- the chain: what else the same gap blocks, what passing it opens ----------------
    if missing:
        chain = a.add("chain", "What this blocks, and what it opens",
                      "بيعطّل إيه، وبيفتح إيه", rules=["R6"])
        for m in missing:
            unlocked = [c for _d, c in graph.unlocks(m["code"])]
            others = [c for c in unlocked if c != target]
            gate = graph.direct_prereqs(m["code"])
            gate_missing = [p["code"] for p in gate if p["code"] not in set(facts.passed or set())]
            if gate_missing:
                chain.add(f"{m['code']} {m['title']} is not open either: it needs "
                          f"{', '.join(gate_missing)} first ({ART_PREREQ}).",
                          f"{m['code']} {(graph.courses[m['code']].title_ar or m['title']) if graph.has(m['code']) else m['title']} كمان مش مفتوح: محتاج "
                          f"{', '.join(gate_missing)} الأول ({ART_PREREQ}).", ART_PREREQ)
            if unlocked:
                chain.add(f"Passing {m['code']} opens {_pl(len(unlocked), 'course')} in the graph: "
                          f"{m['code']} is a prerequisite, directly or through a chain, of "
                          f"{', '.join(unlocked[:6])}{'...' if len(unlocked) > 6 else ''}. "
                          f"Leaving it unpassed keeps {_pl(len(others), 'other course')} shut beside "
                          f"{target} ({ART_PREREQ}).",
                          f"عدّي {m['code']} بيفتح {_ar_pl(len(unlocked), 'مقرر واحد', 'مقررين', 'مقرر')} في "
                          f"الجراف: {m['code']} متطلب سابق، مباشرة أو بسلسلة، لـ{', '.join(unlocked[:6])}"
                          f"{'...' if len(unlocked) > 6 else ''}. ولو فضل متعدّاش، بيفضل "
                          f"{_ar_pl(len(others), 'مقرر واحد', 'مقررين', 'مقرر')} تاني مقفول جانب "
                          f"{target} ({ART_PREREQ}).",
                          ART_PREREQ)
            shown_page = graph.courses[m["code"]].page or first_page(m["page"])
            if shown_page:
                chain.cites.append(f"p.{shown_page}, course {m['code']}")
        opens = graph.unlocks(target)
        if opens:
            chain.add(f"{target} itself is a prerequisite of {_pl(len(opens), 'course')}: "
                      f"{', '.join(c for _d, c in opens[:6])}.",
                      f"{target} نفسه متطلب سابق لـ{len(opens)} مقرر: "
                      f"{', '.join(c for _d, c in opens[:6])}.",
                      f"p.{graph.courses[target].page}, course {target}"
                      if graph.courses[target].page else "")
        else:
            chain.add(f"{target} is the last course of its chain in this regulation: nothing lists "
                      f"it as a prerequisite, so it opens no further course.",
                      f"{target} آخر مقرر في سلسلته في اللائحة دي: مفيش مقرر بيذكره كمتطلب سابق، "
                      f"فهو مش بيفتح مقرر بعده.",
                      f"p.{graph.courses[target].page}, course {target}"
                      if graph.courses[target].page else "")

    # -- the arithmetic: the credits the plan moves, and the thresholds it crosses ------
    if missing and facts.credits_passed is not None:
        layers = registration_order(graph, set(facts.passed or set()), target)
        add_hours = sum(_credits(graph, c) for layer in layers for c in layer)
        after = facts.credits_passed + add_hours
        nums = a.add("numbers", "The numbers", "الأرقام", rules=["R6", "R10"])
        a.numbers.update({"plan_layers": layers, "plan_credits": add_hours,
                          "credits_after": after, "semesters_added": len(layers)})
        nums.add(f"The graph puts {_pl(len(layers), 'layer')} between you and {target}: "
                  f"{' then '.join(', '.join(layer) for layer in layers)}. That is {add_hours} "
                  f"credit hours, so {facts.credits_passed} becomes {after} of {TOTAL_CREDITS}.",
                  f"الجراف بيحط {_ar_pl(len(layers), 'مرحلة واحدة', 'مرحلتين', 'مراحل')} بينك وبين {target}: "
                  f"{' ثم '.join(', '.join(layer) for layer in layers)}. ده {add_hours} ساعة معتمدة، "
                  f"فـ{facts.credits_passed} تبقى {after} من {TOTAL_CREDITS}.",
                  ART_GRAD)
        for threshold, cite, name_en, name_ar in (
                (FIELD_TRAINING_CREDITS, ART_FIELD, "field training", "التدريب الميداني"),
                (PROJECT_CREDITS, ART_PROJECT, "the graduation project", "مشروع التخرج")):
            if facts.credits_passed < threshold <= after:
                nums.add(f"The same {add_hours} hours also cross the {threshold} the {name_en} needs, "
                         f"so this chain is what stands between you and it ({cite}).",
                         f"نفس الـ{add_hours} ساعة بتعدّي كمان حد {threshold} اللي بيحتاجه "
                         f"{name_ar}، فالسلسلة دي هي اللي واقفة بينك وبينه ({cite}).",
                         cite)
        if after >= PROJECT_CREDITS and facts.credits_passed < PROJECT_CREDITS:
            nums.add(f"At {after} hours you would be at level 4, the level the project is registered "
                     f"in ({ART_LEVEL}, {ART_PROJECT}).",
                     f"عند {after} ساعة تبقى في المستوى الرابع، وهو المستوى اللي بيتسجل فيه المشروع "
                     f"({ART_LEVEL}، {ART_PROJECT}).",
                     ART_PROJECT)
        a.unknown(f"I counted {facts.credits_passed} passed hours and added only the courses this "
                  f"chain names, each at the credit hours the course table prints. If you pass other "
                  f"courses in between, the chain finishes sooner.",
                  f"حسبت {facts.credits_passed} ساعة متعدّية وضفت بس المقررات اللي السلسلة دي بتسميها، "
                  f"كل واحد بساعاته من جدول المقررات. لو عدّيت مقررات تانية في النص، السلسلة بتخلص "
                  f"أسرع.", ART_GRAD)

    # -- the plan, in the order the graph forces ---------------------------------------
    if missing:
        layers = [layer for layer in registration_order(graph, set(facts.passed or set()), target)
                  if layer != [target]]
        for layer_no, layer in enumerate(layers, 1):
            codes = ", ".join(layer)
            hours = sum(_credits(graph, c) for c in layer)
            when_en = ("in the next regular semester" if layer_no == 1
                       else f"in the semester after {', '.join(layers[layer_no - 2])} is passed")
            when_ar = ("في أقرب فصل عادي" if layer_no == 1
                       else f"في الفصل اللي بعد ما {', '.join(layers[layer_no - 2])} يتعدّى")
            a.step(f"Register {codes} ({hours} h) {when_en}: a course cannot be taken before its "
                   f"prerequisites are passed ({ART_PREREQ}).",
                   f"سجّل {codes} ({hours} ساعة) {when_ar}: المقرر مينفعش يتاخد قبل ما متطلباته "
                   f"السابقة تتعدّى ({ART_PREREQ}).", ART_PREREQ, "R6")
        last = ", ".join(layers[-1]) if layers else ""
        a.step(f"Then register {target} {title} the semester after {last or 'the prerequisite'} is "
               f"passed ({ART_PREREQ}).",
               f"بعدها سجّل {target} {title_ar} في الفصل اللي بعد ما {last or 'المتطلب'} يتعدّى "
               f"({ART_PREREQ}).", ART_PREREQ, "R6")
    if cap:
        a.step(f"Keep the semester inside {cap} credit hours"
               + (f", the cap Article 16(5) sets while you are under probation." if cap_rule == "R2"
                  else f" ({ART_LOAD})."),
               f"خلّي الفصل في حدود {cap} ساعة معتمدة"
               + (f"، الحد اللي بتحدده المادة 16(5) وانت تحت الملاحظة." if cap_rule == "R2"
                  else f" ({ART_LOAD})."),
               ART_PROBATION if cap_rule == "R2" else ART_LOAD, "R3" if cap_rule != "R2" else "R2")
    if facts.credits_passed is not None:
        if facts.credits_passed < FIELD_TRAINING_CREDITS:
            a.step(f"Field training opens at {FIELD_TRAINING_CREDITS} passed hours, so count your "
                   f"hours before applying ({ART_FIELD}).",
                   f"التدريب الميداني بيفتح عند {FIELD_TRAINING_CREDITS} ساعة متعدّية، فعدّ ساعاتك "
                   f"قبل ما تقدم ({ART_FIELD}).", ART_FIELD, "R7")
        if facts.credits_passed < PROJECT_CREDITS:
            a.step(f"The graduation project needs level 4 and {PROJECT_CREDITS} passed hours, and it "
                   f"is registered in autumn or spring only ({ART_PROJECT}, {ART_PROJECT_SEM}).",
                   f"مشروع التخرج محتاج المستوى الرابع و{PROJECT_CREDITS} ساعة متعدّية، وبيتسجل في "
                   f"الخريف أو الربيع بس ({ART_PROJECT}، {ART_PROJECT_SEM}).", ART_PROJECT, "R8")
    if facts.semesters_completed is not None and facts.semesters_completed < MIN_SEMESTERS:
        a.step(f"You also need {MIN_SEMESTERS} regular semesters and have {facts.semesters_completed} "
               f"({ART_GRAD_SEM}), so the calendar, not the hours, sets your earliest graduation.",
               f"محتاج كمان {MIN_SEMESTERS} فصول نظامية وعندك {facts.semesters_completed} "
               f"({ART_GRAD_SEM})، فالجدول هو اللي بيحدد أقرب تخرج مش الساعات.", ART_GRAD_SEM, "R10")


# -- the projection: what a hypothetical does to the CGPA and to the rules ---------------
def _projection(a: Analysis, facts, by_id: dict, remaining, cap) -> None:
    cgpa = facts.cgpa
    if cgpa is None:
        return
    hours = facts.hours_more
    letter = (facts.average_grade or "").strip().upper()
    points = GRADE_POINTS.get(letter)
    graded = facts.credits_passed

    inter = a.add("interaction", "How the rules interact", "إزاي القواعد بتشتغل مع بعض",
                  rules=["R13", "R2", "R3"])
    band_now = band_of(cgpa)
    if band_now:
        inter.add(f"The classification is read from the CGPA by the table on p.14, and the same CGPA "
                  f"line decides three other things: the warning and probation line at {_n(GRAD_CGPA)} "
                  f"({ART_PROBATION}), the load cap band ({ART_LOAD}) and the graduation minimum "
                  f"({ART_GRAD}). A change of a tenth of a point can move one of them and not the "
                  f"others, because the tables do not break at the same numbers.",
                  f"التقدير بيتقرأ من الـCGPA على جدول ص.14، ونفس رقم الـCGPA بيحدد تلات حاجات تانية: "
                  f"حد الإنذار والملاحظة عند {_n(GRAD_CGPA)} ({ART_PROBATION})، وشريحة الحد الأقصى "
                  f"للساعات ({ART_LOAD})، والحد الأدنى للتخرج ({ART_GRAD}). عشر نقطة واحدة ممكن تحرّك "
                  f"واحد منهم وتسيب التانيين، لأن الجداول مش بتتقابل على نفس الأرقام.",
                  ART_BAND)

    if hours and points is not None and graded:
        proj = project_cgpa(cgpa, graded, hours, points)
        band_after = band_of(proj["cgpa"])
        a.numbers.update({"projected_cgpa": proj["cgpa"], "projection_terms": proj["terms"],
                          "average_points": points, "hours_more": hours,
                          "band_after": band_after["name_en"] if band_after else None})
        nums = a.add("numbers", "The numbers", "الأرقام", rules=["R13", "R14"])
        nums.add(f"{hours} hours at a {letter} average is {_n(points)} points an hour "
                  f"({ART_GRADE}). {proj['terms']}",
                  f"{hours} ساعة بمعدل {letter} يعني {_n(points)} نقطة للساعة ({ART_GRADE}). "
                  f"{proj['terms']}",
                  ART_GRADE)
        if band_after:
            moved = band_after["name_en"] != band_now["name_en"] if band_now else True
            nums.add(f"CGPA {_n(proj['cgpa'])} sits in the band {band_after['band_en']}: "
                      f"{band_after['name_ar']} ({band_after['name_en']}). "
                      + ("That is a different classification from the one you have now."
                         if moved else "The classification does not change."),
                      f"الـCGPA {_n(proj['cgpa'])} في شريحة {band_after['band_ar']}: تقديره "
                      f"{band_after['name_ar']}. "
                      + ("ده تقدير مختلف عن اللي عندك دلوقتي." if moved
                         else "التقدير مش بيتغير."),
                      ART_BAND)
        # what the new CGPA does to the other three lines, computed, not assumed
        lines = []
        if cgpa < GRAD_CGPA <= proj["cgpa"]:
            lines.append(("it takes you off the warning line, so probation ends and the cap goes back "
                          f"to the band cap ({ART_PROBATION})",
                          f"بيطلعك من حد الإنذار، فالملاحظة بتخلص والحد الأقصى بيرجع لحد شريحتك "
                          f"({ART_PROBATION})"))
        elif cgpa >= GRAD_CGPA > proj["cgpa"]:
            lines.append((f"it drops you under {_n(GRAD_CGPA)}, so you would be warned and capped at "
                          f"{PROBATION_LOAD} hours ({ART_PROBATION})",
                          f"بينزلك تحت {_n(GRAD_CGPA)}، فبتتعرض لإنذار وحد ساعاتك {PROBATION_LOAD} "
                          f"ساعة ({ART_PROBATION})"))
        cap_after = load_cap_for(proj["cgpa"])
        if cap and cap_after and cap_after["cap"] != cap:
            lines.append((f"the load cap moves from {cap} to {cap_after['cap']} hours, because the "
                           f"band changes at {cap_after['band_en'].split()[1]} ({ART_LOAD})",
                           f"الحد الأقصى للساعات بيتحرك من {cap} لـ{cap_after['cap']} ساعة، لأن "
                           f"الشريحة بتتغير عند {cap_after['band_en'].split()[1]} ({ART_LOAD})"))
        if lines:
            nums.add("Against the other rules, this CGPA would also mean: " + "; ".join(e for e, _ in lines) + ".",
                     "مقابل القواعد التانية، الـCGPA ده معناه كمان: " + "؛ ".join(x for _, x in lines) + ".",
                     ART_LOAD)

    # -- the CGPA the next band needs ------------------------------------------------
    target = None
    if facts.target_band:
        for low, _high, name_ar, name_en in CLASSIFICATION:
            if facts.target_band in (name_en, name_ar):
                target = {"low": low, "name_ar": name_ar, "name_en": name_en}
                break
    if target is None:
        target = next_band(cgpa)
    if target and target["low"] > cgpa:
        need = a.add("numbers", "What the next classification needs",
                     "التقدير اللي بعده محتاج إيه", rules=["R13"])
        a.numbers.update({"next_band_low": target["low"], "next_band": target["name_en"]})
        if hours and graded:
            req = needed_average(cgpa, graded, hours, target["low"])
            a.numbers.update({"needed_average": req["average"],
                              "min_hours_at_max": req.get("min_hours")})
            if req["reachable"]:
                need.add(f"{target['name_en']} ({target['name_ar']}) starts at {_n(target['low'])} "
                          f"({ART_BAND}). Over {hours} hours that needs an average of "
                          f"{_n(req['average'])} points: {req['terms']}. At a {letter} average you "
                          f"reach {_n(project_cgpa(cgpa, graded, hours, points)['cgpa'])} instead.",
                          f"{target['name_ar']} بيبدأ من {_n(target['low'])} "
                          f"({ART_BAND}). على {hours} ساعة ده محتاج معدل {_n(req['average'])} نقطة: "
                          f"{req['terms']}. بمعدل {letter} بتوصل "
                          f"{_n(project_cgpa(cgpa, graded, hours, points)['cgpa'])} بدل كده.",
                          ART_BAND)
            else:
                need.add(f"{target['name_en']} starts at {_n(target['low'])} ({ART_BAND}), and "
                          f"{hours} hours cannot get you there even at the top of the table: it would "
                          f"need an average of {_n(req['average'])}, and {_n(MAX_POINTS)} is the "
                          f"highest grade point ({ART_GRADE}). The fewest hours that reach it, even "
                          f"at {_n(MAX_POINTS)} an hour, is {req['min_hours']}.",
                          f"{target['name_ar']} بيبدأ من {_n(target['low'])} ({ART_BAND})، و{hours} "
                          f"ساعة مش كفاية حتى بأعلى تقدير: كان هيحتاج معدل {_n(req['average'])}، "
                          f"وأعلى نقاط في الجدول {_n(MAX_POINTS)} ({ART_GRADE}). أقل عدد ساعات يوصل، "
                          f"حتى بمعدل {_n(MAX_POINTS)}، هو {req['min_hours']}.",
                          ART_GRADE)
        elif graded:
            # no hours given: the hours needed at the top of the table
            req = needed_average(cgpa, graded, 12, target["low"])
            fewest = (ceil(graded * (target["low"] - cgpa) / (MAX_POINTS - target["low"]))
                      if target["low"] > cgpa else 0)
            a.numbers.update({"min_hours_at_max": fewest})
            need.add(f"{target['name_en']} ({target['name_ar']}) starts at {_n(target['low'])} "
                      f"({ART_BAND}). At the top of the table ({_n(MAX_POINTS)} an hour, {ART_GRADE}) "
                      f"the fewest hours that reach it is {fewest}; at 12 hours it would need an "
                      f"average of {_n(req['average'])}.",
                      f"{target['name_ar']} بيبدأ من {_n(target['low'])} "
                      f"({ART_BAND}). بأعلى نقاط في الجدول ({_n(MAX_POINTS)} للساعة، {ART_GRADE}) "
                      f"أقل عدد ساعات يوصل هو {fewest}؛ وعلى 12 ساعة كان محتاج معدل "
                      f"{_n(req['average'])}.",
                      ART_BAND)
    elif target is None and band_now:
        top = a.add("numbers", "What the next classification needs",
                    "التقدير اللي بعده محتاج إيه", rules=["R13"])
        top.add(f"CGPA {_n(cgpa)} is already in the top band, {band_now['name_ar']} "
                f"({band_now['name_en']}), {band_now['band_en']} ({ART_BAND}); there is no band above "
                f"it, and {_n(MAX_POINTS)} is the highest CGPA the grade table allows ({ART_GRADE}).",
                f"الـCGPA {_n(cgpa)} في أعلى شريحة، {band_now['name_ar']}، "
                f"{band_now['band_ar']} ({ART_BAND})؛ مفيش شريحة فوقها، و{_n(MAX_POINTS)} أعلى CGPA "
                f"بيسمح بيه جدول التقديرات ({ART_GRADE}).",
                ART_GRADE)

    # -- the plan ---------------------------------------------------------------------
    if hours and points is not None:
        a.step(f"Take the {hours} hours at {letter} ({_n(points)} points) or better: that is the "
               f"number the projection above is built on ({ART_GRADE}).",
               f"خد الـ{hours} ساعة بمعدل {letter} ({_n(points)} نقطة) أو أعلى: ده الرقم اللي الحساب "
               f"فوق مبني عليه ({ART_GRADE}).", ART_GRADE, "R14")
    if target and target["low"] > cgpa and graded:
        req = needed_average(cgpa, graded, hours or 12, target["low"])
        if req["reachable"]:
            a.step(f"For {target['name_en']} you need an average of {_n(req['average'])} over the next "
                   f"{hours or 12} hours ({ART_BAND}).",
                   f"لـ{target['name_ar']} محتاج معدل {_n(req['average'])} على الـ{hours or 12} ساعة "
                   f"الجاية ({ART_BAND}).", ART_BAND, "R13")
        else:
            a.step(f"{target['name_en']} needs at least {req['min_hours']} more hours even at "
                   f"{_n(MAX_POINTS)} an hour ({ART_BAND}, {ART_GRADE}).",
                   f"{target['name_ar']} محتاج {req['min_hours']} ساعة كمان على الأقل حتى بمعدل "
                   f"{_n(MAX_POINTS)} ({ART_BAND}، {ART_GRADE}).", ART_BAND, "R13")
    if cap:
        a.step(f"Keep the semester inside {cap} credit hours; the band that sets the cap changes at "
               f"3.00 and 2.00, not at the classification's 2.50 and 3.00 ({ART_LOAD}, {ART_BAND}).",
               f"خلّي الفصل في حدود {cap} ساعة معتمدة؛ الشريحة اللي بتحدد الحد بتتغير عند 3.00 و2.00، "
               f"مش عند 2.50 و3.00 بتوع التقدير ({ART_LOAD}، {ART_BAND}).", ART_LOAD, "R3")

    if graded:
        a.unknown(f"The projection treats your {graded} passed credit hours as the graded hours the "
                  f"CGPA is averaged over. If you have failed courses counted in the CGPA, the real "
                  f"base is larger and the change is smaller.",
                  f"الحساب بيعتبر {graded} ساعة متعدّية هي الساعات المقدّرة اللي الـCGPA متوسّط عليها. "
                  f"لو عندك مقررات راسبة محسوبة في الـCGPA، الأساس أكبر والتغيير أقل.")
    if hours and points is None:
        a.unknown("I could not read a grade average from the question, so no projection was computed; "
                  "name the average (B, 3.00, ...) and the arithmetic follows the table on p.13.",
                  "مقدرتش أقرأ معدل تقدير من السؤال، فمفيش حساب اتعمل؛ اذكر المعدل (B، 3.00، ...) "
                  "والحساب بيمشي على جدول ص.13.", ART_GRADE)


# -- the load cap -----------------------------------------------------------------------
def _load(a: Analysis, facts, by_id: dict, remaining, cap, cap_rule, probation) -> None:
    registered = facts.registered_hours
    summer = facts.semester == "summer"
    limit = SUMMER_MAX if summer else cap
    limit_cite = ART_SUMMER if summer else ART_LOAD
    inter = a.add("interaction", "How the rules interact", "إزاي القواعد بتشتغل مع بعض",
                  rules=[o.rule_id for o in by_id.values()
                         if o.rule_id in ("R2", "R3", "R4", "R5")])
    if summer:
        inter.add(f"The summer semester has its own cap of {SUMMER_MAX} hours ({ART_SUMMER}), and it "
                  f"is the one that applies; the 18/21 bands of Article 8(1) are for the regular "
                  f"semesters.",
                  f"الفصل الصيفي ليه حد أقصى خاص بيه {SUMMER_MAX} ساعة ({ART_SUMMER})، وهو اللي "
                  f"بينطبق؛ شرائح 18/21 في المادة 8(1) للفصول العادية.",
                  ART_SUMMER)
    elif cap:
        band = load_cap_for(facts.cgpa) if facts.cgpa is not None else None
        if cap_rule == "R2":
            inter.add(f"The cap that binds is {cap} hours, and it comes from the warning rule, not "
                      f"from the CGPA band: Article 16(5) cuts a student under probation to the "
                      f"minimum load, which is lower than the {band['cap'] if band else ''} hours his "
                      f"band allows ({ART_PROBATION}, {ART_LOAD}).",
                      f"الحد اللي بيلزم هو {cap} ساعة، وجاي من قاعدة الإنذار مش من شريحة الـCGPA: "
                      f"المادة 16(5) بتقص ساعات الطالب اللي تحت الملاحظة للحد الأدنى، وهو أقل من "
                      f"{band['cap'] if band else ''} ساعة اللي شريحته بتسمح بيها ({ART_PROBATION}، "
                      f"{ART_LOAD}).",
                      ART_PROBATION)
        else:
            inter.add(f"The cap is {cap} hours because the CGPA at the start of the semester is in the "
                      f"band {band['band_en'] if band else ''} ({ART_LOAD}); it is a band of the CGPA, "
                      f"so it changes when the CGPA crosses 3.00, 2.00 or 1.00.",
                      f"الحد {cap} ساعة لأن الـCGPA في بداية الفصل في شريحة "
                      f"{band['band_ar'] if band else ''} ({ART_LOAD})؛ الشريحة بتاعة الـCGPA، "
                      f"فبتتغير لما الـCGPA يعدّي 3.00 أو 2.00 أو 1.00.",
                      ART_LOAD)
    if remaining is not None and cap:
        at_cap = semesters_needed(remaining, cap)
        a.numbers.update({"semesters_left": at_cap, "remaining_hours": remaining})
        inter.add(f"The load cap is also the graduation clock: {remaining} hours left at {cap} hours a "
                  f"semester is {_pl(at_cap, 'semester')} ({ART_GRAD}).",
                  f"الحد الأقصى للساعات هو كمان ساعة التخرج: فاضل {remaining} ساعة، وبواقع {cap} "
                  f"ساعة في الفصل يعني {_ar_pl(at_cap, 'فصل واحد', 'فصلين', 'فصول')} ({ART_GRAD}).",
                  ART_GRAD)

    if registered is not None and limit is not None and registered > limit:
        over = registered - limit
        a.numbers.update({"excess_hours": over})
        nums = a.add("numbers", "The numbers", "الأرقام", rules=["R3", "R5"])
        nums.add(f"{registered} registered hours against a cap of {limit} leaves {_pl(over, 'hour')} to "
                  f"drop ({limit_cite}).",
                  f"{registered} ساعة مسجلة مقابل حد {limit} معناها {over} ساعة لازم تتشال "
                  f"({limit_cite}).", limit_cite)
        if remaining is not None and cap:
            at_limit = semesters_needed(remaining, limit)
            at_registered = semesters_needed(remaining, registered)
            if at_registered > at_limit:
                nums.add(f"Every extra hour over the cap pushes the {remaining} hours left further "
                          f"out: at {limit} hours a semester that is {_pl(at_limit, 'semester')}, at "
                          f"{registered} it would be {at_registered} ({ART_GRAD}).",
                          f"كل ساعة زيادة عن الحد بتأخر الـ{remaining} ساعة الباقية: بواقع {limit} "
                          f"ساعة في الفصل يعني {at_limit} فصل، وبواقع {registered} كان هيبقى "
                          f"{at_registered} ({ART_GRAD}).",
                          ART_GRAD)
        if cap_rule == "R2" and limit == PROBATION_LOAD:
            nums.add(f"The cap of {PROBATION_LOAD} is the minimum load the regulation allows; the way "
                      f"back to the {load_cap_for(facts.cgpa)['cap'] if facts.cgpa is not None else 18} "
                      f"hours of your band is a CGPA of {_n(GRAD_CGPA)} or more ({ART_PROBATION}).",
                      f"حد {PROBATION_LOAD} ساعة هو الحد الأدنى اللي اللائحة بتسمح بيه؛ والطريق "
                      f"لـ{load_cap_for(facts.cgpa)['cap'] if facts.cgpa is not None else 18} ساعة "
                      f"بتاعة شريحتك هو CGPA {_n(GRAD_CGPA)} أو أعلى ({ART_PROBATION}).",
                      ART_PROBATION)
        a.step(f"Drop {_pl(over, 'credit hour')} by the end of the second week, with your adviser's "
               f"approval, so the load is {limit} or less ({ART_CHANGE}); after that week the only "
               f"route is a withdrawal, which is recorded as W ({ART_WITHDRAW}).",
               f"شيل {over} ساعة معتمدة قبل نهاية الأسبوع التاني وبموافقة مرشدك، عشان الساعات تبقى "
               f"{limit} أو أقل ({ART_CHANGE})؛ بعد الأسبوع ده الطريق الوحيد هو الانسحاب، وبيتسجل W "
               f"({ART_WITHDRAW}).", ART_CHANGE, "R5" if summer else "R3")
        a.step(f"Move the hours you still need to a regular semester: the next one takes up to "
               f"{cap or 18} for you, and the summer is capped at {SUMMER_MAX} ({ART_LOAD}, "
               f"{ART_SUMMER}).",
               f"انقل الساعات اللي لسه محتاجها لفصل عادي: اللي بعده بياخد لحد {cap or 18} ساعة ليك، "
               f"والصيفي محدود بـ{SUMMER_MAX} ({ART_LOAD}، {ART_SUMMER}).", ART_LOAD, "R5")
    elif registered is not None and limit is not None:
        a.add("numbers", "The numbers", "الأرقام", rules=["R3", "R4"]).add(
            f"{registered} registered hours are inside the cap of {limit}, and the minimum is "
            f"{MIN_LOAD} ({limit_cite}); there are "
            f"{_pl(max(0, limit - registered), 'hour')} of room left this semester.",
            f"{registered} ساعة مسجلة في حدود الحد الأقصى {limit}، والحد الأدنى {MIN_LOAD} "
            f"({limit_cite})؛ فاضل {max(0, limit - registered)} ساعة مساحة الفصل ده.",
            limit_cite)
        if remaining is not None and cap:
            a.step(f"Use the {_pl(max(0, limit - registered), 'hour')} of room on the courses the plan "
                   f"needs, keeping the load at or above {MIN_LOAD} ({ART_LOAD}).",
                   f"استخدم {max(0, limit - registered)} ساعة المساحة في المقررات اللي الخطة محتاجاها، "
                   f"وخلّي الساعات {MIN_LOAD} أو أكتر ({ART_LOAD}).", ART_LOAD, "R4")
    if facts.remaining_to_graduate is not None and facts.remaining_to_graduate < MIN_LOAD:
        a.unknown(f"Only {facts.remaining_to_graduate} hours remain, which is why the {MIN_LOAD}-hour "
                  f"minimum does not bind ({ART_LOAD}); I read that from your question, not from a "
                  f"record.",
                  f"فاضل {facts.remaining_to_graduate} ساعة بس، وعشان كده الحد الأدنى {MIN_LOAD} ساعة "
                  f"مش ملزم ({ART_LOAD})؛ وأنا قريت الرقم ده من سؤالك مش من سجل.",
                  ART_LOAD)


# -- the classification ----------------------------------------------------------------
def _classification(a: Analysis, facts, by_id: dict, remaining, cap) -> None:
    cgpa = facts.cgpa
    band = band_of(cgpa)
    if band is None:
        return
    a.numbers.update({"band": band["name_en"], "band_low": band["low"], "band_high": band["high"]})
    inter = a.add("interaction", "How the rules interact", "إزاي القواعد بتشتغل مع بعض",
                  rules=["R13", "R2", "R3"])
    inter.add(f"The classification comes from the CGPA table on p.14 ({ART_BAND}). The same CGPA also "
              f"sets the warning line at {_n(GRAD_CGPA)} ({ART_PROBATION}) and the load cap band "
              f"({ART_LOAD}), but the tables break at different numbers: the classification bands are "
              f"2.50 / 3.00 / 3.50, the load bands are 1.00 / 2.00 / 3.00.",
              f"التقدير جاي من جدول الـCGPA في ص.14 ({ART_BAND}). ونفس الـCGPA بيحدد حد الإنذار عند "
              f"{_n(GRAD_CGPA)} ({ART_PROBATION}) وشريحة الحد الأقصى للساعات ({ART_LOAD})، بس الجداول "
              f"بتتقابل على أرقام مختلفة: شرائح التقدير 2.50 / 3.00 / 3.50، وشرائح الساعات "
              f"1.00 / 2.00 / 3.00.",
              ART_BAND)
    if cgpa >= GRAD_CGPA:
        inter.add(f"At {_n(cgpa)} you are above the {_n(GRAD_CGPA)} warning line, so the graduation "
                  f"CGPA condition is met and no probation follows ({ART_GRAD}, {ART_PROBATION}).",
                  f"عند {_n(cgpa)} انت فوق حد الإنذار {_n(GRAD_CGPA)}، فشرط الـCGPA للتخرج متحقق ومفيش "
                  f"ملاحظة ({ART_GRAD}، {ART_PROBATION}).",
                  ART_GRAD)
    else:
        inter.add(f"At {_n(cgpa)} you are under the {_n(GRAD_CGPA)} line: that is a warning, probation "
                  f"and a load of {PROBATION_LOAD} hours ({ART_PROBATION}), and the graduation CGPA "
                  f"condition is not met yet ({ART_GRAD}).",
                  f"عند {_n(cgpa)} انت تحت حد {_n(GRAD_CGPA)}: ده إنذار وملاحظة وساعات {PROBATION_LOAD} "
                  f"بس ({ART_PROBATION})، وشرط الـCGPA للتخرج لسه مش متحقق ({ART_GRAD}).",
                  ART_PROBATION)
    if remaining is not None:
        inter.add(f"The graduation clock is separate: {remaining} of {TOTAL_CREDITS} hours left "
                  f"({ART_GRAD}). A CGPA alone does not graduate you and hours alone do not either.",
                  f"ساعة التخرج حاجة تانية: فاضل {remaining} من {TOTAL_CREDITS} ساعة ({ART_GRAD}). "
                  f"الـCGPA لوحده مش بيخرّجك، والساعات لوحدها كمان.",
                  ART_GRAD)

    # the next band, always computed when there is one above
    target = next_band(cgpa)
    if target and facts.credits_passed:
        fewest = ceil(facts.credits_passed * (target["low"] - cgpa) / (MAX_POINTS - target["low"]))
        a.numbers.update({"next_band_low": target["low"], "next_band": target["name_en"],
                          "min_hours_at_max": fewest})
        a.add("numbers", "What the next classification needs", "التقدير اللي بعده محتاج إيه",
              rules=["R13"]).add(
            f"{target['name_en']} ({target['name_ar']}) starts at {_n(target['low'])} ({ART_BAND}). "
            f"From {_n(cgpa)} over {facts.credits_passed} graded hours, the fewest hours that reach it "
            f"even at the top of the table ({_n(MAX_POINTS)} an hour, {ART_GRADE}) is {fewest}; at 12 "
            f"hours it would need an average of "
            f"{_n(needed_average(cgpa, facts.credits_passed, 12, target['low'])['average'])}.",
            f"{target['name_ar']} بيبدأ من {_n(target['low'])} ({ART_BAND}). "
            f"من {_n(cgpa)} على {facts.credits_passed} ساعة مقدّرة، أقل عدد ساعات يوصل، حتى بأعلى "
            f"نقاط ({_n(MAX_POINTS)} للساعة، {ART_GRADE})، هو {fewest}؛ وعلى 12 ساعة كان محتاج معدل "
            f"{_n(needed_average(cgpa, facts.credits_passed, 12, target['low'])['average'])}.",
            ART_BAND)
        a.step(f"To move up to {target['name_en']} you need {_n(target['low'])}; at {_n(MAX_POINTS)} "
               f"an hour that is {fewest} graded hours ({ART_BAND}, {ART_GRADE}).",
               f"عشان تطلع لـ{target['name_ar']} محتاج {_n(target['low'])}؛ وبمعدل {_n(MAX_POINTS)} "
               f"للساعة ده {fewest} ساعة مقدّرة ({ART_BAND}، {ART_GRADE}).", ART_BAND, "R13")
    if cap:
        a.step(f"Your load stays at {cap} hours while the CGPA is in this band; it only moves when the "
               f"CGPA crosses 3.00 or 2.00 ({ART_LOAD}).",
               f"ساعاتك تفضل {cap} ساعة طول ما الـCGPA في الشريحة دي؛ بتتغير بس لما الـCGPA يعدّي "
               f"3.00 أو 2.00 ({ART_LOAD}).", ART_LOAD, "R3")


# -- graduation -------------------------------------------------------------------------
def _graduation(a: Analysis, facts, graph, by_id: dict, remaining, cap) -> None:
    inter = a.add("interaction", "How the rules interact", "إزاي القواعد بتشتغل مع بعض",
                  rules=["R10", "R7", "R8", "R1"])
    # (met, key, what it is, citation, the same in Arabic, what closes it, the same in Arabic)
    conditions = []
    if facts.credits_passed is not None:
        conditions.append((
            facts.credits_passed >= TOTAL_CREDITS, "hours",
            f"{facts.credits_passed} of {TOTAL_CREDITS} credit hours", ART_GRAD,
            f"{facts.credits_passed} من {TOTAL_CREDITS} ساعة معتمدة",
            f"Register the {remaining} credit hours still missing" if remaining else
            f"Register the remaining credit hours",
            f"سجّل الـ{remaining} ساعة الفاضلة" if remaining else "سجّل الساعات الفاضلة"))
    if facts.cgpa is not None:
        conditions.append((
            facts.cgpa >= GRAD_CGPA, "cgpa",
            f"CGPA {_n(facts.cgpa)} against {_n(GRAD_CGPA)}", ART_GRAD,
            f"الـCGPA {_n(facts.cgpa)} مقابل {_n(GRAD_CGPA)}",
            f"Raise the CGPA to {_n(GRAD_CGPA)} or above", f"ارفع الـCGPA لـ{_n(GRAD_CGPA)} أو أعلى"))
    if facts.semesters_completed is not None:
        conditions.append((
            facts.semesters_completed >= MIN_SEMESTERS, "semesters",
            f"{facts.semesters_completed} of {MIN_SEMESTERS} regular semesters", ART_GRAD_SEM,
            f"{facts.semesters_completed} من {MIN_SEMESTERS} فصول نظامية",
            f"Finish the {MIN_SEMESTERS - facts.semesters_completed} regular semester(s) still "
            f"needed", f"خلّص {MIN_SEMESTERS - facts.semesters_completed} فصل نظامي كمان"))
    if facts.field_training_done is not None:
        conditions.append((
            facts.field_training_done, "field",
            "field training done" if facts.field_training_done else "field training not done",
            ART_FIELD,
            "التدريب الميداني متعمل" if facts.field_training_done else "التدريب الميداني لسه متعملش",
            "Finish the field training before applying", "خلّص التدريب الميداني قبل التقديم"))
    met = [c for c in conditions if c[0]]
    unmet = [c for c in conditions if not c[0]]
    if conditions:
        inter.add(f"Article 17 is a list of conditions and every one of them has to hold at the same "
                  f"time: {len(met)} of the {len(conditions)} I could check hold, {len(unmet)} "
                  f"{'does' if len(unmet) == 1 else 'do'} not. Closing the hours does not close the "
                  f"semesters, and a CGPA line does not replace either ({ART_GRAD}).",
                  f"المادة 17 قايمة شروط لازم كلها تتحقق في نفس الوقت: من {len(conditions)} شرط "
                  f"قدرت أفحصهم، {len(met)} متحققين و{len(unmet)} مش متحقق. ما تخلص الساعات مش "
                  f"معناها تخلص الفصول، ورقم الـCGPA مش بديل عن أي منهم ({ART_GRAD}).",
                  ART_GRAD)
    for ok, _key, text_en, cite, text_ar, _do_en, _do_ar in conditions:
        inter.add(f"{'Met' if ok else 'Not met'}: {text_en} ({cite}).",
                  f"{'متحقق' if ok else 'مش متحقق'}: {text_ar} ({cite}).", cite)
    if remaining is not None:
        nums = a.add("numbers", "The numbers", "الأرقام", rules=["R10", "R1"])
        a.numbers.update({"remaining_hours": remaining})
        line_en = f"{TOTAL_CREDITS} - {facts.credits_passed} = {remaining} credit hours left"
        line_ar = f"{TOTAL_CREDITS} - {facts.credits_passed} = {remaining} ساعة معتمدة فاضلة"
        if cap:
            need = semesters_needed(remaining, cap)
            a.numbers.update({"semesters_left": need})
            line_en += f"; at your cap of {cap} hours that is {_pl(need, 'regular semester')} ({ART_LOAD})"
            line_ar += (f"؛ وبحد {cap} ساعة في الفصل يعني "
                        f"{_ar_pl(need, 'فصل نظامي واحد', 'فصلين نظاميين', 'فصول نظامية')} ({ART_LOAD})")
        nums.add(line_en + ".", line_ar + ".", ART_GRAD)
        if facts.credits_passed < FIELD_TRAINING_CREDITS:
            nums.add(f"Field training needs {FIELD_TRAINING_CREDITS} passed hours and you are "
                      f"{FIELD_TRAINING_CREDITS - facts.credits_passed} short ({ART_FIELD}).",
                      f"التدريب الميداني محتاج {FIELD_TRAINING_CREDITS} ساعة متعدّية وفاضلك "
                      f"{FIELD_TRAINING_CREDITS - facts.credits_passed} ({ART_FIELD}).", ART_FIELD)
        elif facts.field_training_done is None:
            a.unknown(f"Field training is a graduation condition ({ART_FIELD}) and I was not told "
                      f"whether you did it; if it is still open it has to be finished before the "
                      f"certificate, and it can be done any time after "
                      f"{FIELD_TRAINING_CREDITS} hours.",
                      f"التدريب الميداني شرط تخرج ({ART_FIELD}) وانت مديتنيش إذا عملته ولا لأ؛ لو لسه "
                      f"مفتوح لازم يخلص قبل الشهادة، وينفع يتعمل في أي وقت بعد "
                      f"{FIELD_TRAINING_CREDITS} ساعة.", ART_FIELD)
        if facts.credits_passed < PROJECT_CREDITS:
            nums.add(f"The graduation project opens at {PROJECT_CREDITS} passed hours and level 4, and "
                      f"is registered in autumn or spring only ({ART_PROJECT}, {ART_PROJECT_SEM}).",
                      f"مشروع التخرج بيفتح عند {PROJECT_CREDITS} ساعة متعدّية والمستوى الرابع، وبيتسجل "
                      f"في الخريف أو الربيع بس ({ART_PROJECT}، {ART_PROJECT_SEM}).",
                      ART_PROJECT)
    if facts.semesters_completed is None:
        a.unknown(f"I could not check the {MIN_SEMESTERS}-semester condition ({ART_GRAD_SEM}) because "
                  f"nobody told me how many regular semesters you have completed; if you have fewer "
                  f"than {MIN_SEMESTERS}, that sets your earliest graduation even when the hours are "
                  f"done.",
                  f"مقدرتش أفحص شرط الـ{MIN_SEMESTERS} فصول ({ART_GRAD_SEM}) لأن محدش قال لي خلصت كام "
                  f"فصل نظامي؛ لو أقل من {MIN_SEMESTERS}، ده اللي بيحدد أقرب تخرج حتى لو الساعات "
                  f"خلصت.", ART_GRAD_SEM)
    # the plan: one step per condition still open, then the two standing ones
    for _ok, key, _t_en, cite, _t_ar, do_en, do_ar in unmet:
        a.step(f"{do_en} ({cite}).", f"{do_ar} ({cite}).", cite, "R10" if key != "field" else "R7")
    if remaining and not any(c[1] == "hours" for c in unmet):
        a.step(f"Register the remaining {remaining} hours next semester"
               + (f", inside your cap of {cap}" if cap else "") + f" ({ART_LOAD}, {ART_GRAD}).",
               f"سجّل الـ{remaining} ساعة الباقية الفصل الجاي"
               + (f"، في حدود {cap} ساعة" if cap else "") + f" ({ART_LOAD}، {ART_GRAD}).",
               ART_GRAD, "R3")
    a.step(f"Keep the CGPA at {_n(GRAD_CGPA)} or above until the last semester: the graduation "
           f"condition is checked on the cumulative average, not on one semester ({ART_GRAD}).",
           f"خلّي الـCGPA عند {_n(GRAD_CGPA)} أو أعلى لحد آخر فصل: شرط التخرج بيتقاس على المعدل "
           f"التراكمي مش على فصل واحد ({ART_GRAD}).", ART_GRAD, "R10")


# -- progress: field training, the project, the level ------------------------------------
def _progress(a: Analysis, facts, graph, by_id: dict, remaining, cap, intent: str) -> None:
    passed = facts.credits_passed
    if passed is None:
        return
    level = by_id.get("R1").derived.get("level") if by_id.get("R1") else None
    inter = a.add("interaction", "How the rules interact", "إزاي القواعد بتشتغل مع بعض",
                  rules=[r for r in ("R1", "R7", "R8", "R10") if by_id.get(r)])
    if level is not None:
        inter.add(f"The level is read from the passed hours ({ART_LEVEL}), and the project's entry "
                  f"condition needs both level 4 and {PROJECT_CREDITS} hours ({ART_PROJECT}): the two "
                  f"are linked, because {PROJECT_CREDITS} passed hours are also what puts a student in "
                  f"level 4.",
                  f"المستوى بيتقرأ من الساعات المتعدّية ({ART_LEVEL})، وشرط دخول المشروع محتاج المستوى "
                  f"الرابع و{PROJECT_CREDITS} ساعة مع بعض ({ART_PROJECT}): الاتنين مربوطين، لأن "
                  f"{PROJECT_CREDITS} ساعة متعدّية هي كمان اللي بتحط الطالب في المستوى الرابع.",
                  ART_PROJECT)
    thresholds = [(FIELD_TRAINING_CREDITS, ART_FIELD, "field training", "التدريب الميداني"),
                  (PROJECT_CREDITS, ART_PROJECT, "the graduation project", "مشروع التخرج"),
                  (TOTAL_CREDITS, ART_GRAD, "the degree", "الدرجة")]
    nums = a.add("numbers", "The numbers", "الأرقام", rules=["R7", "R8", "R10"])
    a.numbers.update({"credits_passed": passed, "remaining_hours": remaining, "level": level})
    for threshold, cite, name_en, name_ar in thresholds:
        gap = threshold - passed
        if gap > 0:
            line_en = f"{threshold} - {passed} = {gap} credit hours to {name_en} ({cite})"
            line_ar = f"{threshold} - {passed} = {gap} ساعة معتمدة لـ{name_ar} ({cite})"
            if cap:
                line_en += f"; at {cap} hours a semester that is {_pl(semesters_needed(gap, cap), 'semester')}"
                line_ar += f"؛ وبحد {cap} ساعة في الفصل يعني {semesters_needed(gap, cap)} فصل"
                a.numbers[f"semesters_to_{threshold}"] = semesters_needed(gap, cap)
            nums.add(line_en + ".", line_ar + ".", cite)
            break
    if intent == "project":
        nums.add(f"The project is registered in the main semesters only, so it has to fall in an "
                 f"autumn or spring semester ({ART_PROJECT_SEM}).",
                 f"المشروع بيتسجل في الفصول الأساسية بس، فلازم يقع في فصل خريف أو ربيع "
                 f"({ART_PROJECT_SEM}).", ART_PROJECT_SEM)
    if remaining:
        a.step(f"Register courses that carry at least {min(remaining, cap or remaining)} credit hours "
               f"next semester" + (f", inside your cap of {cap}" if cap else "")
               + f" ({ART_LOAD}, {ART_GRAD}).",
               f"سجّل مقررات بساعات {min(remaining, cap or remaining)} ساعة على الأقل الفصل الجاي"
               + (f"، في حدود {cap} ساعة" if cap else "") + f" ({ART_LOAD}، {ART_GRAD}).",
               ART_GRAD, "R3")
    if intent == "project" and passed < PROJECT_CREDITS:
        a.step(f"The project waits for {PROJECT_CREDITS} passed hours and level 4; you are "
               f"{PROJECT_CREDITS - passed} hours away ({ART_PROJECT}).",
               f"المشروع مستني {PROJECT_CREDITS} ساعة متعدّية والمستوى الرابع؛ فاضلك "
               f"{PROJECT_CREDITS - passed} ساعة ({ART_PROJECT}).", ART_PROJECT, "R8")
    if intent == "field_training" and passed < FIELD_TRAINING_CREDITS:
        a.step(f"Field training opens at {FIELD_TRAINING_CREDITS} hours, {FIELD_TRAINING_CREDITS - passed} "
               f"away, and it carries no credit hours ({ART_FIELD}).",
               f"التدريب الميداني بيفتح عند {FIELD_TRAINING_CREDITS} ساعة، فاضلك "
               f"{FIELD_TRAINING_CREDITS - passed}، ومش محسوب بساعات معتمدة ({ART_FIELD}).",
               ART_FIELD, "R7")


# -- nothing case-specific: still say how the rules that fired bear on each other ----------
def _general(a: Analysis, facts, by_id: dict, remaining, cap) -> None:
    failing = [o for o in by_id.values() if o.status in ("fail", "warn")]
    if not failing and not by_id.get("R1"):
        return
    inter = a.add("interaction", "How the rules interact", "إزاي القواعد بتشتغل مع بعض",
                  rules=[o.rule_id for o in failing] or ["R1"])
    if failing:
        names = ", ".join(f"{o.rule_id} ({o.status}, Art {o.article}, p.{o.page})" for o in failing)
        inter.add(f"Of the rules that ran, {names} did not pass. The first one is the one to close, "
                  f"because the others depend on the same values.",
                  f"من القواعد اللي اشتغلت، {names} مش متحققة. الأولى هي اللي تتقفل الأول، لأن "
                  f"الباقي بيعتمد على نفس القيم.")
    if remaining is not None and cap:
        a.add("numbers", "The numbers", "الأرقام").add(
            f"{remaining} of {TOTAL_CREDITS} hours are left, and the cap is {cap} hours a semester, so "
            f"the hours alone need {_pl(semesters_needed(remaining, cap), 'semester')} ({ART_GRAD}, "
            f"{ART_LOAD}).",
            f"فاضل {remaining} من {TOTAL_CREDITS} ساعة، والحد الأقصى {cap} ساعة في الفصل، فالساعات "
            f"لوحدها محتاجة {semesters_needed(remaining, cap)} فصل ({ART_GRAD}، {ART_LOAD}).",
            ART_GRAD)


# ---------------------------------------------------------------------------
# the lead: the answer's first two sentences, from the figures the case computed
# ---------------------------------------------------------------------------
def _lead(a: Analysis, facts, graph, by_id: dict) -> None:
    """The one-or-two-sentence verdict in context, built from the numbers already computed."""
    n = a.numbers
    if a.case == "registration":
        target = facts.target_course
        missing = [p for p in graph.direct_prereqs(target)
                   if p["code"] not in set(facts.passed or set())]
        names = ", ".join(m["code"] for m in missing)
        names_ar = names
        layers = n.get("plan_layers")
        opens = len([c for m in missing for _d, c in graph.unlocks(m["code"])])
        if missing:
            # The length and the size of the plan come from the graph, not from the student's
            # numbers, so they are computed here when the arithmetic block could not run for want
            # of a passed-hours count. A figure that is still not known is left out of the
            # sentence: a "None" must never reach the text.
            plan = layers if layers is not None else registration_order(
                graph, set(facts.passed or set()), target)
            hours = n.get("plan_credits")
            if hours is None:
                hours = sum(_credits(graph, c) for layer in plan for c in layer)
            if hours:
                en = (f"You cannot register {target} this semester: {names} is not passed "
                      f"({ART_PREREQ}). Getting to {target} takes {_pl(len(plan), 'semester')} and "
                      f"{hours} credit hours, and passing {names} opens {_pl(opens, 'course')}.")
                ar = (f"مش هتقدر تسجل {target} الفصل ده: {names_ar} لسه متعدّاش ({ART_PREREQ}). الوصول "
                      f"لـ{target} بياخد {_ar_pl(len(plan), 'فصل واحد', 'فصلين', 'فصول')} "
                      f"و{hours} ساعة معتمدة، وعدّي {names_ar} بيفتح "
                      f"{_ar_pl(opens, 'مقرر واحد', 'مقررين', 'مقرر')}.")
            else:
                en = (f"You cannot register {target} this semester: {names} is not passed "
                      f"({ART_PREREQ}), and passing {names} opens {_pl(opens, 'course')}.")
                ar = (f"مش هتقدر تسجل {target} الفصل ده: {names_ar} لسه متعدّاش ({ART_PREREQ})، "
                      f"وعدّي {names_ar} بيفتح {_ar_pl(opens, 'مقرر واحد', 'مقررين', 'مقرر')}.")
        else:
            en = (f"{target} is open on the prerequisites ({ART_PREREQ}); what is left to check is the "
                  f"semester around it: {n.get('load_cap') or '-'} hours of load and "
                  f"{n.get('remaining_hours') if n.get('remaining_hours') is not None else '-'} hours "
                  f"left to graduate.")
            ar = (f"{target} مفتوح من ناحية المتطلبات ({ART_PREREQ})؛ اللي فاضل هو الفصل اللي حواليه: "
                  f"{n.get('load_cap') or '-'} ساعة حمل و"
                  f"{n.get('remaining_hours') if n.get('remaining_hours') is not None else '-'} ساعة "
                  f"فاضلة للتخرج.")
        a.lead = (en, _ar(ar))
    elif a.case == "projection":
        cgpa = n.get("cgpa")
        after = n.get("projected_cgpa")
        if after is not None:
            band = band_of(after)
            en = (f"{n.get('hours_more')} hours at a {facts.average_grade} average take the CGPA from "
                  f"{_n(cgpa)} to {_n(after)}")
            ar = (f"{n.get('hours_more')} ساعة بمعدل {facts.average_grade} بتنقل الـCGPA من {_n(cgpa)} "
                  f"لـ{_n(after)}")
            if band:
                en += (f", which is {band['name_ar']} ({band['name_en']}), {band['band_en']} "
                       f"({ART_BAND})")
                ar += (f"، يعني {band['name_ar']}، {band['band_ar']} ({ART_BAND})")
            low = n.get("next_band_low")
            if low is not None:
                need = n.get("needed_average")
                if need is not None and need <= MAX_POINTS:
                    en += (f". Reaching {_n(low)} in those hours needs an average of {_n(need)} "
                           f"({ART_GRADE}).")
                    ar += (f". والوصول لـ{_n(low)} في الساعات دي محتاج معدل {_n(need)} ({ART_GRADE}).")
                elif n.get("min_hours_at_max"):
                    en += (f". {_n(low)} is not reachable in those hours: it needs at least "
                           f"{n['min_hours_at_max']} hours even at {_n(MAX_POINTS)} ({ART_GRADE}).")
                    ar += (f". {_n(low)} مش ممكن في الساعات دي: محتاج {n['min_hours_at_max']} ساعة على "
                           f"الأقل حتى بمعدل {_n(MAX_POINTS)} ({ART_GRADE}).")
            a.lead = (en.rstrip(".") + ".", _ar(ar).rstrip(".") + ".")
        else:
            band = band_of(cgpa) if cgpa is not None else None
            if band:
                a.lead = (f"CGPA {_n(cgpa)} is {band['name_ar']} ({band['name_en']}), "
                          f"{band['band_en']} ({ART_BAND}).",
                          f"الـCGPA {_n(cgpa)} تقديره {band['name_ar']}، "
                          f"{band['band_ar']} ({ART_BAND}).")
    elif a.case == "load":
        limit = SUMMER_MAX if facts.semester == "summer" else n.get("load_cap")
        over = n.get("excess_hours")
        if facts.registered_hours is None:
            a.lead = ("", "")          # the question asks what the cap is; R3 says it
        elif over:
            a.lead = (f"{facts.registered_hours} hours is {over} over the {limit}-hour cap for this "
                      f"semester, so {_pl(over, 'hour')} have to come off "
                      f"({ART_SUMMER if facts.semester == 'summer' else ART_LOAD}).",
                      f"{facts.registered_hours} ساعة أكتر من حد {limit} ساعة الفصل ده بـ"
                      f"{_ar_pl(over, 'ساعة واحدة', 'ساعتين', 'ساعات')}، فلازم "
                      f"{_ar_pl(over, 'ساعة واحدة', 'ساعتين', 'ساعات')} تتشال "
                      f"({ART_SUMMER if facts.semester == 'summer' else ART_LOAD}).")
        elif limit:
            a.lead = (f"{facts.registered_hours} hours are inside the {limit}-hour cap for this semester, "
                      f"with {_pl(max(0, limit - facts.registered_hours), 'hour')} of room "
                      f"({ART_SUMMER if facts.semester == 'summer' else ART_LOAD}).",
                      f"{facts.registered_hours} ساعة في حدود {limit} ساعة المسموحة الفصل ده، وفاضل "
                      f"{max(0, limit - facts.registered_hours)} ساعة مساحة "
                      f"({ART_SUMMER if facts.semester == 'summer' else ART_LOAD}).")
    elif a.case == "classification":
        # R13's own sentence already opens with the band and what it does to the other rules, so a
        # lead here would only say it twice: the analysis goes straight to the interactions.
        a.lead = ("", "")
    elif a.case == "progress":
        # R7/R8 already open with the eligibility sentence; the analysis adds the arithmetic.
        a.lead = ("", "")
    elif a.case == "graduation":
        left = n.get("remaining_hours")
        if left is not None:
            need = n.get("semesters_left")
            a.lead = (f"{left} credit hours are left of the {TOTAL_CREDITS} the degree needs"
                      + (f", which is {_pl(need, 'regular semester')} at your cap" if need else "")
                      + f" ({ART_GRAD}); the other Article 17 conditions are checked below.",
                      f"فاضل {left} ساعة معتمدة من {TOTAL_CREDITS}"
                      + (f"، يعني {need} فصل نظامي على حد ساعاتك" if need else "")
                      + f" ({ART_GRAD})؛ وباقي شروط المادة 17 متفحوصة تحت.")
    if a.lead is None:
        a.lead = (a.findings[0].lines[0] if a.findings and a.findings[0].lines else ("", ""))
    a.lead = (a.lead[0], _ar(a.lead[1]))
