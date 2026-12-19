"""Gemini writes the prose. The engine keeps the verdict, the citations and the WHY trace.

By the time this module runs, everything that matters has already been decided by
the rule engine in `rules.py`:

  * the verdict (blocked / allowed / needs review),
  * the rules that fired, with their article and page,
  * the numbered sources,
  * the WHY trace.

`explain.Composer` prints those from the engine's own data, and nothing here may
touch them. What the model is allowed to do is narrower: rewrite three pieces of
prose

    answer    what the result is, for this student
    meaning   what it means for him
    next      what to do next

It is given a grounded brief: the question, the engine's verdict label, the
engine's own three sentences, the rules that fired with their pages, and the
passages that were retrieved. It must answer with JSON that echoes the verdict
label. Before a single word reaches the screen, the reply is checked:

  * the echoed label must equal the engine's, or the reply is thrown away;
  * every number, course code, page and article in it must already be in the
    brief (`llm.check_grounded`), or the reply is thrown away;
  * a reply that claims the opposite of the verdict ("you can register" while the
    engine blocked, or "you cannot" while it allowed) is thrown away, even when
    its numbers are correct.

When a check fails the caller keeps the template answer, so the app still answers
offline, in the engine's own words. A phrasing that passed every check is cached,
so asking the same question twice makes one API call.

Read this file next to `explain.py`: `LLMComposer.render` is the only caller, and
it is where the phrased text is written back into the answer sections.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from .llm import (LLMError, _cache_key, _redact, build_payload_text, cache_get, cache_put,
                  check_grounded, complete, fold_digits)
from .models import CallResult, RoleRouter

log = logging.getLogger("csc4103.phrasing")

# The three labels the model may echo. They are the engine's decision in one word;
# they are never printed as the verdict, which stays sections["verdict"].
BLOCKED = "BLOCKED"            # a blocking rule failed
ALLOWED = "ALLOWED"            # every relevant rule that ran said yes
REVIEW = "NEEDS_REVIEW"        # a relevant rule could not be checked: no answer, no refusal
LABELS = (BLOCKED, ALLOWED, REVIEW)

ARABIC = "Arabic (Egyptian colloquial, plain, the way a student speaks)"
ENGLISH = "English"

PROSE_SYSTEM = (
    "You are the writing layer of a university academic advisor. A rule engine has already decided the "
    "verdict, the sources and the rule trace; you only rewrite three pieces of prose for the student. "
    "Use only the facts in the brief. Never add a course, a number, a threshold, an article or a page. "
    "Never change the verdict: echo the VERDICT LABEL exactly as given. Never invent, renumber or drop a "
    "source. Reply with JSON only, no prose around it, in this shape: "
    '{"verdict": "<the label>", "answer": "...", "meaning": "...", "next": "..."}'
)


# ---------------------------------------------------------------------------
# what the engine decided, in one word
# ---------------------------------------------------------------------------
def verdict_label(sections: dict) -> str:
    """The engine's decision as one of the three labels. Read from the engine's own fields."""
    if sections.get("blocked") or sections.get("verdict") == "blocked":
        return BLOCKED
    if sections.get("verdict") in ("unknown", "invalid", "clarify"):
        return REVIEW
    relevant = set(sections.get("relevant") or [])
    rules = (sections.get("payload") or {}).get("rules") or []
    if any(r.get("id") in relevant and r.get("status") == "unknown" for r in rules):
        return REVIEW          # a rule that matters could not be checked: no yes, no no
    return ALLOWED


# ---------------------------------------------------------------------------
# the one check the numbers cannot make: does the prose agree with the verdict?
# ---------------------------------------------------------------------------
# A claim of permission or of refusal, in the words a student uses. The lists stay
# short on purpose: a miss falls back to the template, which is safe, and a long
# list would reject honest prose ("you can ask your adviser") for no reason.
_CLAIM_YES = (
    r"يمكنك\s*(?:تسجيل|تسجل|تسجّل|التسجيل|تاخد|تأخد|تاخذ|الدراسة|دراسة|التقديم)",
    r"(?:ينفع|هينفع|تقدر|هتقدر)\s*(?:تسجل|تسجّل|تسجيل|تاخد|تأخد)",
    r"(?:أنت|انت)\s*(?:مؤهل|مسموح)",
    r"مسموح\s*(?:لك|بالتسجيل)",
    r"you\s+(?:can|may)\s+(?:register|take|graduate|enrol|enroll|apply)",
    r"you(?:'re|\s+are)\s+(?:allowed|eligible|permitted)",
)
_CLAIM_NO = (
    r"لا\s*يمكنك",
    r"(?:مش|غير)\s*ممكن",
    r"غير\s*مؤهل",
    r"ممنوع",
    r"لا\s*(?:تستطيع|يسمح)",
    r"you\s+(?:cannot|can't|may\s+not)\s+(?:register|take|graduate|enrol|enroll|apply)",
    r"(?:is|are|isn't|aren't)\s+not\s+(?:allowed|eligible|permitted)",
    r"you(?:'re|\s+are)\s+not\s+(?:allowed|eligible|permitted)",
)
# A negation in front of the claim cancels it: "مش هتقدر تسجل" and "لا يمكنك" are refusals,
# not promises. Egyptian puts the future "ه" between the two ("مش هتقدر"), so the check looks
# back over the clause, not at the two words before, and the token only has to be a whole word.
_NEGATION = re.compile(r"(?:^|[^\w\u0600-\u06FF])(?:لا|مش|غير|ليس|لم|لن|not|n't|never|cannot|can't)"
                       r"(?:[^\w]|$)", re.I)
_CLAUSE_END = re.compile(r"[.!?؟\n،,;]")


def _negated_before(text: str, at: int, window: int = 60) -> bool:
    """Is there a negation in the clause that leads into `at`?"""
    before = text[max(0, at - window):at]
    cut = 0
    for m in _CLAUSE_END.finditer(before):      # keep only the current clause
        cut = m.end()
    return bool(_NEGATION.search(before[cut:]))


def _claims(text: str, patterns) -> list:
    """The matches that are real claims, not negated ones ("لا يمكنك" is a refusal, not a yes)."""
    found = []
    for pat in patterns:
        for m in re.finditer(pat, text, re.I):
            if _negated_before(text, m.start()):
                continue
            found.append(m.group(0).strip())
    return found


def verdict_conflict(label: str, text: str) -> Optional[str]:
    """Why this text contradicts the verdict, or None when it agrees with it."""
    if label == ALLOWED:
        bad = _claims(text, _CLAIM_NO)
        if bad:
            return f"the engine allowed this, the text says no ({bad[0]})"
        return None
    bad = _claims(text, _CLAIM_YES)
    if bad:
        return f"the engine did not allow this ({label}), the text says yes ({bad[0]})"
    return None


# ---------------------------------------------------------------------------
# the numbers that belong to the student, not to the regulation
# ---------------------------------------------------------------------------
# The grounding check proves a number is somewhere in the brief. It cannot prove the number
# is attached to the right thing, and the first live run showed why that matters: the engine
# wrote "attendance 92% covers the required 75%" and the model wrote back "your attendance is
# 75%". Both numbers were in the brief. So the student's own record is checked separately:
# the number that follows a record word must be the student's value, unless a requirement word
# ("required", "minimum", "below") sits between them and marks it as the threshold.
_RECORD_WORDS = {
    "attendance": r"(?:attendance|حضور)",
    "cgpa": r"(?:cgpa|gpa|المعدل|معدلك|معدل)",
    "semester_gpa": r"(?:semester\s+gpa|معدل\s+الفصل)",
}
# A number the analysis projects ("your CGPA becomes 2.47") is not the student's current value
# being swapped: the marker in front of it says the sentence is about a hypothetical.
_PROJECTION_WORDS = re.compile(
    r"(?:becomes?|would|will|projected|projection|after|if\s+you|reaches?|lands?\s+at"
    r"|moves?|raises?|pushes?|takes?\s+it\s+to|goes?\s+to"
    r"|بتبقى|هيبقى|هتبقى|بيبقى|لو|بعد|هيوصل|بتوصل|الحساب)", re.I)
_THRESHOLD_WORDS = re.compile(
    r"(?:المطلوب|المطلوبة|الحد\s+الأدنى|الحد\s+الادنى|على\s+الأقل|على\s+الاقل|أقل\s+من|اقل\s+من"
    r"|أكثر\s+من|اكثر\s+من|لازم|required|requirement|minimum|at\s+least|threshold"
    r"|below|under|above|over|less\s+than|more\s+than)", re.I)
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _canon_number(num: str) -> str:
    try:
        return f"{float(num):.2f}"
    except ValueError:
        return str(num)


def _projected_numbers(sections: dict) -> set:
    """The figures the engine projected for a what-if, which are not the student's own values.

    A projection is the one place a CGPA other than the student's is a true statement, so those
    numbers are allowed beside the word CGPA - and only when the analysis case is a projection.
    """
    analysis = sections.get("analysis") or {}
    if analysis.get("case") != "projection":
        return set()
    out = set()
    for value in (analysis.get("numbers") or {}).values():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            for shown in (f"{float(value):.2f}", f"{float(value):.1f}", f"{float(value):g}"):
                out.add(shown)
    return out


def record_conflict(sections: dict, text: str) -> Optional[str]:
    """Why a student number in the text is not the student's own number, or None."""
    record = (sections.get("payload") or {}).get("record") or {}
    if not record:
        return None
    projected = _projected_numbers(sections)
    flat = fold_digits(text)
    for name, word in _RECORD_WORDS.items():
        value = record.get(name)
        if value is None:
            continue
        for m in re.finditer(word, flat, re.I):
            after = flat[m.end():m.end() + 40]
            num = _NUMBER.search(after)
            if not num:
                continue
            if _THRESHOLD_WORDS.search(after[:num.start()]):
                continue                       # "the required 75 per cent": a threshold, not his value
            if _THRESHOLD_WORDS.search(flat[max(0, m.start() - 25):m.start()]):
                continue                       # "the minimum CGPA of 2.00"
            if _PROJECTION_WORDS.search(after[:num.start()]) or _PROJECTION_WORDS.search(
                    flat[max(0, m.start() - 30):m.start()]):
                continue                       # "your CGPA becomes 2.47": a projection, not his value
            if _canon_number(num.group(0)) in projected:
                continue                       # a figure the engine projected for this what-if
            try:
                if abs(float(num.group(0)) - float(value)) > 1e-9:
                    return (f"the text says {name} {num.group(0)} but the student's {name} "
                            f"is {value:g}")
            except ValueError:
                continue
    return None


# ---------------------------------------------------------------------------
# the plan: the engine's order, the engine's citations
# ---------------------------------------------------------------------------
_CITE_TOKEN = re.compile(r"Art\s+[\w().-]+,\s*p\.\d+|\bp\.\d+", re.I)


def _bullets_of(text: str) -> list:
    return [l.strip() for l in str(text or "").splitlines() if l.strip().startswith("- ")]


def plan_loss(engine_next: str, model_next: str) -> Optional[str]:
    """Why the model's action list is not the engine's plan, or None when it keeps it.

    A plan is an order and a set of citations. The model may word the steps, but a reply that
    drops a step, adds one, or loses the article behind it is not the plan the engine computed,
    so it is thrown away and the template answers.
    """
    steps = _bullets_of(engine_next)
    if len(steps) < 2:                    # one action line, or the old "nothing to fix" note
        return None
    got = _bullets_of(model_next)
    if len(got) < len(steps):
        return (f"the plan lost steps ({len(got)} of {len(steps)} action lines kept)")
    have = {c.lower() for c in _CITE_TOKEN.findall(model_next)}
    for cite in _CITE_TOKEN.findall(engine_next):
        if cite.lower() not in have:
            return f"the plan lost its citation {cite}"
    return None


# ---------------------------------------------------------------------------
# the prompt
# ---------------------------------------------------------------------------
PROMPT_VERSION = 2      # bump when the prompt changes: it is part of the cache key


def build_prompt(sections: dict, label: str, lang: str = "en",
                 note: Optional["AnalystNote"] = None,
                 problems: Optional[list] = None) -> str:
    """The brief and the writing rules. The brief is facts; the rules are what keeps the prose honest.

    Two optional blocks carry the other roles' work into this one: the analyst's reading (which
    finding leads, and the first action) and, on a second pass, the reviewer's correction request.
    Both are the engine's facts restated, never new ones.
    """
    language = ARABIC if lang == "ar" else ENGLISH
    head = [build_payload_text(sections), "",
              f"VERDICT LABEL (the engine's decision, echo it exactly): {label}",
              ""]
    if note is not None and (note.order or note.lead or note.recommend):
        head += ["THE ANALYST'S READING (follow this order and this first action):", note.brief(), ""]
    if problems:
        head += ["THE REVIEW ASKED FOR A CORRECTION. Fix exactly these and change nothing else:"]
        head += [f"- {p}" for p in problems]
        head += [""]
    return "\n".join(head + [
        f"Now write the three pieces of prose in {language}, the way an academic adviser would say them "
        "to this student in person. Write your own sentences: do not paste the brief back.",
        "- answer: two to four short sentences. Say the decision in plain words first, then the reason "
        "the engine gives for it. If the engine lists several facts, make them flow; do not repeat one "
        "sentence twice.",
        "- meaning: one or two sentences on what this means for this student's situation. It is not a "
        "repeat of the answer.",
        "- next: the action lines from the brief, each on its own line and starting with '- '. Keep "
        "every step, in the same order, and keep the article and page each one names.",
        "- Keep every course code, number, article and page exactly as the brief writes them, and add "
        "none of your own.",
        "- The app prints the numbered sources under the answer by itself. The SOURCES block is there "
        "for you to check facts, not to copy: do not paste it and do not end a sentence with a citation.",
        "- Write the way you would say it out loud. Do not paste the brief back sentence by sentence.",
        "- Say the same thing the engine says: do not soften a block, do not promise anything the "
        "verdict does not give, and do not drop the reason the engine gives for it.",
        "- The ENGINE ANALYSIS block is the engine's own reasoning, printed under your answer "
        "unchanged. You may repeat a figure from it, because that is how the prose becomes "
        "specific; never recompute one, never reorder it, never contradict it, and do not try to "
        "write it out again.",
        "",
        'Reply with JSON only: {"verdict": "%s", "answer": "...", "meaning": "...", "next": "..."}' % label,
    ])


# ---------------------------------------------------------------------------
# reading the reply
# ---------------------------------------------------------------------------
_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.I)


def parse_reply(raw: str) -> Optional[dict]:
    """The JSON object in the model's reply, or None. Tolerates a fenced code block."""
    if not raw:
        return None
    text = _FENCE.sub("", raw.strip())
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _bullets(text: str) -> str:
    """The next-step lines, one bullet each, the shape the templates use."""
    lines = []
    for line in str(text).splitlines():
        line = line.strip()
        if not line:
            continue
        if not re.match(r"^(?:[-*•]|\d+[.)])\s+", line):
            line = "- " + line
        else:
            line = "- " + re.sub(r"^(?:[-*•]|\d+[.)])\s+", "", line)
        lines.append(line)
    return "\n".join(lines)


def _clean(value) -> str:
    return str(value or "").strip()


def with_verdict_line(sections: dict, text: str, lang: str) -> str:
    """A blocked answer opens with the engine's own refusal sentence, not the model's version of it.

    It is one short line, it is fixed in `i18n.py`, and it is the one place where the student reads
    the decision before the prose starts. Applying it twice is harmless, so a cached phrasing can go
    through it again.
    """
    from .i18n import t
    prefix = t(lang, "blocked_prefix").strip()
    body = _clean(text)
    if verdict_label(sections) != BLOCKED or not prefix:
        return body
    while body.startswith(prefix):        # the model sometimes repeats the engine's opening line
        body = body[len(prefix):].strip()
    return (prefix + " " + body).strip() if body else prefix


@dataclass
class Phrasing:
    """The three prose slots, checked. The verdict, the sources and the trace are not here."""
    answer: str
    meaning: str
    next: str
    label: str
    reason: str
    model: str = ""              # which model wrote it, for the badge


# ---------------------------------------------------------------------------
# the phraser
# ---------------------------------------------------------------------------
MAX_ANSWER_CHARS = 1600          # a runaway reply is a sign the model ignored the brief



# ---------------------------------------------------------------------------
# the three roles: analysis, explain, critic
# ---------------------------------------------------------------------------
ANALYSIS_SYSTEM = (
    "You are the reasoning layer of a university academic advisor. A rule engine has already "
    "computed every figure: the rules that fired, their articles, and an analysis of how they bear "
    "on each other. Your job is to decide what matters most for THIS student, in what order the "
    "engine's findings should be read, and the single first action. You never compute a number, "
    "never add a fact, never change the verdict. Use only the finding keys the engine gives you. "
    "Reply with JSON only: "
    '{"verdict": "<the label>", "order": ["<finding key>", ...], "lead": "...", "recommend": "..."}'
)

CRITIC_SYSTEM = (
    "You are a reviewing pass over an advisor's answer. You are given the engine's facts and the "
    "answer as it will be shown. Check that answer against those facts: a number, a course code, an "
    "article or a page that is not in them, a sentence that contradicts the verdict, a plan step "
    "that lost its citation, or a claim the facts do not support. If everything holds, say so and "
    "stop. If something fails, say exactly what failed and give the corrected text. Do not rewrite "
    "an answer that is already correct. Reply with JSON only: "
    '{"verdict": "ok" | "fix", "problems": ["..."], "answer": "...", "meaning": "...", "next": "..."}'
)

PROMPT_VERSION = 3           # bump when a prompt changes: it is part of the cache key
EXPLAIN_MIN_FINDINGS = 2     # an explain call earns its latency when there is an analysis to explain
EXPLAIN_MIN_CHARS = 240      # ... or when the engine's own answer is long enough to need words
CRITIC_MIN_CHARS = 700       # a long answer is worth a second look
CRITIC_ALWAYS = ("blocked",)  # a refusal is always worth a second look


def facts_hash(sections: dict) -> str:
    """The student's facts, hashed: two questions with the same facts share a cache entry."""
    payload = sections.get("payload") or {}
    return "|".join([
        json.dumps(payload.get("record") or {}, sort_keys=True, ensure_ascii=False),
        json.dumps(payload.get("stated") or [], sort_keys=True, ensure_ascii=False),
        json.dumps(payload.get("analysis_numbers") or {}, sort_keys=True, ensure_ascii=False,
                   default=str),
    ])


@dataclass
class AnalystNote:
    """What the analysis model decided: the order to read the findings in, and the first action."""
    order: list
    lead: str
    recommend: str
    label: str
    model: str = ""
    reason: str = "ok"

    def brief(self) -> str:
        bits = []
        if self.order:
            bits.append("order the findings: " + " -> ".join(self.order))
        if self.lead:
            bits.append("lead with: " + self.lead)
        if self.recommend:
            bits.append("first action: " + self.recommend)
        return "\n".join("- " + b for b in bits)


@dataclass
class Critique:
    """The reviewing pass: what it found, and whether its correction was taken."""
    status: str = "skipped"      # passed | changed | rejected | skipped | failed
    reason: str = ""
    model: str = ""
    problems: list = field(default_factory=list)
    phrasing: Optional["Phrasing"] = None


class Phraser:
    """Rewrites the three prose slots of an engine answer, or returns None to keep the templates.

    One router, three roles. The analysis role decides what leads; the explain role writes; the
    critic role reads the result back against the engine's facts. Every one of them is checked
    before its words are used, and every one of them can be absent: with no model at all the
    engine's templates answer exactly as they do offline.

    `client` keeps the older single-model construction working (one model, explain only), which is
    what the earlier tests and `CSC4103_LLM=1` with one key still use.
    """

    def __init__(self, client=None, router: Optional[RoleRouter] = None, use_cache: bool = True):
        self.single = client
        self.router = router
        self.use_cache = use_cache
        self.last_status = "idle"
        self.last_reason = "not called yet"
        self.analysis: Optional[AnalystNote] = None
        self.last_critique: Optional[Critique] = None

    # -- who answers for a role -------------------------------------------
    @property
    def configured(self) -> bool:
        return bool(self.single) or bool(self.router and self.router.available("explain"))

    def has_role(self, role: str) -> bool:
        if self.router is not None:
            return self.router.available(role)
        return role == "explain" and self.single is not None

    def _call(self, role: str, prompt: str, system: str) -> CallResult:
        if self.router is not None:
            return self.router.call(role, prompt, system=system, json_mode=True)
        if role == "explain" and self.single is not None:
            try:
                text = complete(self.single, prompt, system=system, json_mode=True)
            except LLMError as exc:
                return CallResult(role=role, error=f"call failed: {_redact(str(exc))[:160]}")
            return CallResult(role=role, text=text, tried=[self._single_name()])
        return CallResult(role=role, error=f"no model is configured for the {role} role")

    def _single_name(self) -> str:
        return getattr(self.single, "name", "model") if self.single is not None else ""

    def _model_name(self, result: CallResult) -> str:
        return result.name if result.entry else self._single_name()

    # -- the cache key: everything a phrasing depends on ------------------
    def _key(self, sections: dict, label: str, lang: str, role: str = "explain") -> str:
        payload = sections.get("payload") or {}
        return f"{role}|" + _cache_key(
            payload.get("question", ""),
            [{"citation": s, "text": ""} for s in (sections.get("sources") or [])],
            f"{PROMPT_VERSION}|{lang}|{label}|{role}|{facts_hash(sections)}"
            f"|{sections.get('answer_lead') or sections.get('answer', '')}"
            f"|{sections.get('meaning', '')}|{sections.get('next', '')}"
            f"|{sections.get('analysis_text', '')}",
            self._single_name() or "registry")

    # -- role 1: analysis --------------------------------------------------
    def analyse(self, sections: dict, lang: str = "en") -> Optional[AnalystNote]:
        """What matters most, from the engine's own findings. Never a number of its own."""
        analysis = sections.get("analysis") or {}
        findings = analysis.get("findings") or []
        if not findings or not self.has_role("analysis"):
            self.analysis = None
            return None
        label = verdict_label(sections)
        keys = [f.get("key") for f in findings]
        key = self._key(sections, label, lang, "analysis")
        if self.use_cache:
            hit = cache_get(key)
            if hit:
                note = self._validate_note(hit, sections, label, keys)
                if note is not None:
                    note.reason = "from cache (no API call)"
                    self.analysis = note
                    return note
        prompt = "\n".join([
            build_payload_text(sections),
            "",
            f"VERDICT LABEL (the engine's decision, echo it exactly): {label}",
            "",
            "FINDING KEYS THE ENGINE COMPUTED (use only these): " + ", ".join(keys),
            "",
            "Decide, for this student: which finding leads, in what order the rest should be read, "
            "and the one action to take first. Two sentences at most for `lead`, one for "
            "`recommend`. Every number, course code, article and page you use must already appear "
            "above: add none.",
            "",
            'Reply with JSON only: {"verdict": "%s", "order": %s, "lead": "...", '
            '"recommend": "..."}' % (label, json.dumps(keys, ensure_ascii=False)),
        ])
        result = self._call("analysis", prompt, ANALYSIS_SYSTEM)
        if not result.ok:
            self.analysis = None
            self.last_status, self.last_reason = "failed", result.note()
            return None
        data = parse_reply(result.text)
        note = self._validate_note(data, sections, label, keys) if data else None
        if note is None:
            self.analysis = None
            return None
        note.model = self._model_name(result)
        self.analysis = note
        if self.use_cache:
            cache_put(key, {"verdict": note.label, "order": note.order, "lead": note.lead,
                            "recommend": note.recommend})
        return note

    def _validate_note(self, data: Optional[dict], sections: dict, label: str,
                       keys: list) -> Optional[AnalystNote]:
        """The analysis model may order and frame. It may not invent, and it may not re-decide."""
        if not isinstance(data, dict):
            return None
        echoed = _clean(data.get("verdict")).upper().replace(" ", "_").replace("-", "_")
        if echoed != label:
            return None
        order = [k for k in (data.get("order") or []) if k in keys]
        lead = _clean(data.get("lead"))
        recommend = _clean(data.get("recommend"))
        if not order and not lead:
            return None
        prose = "\n".join(x for x in (lead, recommend) if x)
        if prose:
            ok, _why = check_grounded(prose, sections)
            if not ok:
                return None
            if verdict_conflict(label, prose):
                return None
            if record_conflict(sections, prose):
                return None
        return AnalystNote(order=order, lead=lead, recommend=recommend, label=label)

    # -- role 2: explain ---------------------------------------------------
    def _validate(self, data: dict, sections: dict, label: str) -> tuple:
        """(Phrasing, "") when the reply may be used, (None, why not) when it may not."""
        echoed = _clean(data.get("verdict")).upper().replace(" ", "_").replace("-", "_")
        if echoed != label:
            return None, f"the model changed the verdict ({echoed or 'no label'} instead of {label})"
        answer = _clean(data.get("answer"))
        meaning = _clean(data.get("meaning"))
        nxt = _bullets(data.get("next"))
        if not answer:
            return None, "the reply had no answer text"
        if len(answer) > MAX_ANSWER_CHARS:
            return None, f"the answer was {len(answer)} characters, over the {MAX_ANSWER_CHARS} limit"
        prose = "\n".join(x for x in (answer, meaning, nxt) if x)
        ok, why = check_grounded(prose, sections)
        if not ok:
            return None, f"guardrail rejected the model: {why}"
        conflict = verdict_conflict(label, prose)
        if conflict:
            return None, f"guardrail rejected the model: {conflict}"
        swapped = record_conflict(sections, prose)
        if swapped:
            return None, f"guardrail rejected the model: {swapped}"
        lost = plan_loss(sections.get("next") or "", nxt)
        if lost:
            return None, f"guardrail rejected the model: {lost}"
        return Phrasing(answer=with_verdict_line(sections, answer, sections.get("lang", "en")),
                        meaning=meaning or _clean(sections.get("meaning")),
                        next=nxt or _clean(sections.get("next")), label=label, reason="ok"), ""

    def explain_needed(self, sections: dict) -> bool:
        """A short answer with nothing to explain is not worth a call: the template is the answer.

        This guard belongs to the registry mode, where one question can cost three calls. A single
        configured model (`CSC4103_LLM=1` with one key) keeps phrasing every answer, which is the
        behaviour that mode has always had.
        """
        if self.router is None:
            return True
        findings = len((sections.get("analysis") or {}).get("findings") or [])
        if findings >= EXPLAIN_MIN_FINDINGS:
            return True
        return len(_clean(sections.get("answer_lead") or "")) >= EXPLAIN_MIN_CHARS

    def phrase(self, sections: dict, lang: str = "en",
               problems: Optional[list] = None) -> Optional[Phrasing]:
        if not self.has_role("explain"):
            self.last_status = "failed"
            self.last_reason = "no model is configured for the explain role"
            return None
        label = verdict_label(sections)
        key = self._key(sections, label, lang, "explain")
        if self.use_cache and not problems:
            hit = cache_get(key)
            if hit:
                got, why = self._validate(hit, sections, label)
                if got is not None:
                    got.reason = "guardrail passed (from cache, no API call)"
                    self.last_status, self.last_reason = "ok", got.reason
                    return got
                log.info("cached phrasing dropped: %s", why)
        prompt = build_prompt(sections, label, lang, self.analysis, problems)
        result = self._call("explain", prompt, PROSE_SYSTEM)
        if not result.ok:
            self.last_status, self.last_reason = "failed", result.note()
            log.warning("phrasing failed: %s", self.last_reason)
            return None
        data = parse_reply(result.text)
        if data is None:
            self.last_status = "rejected"
            self.last_reason = "guardrail rejected the model: the reply was not the JSON asked for"
            log.warning("phrasing rejected: %s", self.last_reason)
            return None
        got, why = self._validate(data, sections, label)
        if got is None:
            self.last_status, self.last_reason = "rejected", why
            log.warning("phrasing rejected: %s", why)
            return None
        got.reason = "guardrail passed"
        got.model = self._model_name(result)
        self.last_status, self.last_reason = "ok", got.reason
        if self.use_cache and not problems:
            cache_put(key, {"verdict": label, "answer": got.answer, "meaning": got.meaning,
                            "next": got.next})
        return got

    # -- role 3: critic ----------------------------------------------------
    def critic_needed(self, sections: dict, phrased: Optional[Phrasing]) -> tuple:
        """(run it?, why). The critic is a background pass, so it earns its call or it does not run."""
        if phrased is None:
            return False, "nothing was written to review"
        if not self.has_role("critic"):
            return False, "no model is registered for the critic role"
        verdict = sections.get("verdict")
        if verdict in CRITIC_ALWAYS:
            return True, f"the verdict is {verdict}"
        if len(phrased.answer) > CRITIC_MIN_CHARS:
            return True, f"the answer is {len(phrased.answer)} characters"
        return False, f"the answer is short ({len(phrased.answer)} characters) and not a refusal"

    def critique(self, sections: dict, phrased: Phrasing, lang: str = "en") -> Critique:
        run, why = self.critic_needed(sections, phrased)
        if not run:
            self.last_critique = Critique(status="skipped", reason=why)
            return self.last_critique
        label = verdict_label(sections)
        prompt = "\n".join([
            build_payload_text(sections),
            "",
            f"VERDICT LABEL: {label}",
            "",
            "THE ANSWER AS IT WILL BE SHOWN:",
            phrased.answer,
            "",
            "MEANING: " + phrased.meaning,
            "",
            "NEXT STEPS:",
            phrased.next,
            "",
            "Check that answer against the facts above. Reply with JSON only: "
            '{"verdict": "ok"} or {"verdict": "fix", "problems": ["..."], "answer": "...", '
            '"meaning": "...", "next": "..."}',
        ])
        result = self._call("critic", prompt, CRITIC_SYSTEM)
        if not result.ok:
            self.last_critique = Critique(status="failed", reason=result.note())
            return self.last_critique
        data = parse_reply(result.text)
        if not data:
            self.last_critique = Critique(status="failed", model=self._model_name(result),
                                     reason="the review was not the JSON asked for")
            return self.last_critique
        verdict = _clean(data.get("verdict")).lower()
        problems = [_clean(p) for p in (data.get("problems") or []) if _clean(p)]
        if verdict not in ("fix", "ok"):
            self.last_critique = Critique(status="failed", model=self._model_name(result),
                                     reason=f"the review said {verdict!r}")
            return self.last_critique
        if verdict == "ok":
            self.last_critique = Critique(status="passed", model=self._model_name(result),
                                     reason="the review found nothing to fix")
            return self.last_critique
        # a correction: either the corrected text, or the problems for the explain role to fix
        fix = {"verdict": label, "answer": _clean(data.get("answer")),
               "meaning": _clean(data.get("meaning")), "next": data.get("next")}
        got, why = (None, "the review gave no corrected text")
        if fix["answer"]:
            got, why = self._validate(fix, sections, label)
        if got is not None:
            got.reason = "corrected by the critic"
            got.model = self._model_name(result)
            self.last_critique = Critique(status="changed", model=self._model_name(result),
                                     reason="the critic corrected the answer", problems=problems,
                                     phrasing=got)
            return self.last_critique
        if problems:
            again = self.phrase(sections, lang, problems=problems)
            if again is not None:
                again.reason = "rewritten after the critic's correction request"
                self.last_critique = Critique(status="changed", model=self._model_name(result),
                                         reason="the critic asked for a correction and got one",
                                         problems=problems, phrasing=again)
                return self.last_critique
        self.last_critique = Critique(status="rejected", model=self._model_name(result),
                                 reason=why or "the correction did not pass the checks",
                                 problems=problems)
        return self.last_critique
