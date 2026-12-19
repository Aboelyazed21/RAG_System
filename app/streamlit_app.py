"""Streamlit interface: one question box, the answer, its citations, and the rule trace.

Run from the repository root:  streamlit run app/streamlit_app.py

Three things this file is careful about, because each one costs a demo:
  - a question is answered whether it is submitted with the Ask button or with Enter, and an empty
    box says so instead of doing nothing;
  - switching the answer language never takes the page down: the whole body is guarded, so any
    failure renders as a message in the page instead of a dead session;
  - everything the student reads, labels included, follows the chosen language.
"""
from __future__ import annotations

import html
import os
import re
import sys

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from csc4103.agent import build_agent          # noqa: E402
from csc4103.i18n import DEFAULT_LANG, t       # noqa: E402
from csc4103.rules import Facts                # noqa: E402

EXAMPLES = [
    "What are the prerequisites of AIN4102?",
    "What does CSB1101 unlock?",
    "How many credit hours can I register with a CGPA of 2.40?",
    "What do I need to graduate?",
    "Can I register for AIN4102?",
    "Can I sit the final exam with 60% attendance?",
    "What is the tuition fee for the faculty?",
]


@st.cache_resource(show_spinner="Loading the regulation, the graph and the index ...")
def get_agent():
    return build_agent()


def record_facts(cgpa, credits, hours, attendance, passed) -> Facts:
    """Only what the user filled in. An empty field stays unknown, never a guessed zero."""
    facts = Facts()
    if cgpa is not None:
        facts.cgpa = float(cgpa)
    if credits is not None:
        facts.credits_passed = int(credits)
    if hours is not None:
        facts.registered_hours = int(hours)
    if attendance is not None:
        facts.attendance = float(attendance)
    if passed and passed.strip():
        facts.passed = {c.strip().upper() for c in passed.split(",") if c.strip()}
    return facts


AR_RTL = 'dir="rtl" style="text-align:right; font-size:0.95rem; line-height:1.7; margin:0.1rem 0 0.6rem 0;"'


ARABIC_RUN = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+"
                        r"(?:[\s،؛؟.\-]+[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+)*")


def page_excerpt(text: str, limit: int = 700) -> str:
    """The page chunks are the PDF text layer: English prose with Arabic titles dropped into it.

    For reading, the Arabic runs are removed here (the Arabic evidence lives in the article chunks,
    which carry the article's own Arabic text) and the excerpt is trimmed. The page number, which is
    the evidence, is untouched.
    """
    text = ARABIC_RUN.sub(" ", text)
    text = text.replace("( )", " ").replace("()", " ")
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"^[\s–—\-·]+", "", text)
    text = text.strip()
    if len(text) > limit:
        cut = text[:limit].rsplit(" ", 1)[0]
        text = cut + " …"
    return text


def _label(text: str) -> str:
    return f'<div style="font-size:0.78rem; color:#666; margin-top:0.5rem;">{html.escape(text)}</div>'


def _ar(text: str) -> str:
    return f'<div {AR_RTL}>{html.escape(text)}</div>'


def _en(text: str) -> str:
    return f'<div style="font-size:0.92rem; line-height:1.55; margin:0.1rem 0 0.6rem 0;">{html.escape(text)}</div>'


def passage_view(chunk, graph, lang: str) -> tuple:
    """One retrieved passage, split by language: (header, list of (label, html) blocks)."""
    ar = lang == "ar"
    kind = chunk.get("kind")
    page = chunk.get("page")

    if kind == "course" and graph.has(chunk.get("code", "")):
        c = graph.courses[chunk["code"]]
        header = f"{c.code} — " + (f"ص.{c.page}" if ar else f"p.{c.page}")
        facts_en = [c.title_en]
        if c.level:
            facts_en.append(f"Level {c.level}")
        if c.semester:
            facts_en.append(f"Semester {c.semester}")
        if c.credit_h is not None:
            facts_en.append(f"{c.credit_h} credit hours")
        if c.requirement_type:
            facts_en.append(c.requirement_type)
        pre = graph.direct_prereqs(c.code)
        if pre:
            facts_en.append("Prerequisite(s): " + ", ".join(f"{p['code']} {p['title']}" for p in pre))
        blocks = []
        if c.title_ar:
            blocks.append((("العنوان بالعربي" if ar else "Arabic title"), _ar(c.title_ar)))
        blocks.append((("بيانات المقرر" if ar else "Course facts"), _en(" · ".join(facts_en))))
        return header, blocks

    if kind == "article":
        header = (f"المادة {chunk.get('article')} — ص.{page}" if ar
                  else f"Article {chunk.get('article')} — p.{page}")
        blocks = [(("نص اللائحة" if ar else "Regulation text"), _ar(chunk.get("text_ar", "")))]
        blocks.append((("الترجمة الإنجليزية" if ar else "English rendering"), _en(chunk.get("text_en", ""))))
        return header, blocks

    text = page_excerpt(chunk.get("text", ""))
    header = f"ص.{page}" if ar else f"p.{page}"
    label = "النص الأصلي من اللائحة (إنجليزي)" if ar else "Regulation text"
    return header, [(label, _en(text))]


def render_passages(ans, agent, lang: str) -> None:
    """The retrieved passages, readable: language split, short citation, scores out of the way."""
    with st.expander(t(lang, "ui_passages")):
        for h in ans.hits:
            header, blocks = passage_view(h.chunk, agent.graph, lang)
            st.markdown(f"**{header}**")
            for label, block in blocks:
                st.markdown(_label(label) + block, unsafe_allow_html=True)
        with st.expander(t(lang, "ui_passages_tech")):
            for h in ans.hits:
                st.caption(f"{h.chunk.get('id', '')} · "
                           + t(lang, "ui_score", score=h.score, coverage=f"{h.coverage:.0%}"))


def render_answer(agent, question: str, facts: Facts, lang: str) -> None:
    ans = agent.answer(question, facts, lang=lang)

    badge = {"answer": t(lang, "ui_badge_answer"),
             "blocked": t(lang, "ui_badge_blocked"),
             "unknown": t(lang, "ui_badge_unknown"),
             "invalid": t(lang, "ui_badge_invalid"),
             "clarify": t(lang, "ui_badge_clarify")}
    st.subheader(badge.get(ans.verdict, ans.verdict))
    if ans.generated_by == "model":
        st.success(f"{t(lang, 'ui_by_model')} - {ans.generated_note}.")
    else:
        st.info(f"{t(lang, 'ui_by_template')} - {ans.generated_note}.")

    sections = ans.sections
    if ans.verdict == "blocked":
        st.error(sections.get("answer", ans.text))
    elif ans.verdict in ("unknown", "clarify"):
        st.warning(sections.get("answer", ans.text))
    elif ans.verdict == "invalid":
        st.error(sections.get("answer", ans.text))
    else:
        st.success(sections.get("answer", ans.text))

    # the values this answer used, and whether each came from the question or the record
    if sections.get("fact_lines"):
        st.markdown(f"**{t(lang, 'facts_used')}**")
        for line in sections["fact_lines"]:
            st.caption(line)

    st.markdown(f"**{t(lang, 'meaning')}**")
    st.write(sections.get("meaning") or t(lang, "no_rule_applies"))

    st.markdown(f"**{t(lang, 'next')}**")
    st.write(sections.get("next") or "")

    st.markdown(f"**{t(lang, 'sources')}**")
    if sections.get("sources"):
        for s in sections["sources"]:
            st.write("- " + s)
    else:
        st.write(t(lang, "no_source"))

    with st.expander(t(lang, "why")):
        st.code("\n".join(sections.get("trace") or []) or t(lang, "no_rule_fired"), language="text")

    render_passages(ans, agent, lang)


def body() -> None:
    st.set_page_config(page_title="CSC4103 - AIDM regulation assistant", page_icon="📘", layout="centered")

    agent = get_agent()

    with st.sidebar:
        st.header("Language / اللغة")
        choice = st.radio(t("en", "ui_language") + " / " + t("ar", "ui_language"),
                          ["English", "العربية"], index=0, horizontal=True,
                          help=t("en", "ui_lang_help") + " | " + t("ar", "ui_lang_help"))
        lang = "ar" if choice == "العربية" else DEFAULT_LANG

        st.divider()
        st.header(t(lang, "ui_record"))
        st.caption(t(lang, "ui_record_caption"))
        cgpa = st.number_input(t(lang, "ui_cgpa"), 0.0, 4.0, None, 0.01, format="%.2f")
        credits = st.number_input(t(lang, "ui_credits"), 0, 200, None, 1)
        hours = st.number_input(t(lang, "ui_hours"), 0, 30, None, 1)
        attendance = st.number_input(t(lang, "ui_attendance"), 0, 100, None, 1)
        passed = st.text_input(t(lang, "ui_passed"), "")
        st.divider()
        st.caption(t(lang, "ui_graph", courses=agent.graph.counts()["courses"],
                      edges=agent.graph.counts()["edges"], chunks=len(agent.retriever.chunks)))

    if "question_box" not in st.session_state:
        st.session_state["question_box"] = ""

    # A form, so Enter submits exactly like the Ask button.
    with st.form("ask_form", clear_on_submit=False):
        question = st.text_input(t(lang, "ui_ask"), key="question_box", placeholder=EXAMPLES[0])
        col1, col2 = st.columns([1, 3])
        ask = col1.form_submit_button(t(lang, "ui_button"), type="primary")
        col2.form_submit_button(t(lang, "ui_clear"),
                                on_click=lambda: st.session_state.update(question_box=""))

    with st.expander(t(lang, "ui_examples")):
        for e in EXAMPLES:
            st.write("- " + e)

    if ask:
        if not question or not question.strip():
            st.info(t(lang, "ui_empty"))
            return
        try:
            facts = record_facts(cgpa, credits, hours, attendance, passed)
            render_answer(agent, question, facts, lang)
        except Exception as exc:                      # never a silent blank page
            st.error(f"{t(lang, 'ui_error')} {type(exc).__name__}: {exc}")
            with st.expander(t(lang, "ui_technical")):
                st.exception(exc)


def main() -> None:
    """Nothing may take the page down: a failure is shown, not raised out of the run."""
    try:
        body()
    except Exception as exc:                          # the sidebar itself, the graph, the index
        try:
            st.error(f"Startup error: {type(exc).__name__}: {exc}")
            st.exception(exc)
        except Exception:
            pass


if __name__ == "__main__":
    main()
