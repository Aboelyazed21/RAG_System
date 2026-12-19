"""The explanation layer: turn facts, rule outcomes and retrieved chunks into words.

Generation is template based on purpose. Every sentence that states a rule, a
number or a course fact is built from something the engine proved, and it carries
the page it came from. Nothing here may add a fact of its own: if the data does
not contain it, the composer is not allowed to say it.

Language: English is the default and the template renderer writes it in full. The
frame (headers, refusals) has an Arabic catalogue in i18n.py, and the free text is
rephrased into another language by LLMComposer - which may only change the wording,
never a number, a rule verdict or a citation. The evidence (the Arabic article text
with its English rendering and its page) is never translated away.
"""
from __future__ import annotations

import logging
import re
from typing import Optional

from . import arabic as AR
from .analysis import build_analysis
from .i18n import DEFAULT_LANG, fact_label, t
from .llm import LLMConfig, build_client
from .phrasing import Phraser

log = logging.getLogger("csc4103.llm")


def cite_hit(hit) -> str:
    return f"{hit.citation()} - {hit.chunk.get('title', '')}"


def _bullet(items: list) -> str:
    return "\n".join(f"- {i}" for i in items)


NEXT_STEPS = {
    "R2": "Register at most {cap} credit hours this semester and ask your academic adviser for a recovery plan; "
          "the warning is recorded against the semester, not the course.",
    "R3": "Drop or defer courses until you are at or below the cap for your CGPA band, then re-check the load.",
    "R4": "Add courses up to the minimum, unless fewer than 9 hours are left before graduation.",
    "R5": "Move the extra courses to a regular semester; the summer semester is capped at 9 hours.",
    "R6": "Register the missing prerequisite first, pass it, then register this course in a later semester.",
    "R7": "Field training opens at 68 passed credit hours; count your passed hours before applying.",
    "R8": "The graduation project opens at level 4 with 96 passed hours.",
    "R9": "Attendance below 75 per cent risks being barred from the final exam; speak to the course coordinator now.",
    "R10": "Close the conditions listed above before applying to graduate.",
    "R11": "Four consecutive or six total warnings mean dismissal; ask your adviser about the final-chance route "
           "in Article 21(3).",
    "R13": "Read the band on p.14 against the CGPA you are aiming for: the load cap (Art 8(1), p.8), the warning "
           "line (Art 16(5), p.14) and the graduation minimum (Art 17(1), p.16) all follow it.",
    "R14": "A course graded F, W or Abs is not passed, so it has to be studied again; the others count towards "
           "the prerequisites.",
    "R15": "Your level follows the passed hours (Art 12, p.10); tell the registry if the two disagree.",
}


_ARTICLES = None


def article_index() -> dict:
    """(article, page) -> title, so a rule's own source can be cited even when retrieval missed it."""
    global _ARTICLES
    if _ARTICLES is None:
        from .corpus import article_chunks
        _ARTICLES = {(a["article"], a["page"]): a["title"] for a in article_chunks()}
    return _ARTICLES


def rule_sources(outcomes: list) -> list:
    out = []
    for o in outcomes:
        title = article_index().get((o.article, o.page), "")
        out.append(f"p.{o.page}, Article {o.article}" + (f" - {title}" if title else ""))
    return out


def cite_source(source: str) -> str:
    """'Art 16(1), p.13' -> 'p.13, Article 16(1) - <title>', the shape the Sources panel reads."""
    m = re.match(r"Art\s+([\w().-]+),\s*p\.(\d+)", str(source or ""))
    if not m:
        return str(source or "")
    article, page = m.group(1), int(m.group(2))
    title = article_index().get((article, page), "")
    return f"p.{page}, Article {article}" + (f" - {title}" if title else "")


# ---------------------------------------------------------------------------
# the values an answer used, and where each one came from
# ---------------------------------------------------------------------------
def format_fact(item: dict, lang: str = DEFAULT_LANG) -> str:
    """One value, written the way the answer prints it."""
    field_name, value = item.get("field"), item.get("value")
    if field_name in ("cgpa", "semester_gpa"):
        return f"{float(value):.2f}"
    if field_name == "attendance":
        return f"{float(value):g}%"
    if field_name == "passed":
        n = int(value)
        if lang == "ar":
            return f"{n} مقرر"
        return f"{n} course" + ("" if n == 1 else "s")
    if field_name == "failed":
        codes = value if isinstance(value, (list, tuple, set)) else [value]
        return ", ".join(sorted(codes)) or "0"
    if field_name == "stated_grades":
        return ", ".join(f"{code} {grade}" for code, grade in sorted(dict(value).items()))
    if field_name == "semester":
        words = {"summer": ("summer", "الصيفي"), "fall": ("autumn", "الخريف"),
                 "spring": ("spring", "الربيع")}
        pair = words.get(str(value), (str(value), str(value)))
        return pair[1] if lang == "ar" else pair[0]
    if field_name == "first_semester":
        return "نعم" if lang == "ar" else "yes"
    if field_name == "field_training_done":
        if lang == "ar":
            return "متعل" if value else "مش متعمل"
        return "done" if value else "not done"
    if field_name == "average_grade":
        return str(value)
    if field_name == "target_band":
        # the band is stored by its English name, which the rule table keys on; print it in the
        # language of the answer
        if lang == "ar":
            from .rules import CLASSIFICATION
            for _low, _high, name_ar, name_en in CLASSIFICATION:
                if str(value) in (name_en, name_ar):
                    return name_ar
        return str(value)
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def fact_lines(items: list, lang: str = DEFAULT_LANG) -> list:
    """The 'values used' block: each value, and whether it came from the question or the record."""
    out = []
    for item in items or []:
        label = fact_label(lang, item.get("field", ""))
        value = format_fact(item, lang)
        source = item.get("source")
        where = (t(lang, "fact_from_question") if source == "question" else
                 t(lang, "fact_from_record") if source == "record" else
                 t(lang, "fact_from_input"))
        line = f"- {label} {value}: {where}"
        record_value = item.get("record_value")
        if source == "question" and record_value is not None:
            line += " (" + t(lang, "fact_record_says",
                             value=format_fact({**item, "value": record_value}, lang)) + ")"
        out.append(line)
    return out


def used_hits(outcomes: list, hits: list) -> list:
    """The retrieved chunks the answer actually used: the ones on the pages a rule cited."""
    pages = {o.page for o in outcomes}
    used = [h for h in hits if h.chunk.get("page") in pages]
    return used or (hits[:1] if not outcomes else [])


def _cite_identity(text: str):
    """(page, article or course) of a citation line, so the same source is listed once."""
    m = re.match(r"^p\.(\d+),\s*(?:Article|course)\s*([\w().-]+)", str(text or ""))
    if not m:
        return None
    return int(m.group(1)), m.group(2).split("(")[0].upper()


def source_list(hits: list, extra: Optional[list] = None) -> list:
    seen, out = set(), []
    for h in hits:
        key = (h.chunk["kind"], h.chunk.get("page"), h.chunk.get("article") or h.chunk.get("code"))
        if key in seen:
            continue
        seen.add(key)
        out.append(cite_hit(h))
    for e in extra or []:
        if e in out:
            continue
        ident = _cite_identity(e)
        if ident is not None and any(_cite_identity(o) == ident for o in out):
            continue
        out.append(e)
    return out


def quote_chunk(hit, lang: str = DEFAULT_LANG, graph=None) -> str:
    """A short, readable quote from a retrieved chunk, with the page it came from.

    The Arabic is the evidence and is never translated away; the English rendering
    beside it is what makes the quote readable in an English answer.
    """
    c = hit.chunk
    if lang == "ar":
        if c["kind"] == "course" and graph is not None and graph.has(c.get("code", "")):
            return AR.course_card(graph.courses[c["code"]])
        if c["kind"] == "article":
            return f"ص.{c['page']}، نص المادة: {c['text_ar']}\n\nوبالإنجليزية: {c['text_en']}"
        text = c["text"].strip().replace("\n", " ")
        if len(text) > 600:
            text = text[:600].rsplit(" ", 1)[0] + " ..."
        return f"من ص.{c['page']} (النص الأصلي إنجليزي): {text}"
    if c["kind"] == "article":
        return f"{c['text_en']}\n\nArabic, p.{c['page']}: {c['text_ar']}"
    text = c["text"].strip().replace("\n", " ")
    if len(text) > 600:
        text = text[:600].rsplit(" ", 1)[0] + " ..."
    return f"From {hit.citation()}: {text}"


def rule_meaning(outcome, facts, lang: str = DEFAULT_LANG) -> str:
    """One sentence: what this rule means for this student."""
    if lang == "ar":
        return AR.meaning(outcome.status, outcome.message, outcome.blocks)
    if outcome.status == "fail" and outcome.blocks:
        return f"This blocks the request: {outcome.message}"
    if outcome.status == "fail":
        return f"Not yet satisfied: {outcome.message}"
    if outcome.status == "warn":
        return f"Watch this: {outcome.message}"
    if outcome.status == "unknown":
        return f"I cannot finish this check: {outcome.message}"
    return outcome.message


def next_steps(outcomes: list, run, lang: str = DEFAULT_LANG) -> list:
    steps = []
    for o in outcomes:
        if o.status in ("fail", "warn", "unknown") and o.rule_id in NEXT_STEPS:
            cap = run.facts_derived.get("load_cap", {}).get("value", 12)
            if lang == "ar":
                steps.append(AR.next_step(o.rule_id, cap))
            else:
                steps.append(NEXT_STEPS[o.rule_id].format(cap=cap))
    if not steps:
        if not outcomes:
            steps.append(t(lang, "no_action_info"))
        else:
            steps.append(AR.NOTHING_TO_FIX if lang == "ar" else
                         "Nothing to fix on the rule side. Re-run the check when your CGPA or passed hours change.")
    return steps


class Composer:
    """Template composer. Deterministic, offline, and every claim traceable."""

    name = "template"

    def __init__(self, lang: str = DEFAULT_LANG):
        self.lang = lang

    def compose(self, question: str, intent: str, facts, run, hits, graph,
                graph_answer: Optional[dict] = None, relevant: Optional[set] = None,
                facts_used: Optional[list] = None, stated=None,
                analyse: bool = True, headline: Optional[set] = None) -> dict:
        lang = self.lang
        relevant = relevant if relevant is not None else {o.rule_id for o in run.outcomes}
        rel = [o for o in run.outcomes if o.rule_id in relevant]
        # The rule the question is actually about leads, whatever order the engine ran it in:
        # "what is my classification" answers with the classification, not with the load cap.
        order = {"classification": ["R13"]}.get(intent, [])
        if order:
            rel.sort(key=lambda o: (order.index(o.rule_id) if o.rule_id in order else len(order)))
        other = [o for o in run.outcomes if o.rule_id not in relevant]
        blocked = [o for o in rel if o.blocks]

        def say(o) -> str:
            return AR.message(o.message) if lang == "ar" else o.message

        # The analysis: several rules reasoned over together, computed by the engine and printed
        # as its own block. It is not handed to the model to rewrite - the figures and the order
        # are the engine's - and every line carries the article and page it rests on. A retrieval
        # answer has no rule outcomes to reason over, so it gets none.
        analysis = build_analysis(facts, run, graph, intent, stated) if analyse else None

        # A passing rule the question did not ask about is context, not an answer line: the
        # analysis says what it means there. Failures and warnings always print. When the analysis
        # already opened with the projection's band, the classification rule's own line would only
        # say it a second time, so it steps aside.
        lead_rules = set(headline) if headline is not None else set(relevant)
        printed = [o for o in rel if o.rule_id in lead_rules or o.status in ("fail", "warn", "unknown")]
        if analysis is not None and analysis.case == "projection":
            printed = [o for o in printed if o.rule_id != "R13"]

        answer_lines = []
        if graph_answer:
            answer_lines.append(graph_answer["text"])
        for o in printed:
            if o.status in ("fail", "pass", "info", "warn") and not o.blocks:
                answer_lines.append(say(o))
            elif o.blocks:
                answer_lines.append(say(o))
        if not answer_lines and hits:
            answer_lines.append(quote_chunk(hits[0], lang, graph))

        meaning = [rule_meaning(o, facts, lang) for o in printed if o.status != "info" or o.blocks]
        if intent == "classification":
            lead = [o for o in rel if o.rule_id == "R13"]
            if lead:
                first = AR.message(lead[0].message) if lang == "ar" else lead[0].message
                meaning = [first] + [m for m in meaning if m != first]
        if not meaning:
            meaning = [AR.message(o.message) if lang == "ar" else o.message for o in printed[:3]]

        used = used_hits(rel, hits)
        verdict = "blocked" if blocked else "answer"
        items = list(facts_used or [])
        analysis_text = analysis.render(lang) if analysis else ""
        lead = "\n\n".join(answer_lines).strip()
        if analysis and (analysis.lead or ("", ""))[1 if lang == "ar" else 0]:
            lead = analysis.lead[1 if lang == "ar" else 0] + ("\n\n" + lead if lead else "")
        if analysis and analysis.plan:
            next_text = "\n".join(f"- {s.text[1 if lang == 'ar' else 0]}" for s in analysis.plan)
        else:
            next_text = _bullet(next_steps(rel, run, lang))
        analysis_cites = [cite_source(c) for c in (analysis.cites() if analysis else [])]
        payload = {
            "question": question,
            "verdict": verdict,
            "language": "Arabic" if lang == "ar" else "English",
            # The student's own numbers, fixed here so the phrasing layer can check that the
            # model did not swap a value with the threshold printed beside it.
            "record": {k: v for k, v in (("cgpa", facts.cgpa), ("semester_gpa", facts.semester_gpa),
                                         ("credits_passed", facts.credits_passed),
                                         ("registered_hours", facts.registered_hours),
                                         ("attendance", facts.attendance)) if v is not None},
            # Which of those the student stated in the question, so the prose can say so.
            "stated": [{"field": i.get("field"), "value": format_fact(i, "en"),
                        "source": i.get("source")} for i in items],
            "passages": [{"citation": h.citation(), "page": h.page,
                          "text": h.chunk.get("text", "")[:1500]} for h in used],
            "rules": [{"id": o.rule_id, "title": o.title, "status": o.status, "article": o.article,
                       "page": o.page, "message": o.message,
                       "why": [f"{p.text} [{p.source}]" for p in o.premises]} for o in rel],
            # the computed analysis, so the prose may repeat its figures and the checks can see them
            "analysis": analysis.to_dict(lang) if analysis else None,
            "analysis_numbers": dict(analysis.numbers) if analysis else {},
        }
        return {
            "question": question,
            "intent": intent,
            "lang": lang,
            # `answer_lead` is the part the model may rewrite; `analysis_text` is appended after
            # it, unchanged, so the depth survives the phrasing step.
            "answer_lead": lead,
            "analysis_text": analysis_text,
            "analysis": analysis.to_dict(lang) if analysis else None,
            "answer": (lead + ("\n\n" + analysis_text if analysis_text else "")).strip(),
            "meaning": "\n".join(meaning).strip(),
            "next": next_text,
            # The citations are identifiers, not prose: they are identical in both languages, so a
            # reader can compare an Arabic answer with the English one line by line.
            "sources": source_list(used, rule_sources(rel) + analysis_cites
                                   + (graph_answer.get("citations") or [] if graph_answer else [])),
            "facts_used": items,
            "fact_lines": fact_lines(items, lang),
            "payload": payload,
            "trace": ([line for o in rel for line in AR.trace_line(o)]
                      + [f"-- {o.rule_id} (اتفحص، مش محتاج للسؤال) {o.status}: {AR.message(o.message)}"
                         for o in other]) if lang == "ar" else
                     ([line for o in rel for line in o.why_lines()]
                      + [f"-- {o.rule_id} (checked, not needed for this question) {o.status}: {o.message}"
                         for o in other]),
            "blocked": bool(blocked),
            "verdict": verdict,
            "relevant": sorted(relevant),
        }

    def render(self, sections: dict) -> str:
        lang = sections.get("lang", self.lang)
        parts = [t(lang, "answer"), sections["answer"] or t(lang, "none"), ""]
        if sections.get("fact_lines"):
            parts += [t(lang, "facts_used")] + list(sections["fact_lines"]) + [""]
        parts += [t(lang, "meaning"), sections["meaning"] or t(lang, "no_rule_applies"), "",
                  t(lang, "why")]
        parts.extend(sections["trace"] or [t(lang, "no_rule_fired")])
        parts += ["", t(lang, "next"), sections["next"], "", t(lang, "sources")]
        parts.extend(sections["sources"] or [t(lang, "none")])

        return "\n".join(parts)


class LLMComposer(Composer):
    """Models write the prose and review it; the pipeline keeps the verdict, the numbers and the trace.

    Three roles, one per job, each of which can be absent:

        analysis   decides which of the engine's findings leads, and the first action
        explain    writes the three prose slots the app shows
        critic     reads the written answer back against the engine's facts, and asks for a
                   correction only when a check fails

    Nothing else is a model's: the verdict, the numbered sources, the analysis block and the WHY
    trace are printed by `Composer.render` from the engine's own data, so they read exactly as they
    do offline, with or without a model. A phrasing that fails a check is thrown away and the
    template answer is used, which is why the app still works with no key, no network and no model.

    The badge is honest about all of it: `sections["models"]` names the model behind each role and
    what happened, and `generated_by` says whether the words on screen are a model's or the
    engine's.
    """

    name = "llm"

    def __init__(self, lang: str = DEFAULT_LANG, client=None, config: Optional[LLMConfig] = None,
                 router=None):
        super().__init__(lang)
        self.config = config or LLMConfig.from_env()
        ready, reason = self.config.ready()
        self.router = router
        self.client = (client if client is not None
                       else (build_client(self.config) if ready and router is None else None))
        self.phraser = Phraser(self.client, router=router)
        self.last_path = "template"
        self.last_reason = reason if client is None and not ready and router is None else "not called yet"
        self.badge: dict = {}

    @property
    def configured(self) -> bool:
        return self.phraser.configured

    # -- the badge --------------------------------------------------------
    def _set_badge(self, role: str, model: str, status: str, reason: str = "") -> None:
        self.badge[role] = {"model": model or "engine", "status": status, "reason": reason}

    def _badge_line(self, lang: str) -> str:
        """One line, the same facts as the badge dict, for the text surfaces."""
        parts = []
        for role in ("analysis", "explain", "critic"):
            got = self.badge.get(role)
            if not got:
                continue
            parts.append(t(lang, "badge_part", role=t(lang, f"badge_role_{role}"),
                           model=got["model"], status=t(lang, f"badge_{got['status']}")))
        return " · ".join(parts)

    def _publish_badge(self, sections: dict) -> None:
        sections["models"] = dict(self.badge)
        sections["models_note"] = self._badge_line(sections.get("lang", self.lang))

    def _template(self, sections: dict, reason: str) -> str:
        self.last_path, self.last_reason = "template", reason
        sections["generated_by"] = "template"
        sections["generated_note"] = reason
        self._publish_badge(sections)
        log.info("explanation path=template reason=%s", reason)
        return Composer.render(self, sections)

    def render(self, sections: dict) -> str:
        lang = sections.get("lang", self.lang)
        if not self.configured:
            ready, reason = self.config.ready()
            return self._template(sections, reason if self.router is None else
                                  f"no model is available for any role ({reason})")
        if sections.get("verdict") in ("unknown", "invalid", "clarify"):
            # The engine refused to answer, or refused the number it was given, or is asking for
            # the one value it needs. None of those is prose to rephrase, and a model asked to
            # word them might word them into an answer, so they stay the engine's.
            for role in ("analysis", "explain", "critic"):
                self._set_badge(role, "engine", "skipped", "the engine refused or is asking")
            return self._template(sections, "no answer to phrase: the engine refused "
                                            f"(verdict {sections.get('verdict')})")

        # 1. the analysis role: what leads, and the first action. Absent is fine.
        note = self.phraser.analyse(sections, lang)
        if note is not None:
            self._set_badge("analysis", note.model, "ok", note.reason)
        elif self.phraser.has_role("analysis"):
            self._set_badge("analysis", "engine", "failed", self.phraser.last_reason)
        else:
            self._set_badge("analysis", "engine", "skipped", "no model is registered for the role")

        # 2. the explain role, skipped when there is nothing to explain: a short answer with no
        #    analysis is already the answer, and a call for it is latency and money for nothing.
        if not self.phraser.explain_needed(sections):
            self._set_badge("explain", "engine", "skipped",
                            "the engine's answer is already short and there is no analysis to explain")
            self._set_badge("critic", "engine", "skipped", "nothing was written to review")
            return self._template(sections, "explain skipped: the engine's own answer is already "
                                            "short and there is no analysis to explain")

        phrased = self.phraser.phrase(sections, lang)
        if phrased is None:
            self._set_badge("explain", "engine", "failed", self.phraser.last_reason)
            self._set_badge("critic", "engine", "skipped", "nothing was written to review")
            return self._template(sections, self.phraser.last_reason)
        self._set_badge("explain", phrased.model or "model", "ok", phrased.reason)

        # 3. the critic role: a background review, gated so it only runs where it earns its call.
        critique = self.phraser.critique(sections, phrased, lang)
        if critique.status == "changed" and critique.phrasing is not None:
            phrased = critique.phrasing
            self._set_badge("explain", phrased.model or "model", "ok",
                            "rewritten after the review")
        self._set_badge("critic", critique.model or "engine", critique.status, critique.reason)

        # The model rewrote the lead; the analysis block it was shown is appended unchanged, so
        # the figures, the order and the citations are still the engine's.
        sections["answer"] = (phrased.answer
                              + ("\n\n" + sections["analysis_text"]
                                 if sections.get("analysis_text") else "")).strip()
        sections["meaning"] = phrased.meaning
        sections["next"] = phrased.next
        sections["generated_by"] = "model"
        sections["generated_note"] = " · ".join(x for x in (self._badge_line(lang), phrased.reason) if x)
        self.last_path, self.last_reason = "model", sections["generated_note"]
        self._publish_badge(sections)
        log.info("explanation path=model %s", sections["generated_note"])
        return Composer.render(self, sections)
