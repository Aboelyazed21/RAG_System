"""The checks the component must keep passing. No pytest needed: python tests/test_all.py"""
from __future__ import annotations
import os as _os
_os.environ["CSC4103_LLM"] = "0"  # tests are offline, whatever .env says
_os.environ["CSC4103_LLM_CACHE"] = "0"

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from csc4103.agent import build_agent          # noqa: E402
from csc4103.corpus import article_chunks, build_chunks, load_graph   # noqa: E402
from csc4103.rules import Facts, RuleEngine
from csc4103.stated import parse_stated    # noqa: E402

AGENT = build_agent()
GRAPH = AGENT.graph


def test_graph_counts():
    c = GRAPH.counts()
    assert c["courses"] == 104, c
    assert c["edges"] == 82, c
    assert c["dangling_codes"] == 11, c
    assert GRAPH.cycles() == [], GRAPH.cycles()


def test_every_node_carries_its_chunk_id():
    payload = GRAPH.to_dict()
    ids = {n["chunk_id"] for n in payload["nodes"]}
    assert ids == {f"course:{code}" for code in GRAPH.courses}


def test_chunks_are_unique_and_paged():
    chunks = build_chunks(GRAPH)
    assert len({c["id"] for c in chunks}) == len(chunks)
    assert sum(1 for c in chunks if c["kind"] == "course") == len(GRAPH.courses)
    for c in chunks:
        if c["kind"] == "course":
            assert c["page"], c["id"]


def test_prerequisite_answer_comes_from_the_graph():
    ans = AGENT.answer("What are the prerequisites of AIN4102?")
    assert "AIN3102" in ans.text and "AIN3104" in ans.text
    assert "p.26" in ans.text


def test_missing_prerequisite_blocks():
    ans = AGENT.answer("Can I register for AIN4102?",
                       Facts(passed={"CSB2104"}, target_course="AIN4102", registration_check=True))
    assert ans.verdict == "blocked", ans.verdict
    assert "AIN3102" in ans.text


def test_load_bands():
    for cgpa, cap in ((3.50, 21), (3.00, 21), (2.40, 18)):
        run = RuleEngine(GRAPH).run(Facts(cgpa=cgpa, registered_hours=6, asked="load"))
        assert run.facts_derived["load_cap"]["value"] == cap, (cgpa, run.facts_derived)
    # Below 2.00 the student is under probation, so Article 16(5) caps the load at 12 even
    # though the Article 8 band says 15. The trace still shows the band.
    run = RuleEngine(GRAPH).run(Facts(cgpa=1.50, registered_hours=6, asked="load"))
    assert run.facts_derived["load_cap"]["value"] == 12
    r3 = run.by_id("R3")
    assert any("15" in p.text for p in r3.premises), [p.text for p in r3.premises]


def test_probation_caps_the_load_through_chaining():
    run = RuleEngine(GRAPH).run(Facts(cgpa=1.80, registered_hours=15))
    assert run.facts_derived["load_cap"]["value"] == 12
    assert run.facts_derived["load_cap"]["rule"] == "R2"      # derived by probation, not by the band rule
    assert run.blocked


def test_summer_cap():
    run = RuleEngine(GRAPH).run(Facts(semester="summer", registered_hours=12))
    assert any(o.rule_id == "R5" and o.blocks for o in run.outcomes)


def test_attendance_blocks():
    run = RuleEngine(GRAPH).run(Facts(attendance=60))
    assert run.blocked and run.blockers[0].rule_id == "R9"


def test_graduation_needs_136_hours():
    run = RuleEngine(GRAPH).run(Facts(credits_passed=100, cgpa=2.5, semesters_completed=6,
                                      field_training_done=True, asked="graduation"))
    grad = run.by_id("R10")
    assert grad.status == "fail" and "100 of 136" in grad.message


def test_unknown_question_is_refused():
    ans = AGENT.answer("What is the tuition fee for the faculty?")
    assert ans.verdict == "unknown", ans.verdict
    assert "I do not know" in ans.text


def test_unknown_course_is_not_invented():
    ans = AGENT.answer("What are the prerequisites of CSC9999?")
    assert "CSC9999" in ans.text
    assert ans.verdict == "unknown", ans.verdict


def test_article_chunks_carry_a_page():
    for a in article_chunks():
        assert isinstance(a["page"], int) and 1 <= a["page"] <= 60


def test_evaluation_scenarios_pass():
    from csc4103.evaluate import SCENARIOS, _facts
    for s in SCENARIOS:
        ans = AGENT.answer(s["question"], _facts(s["facts"]))
        assert ans.verdict == s["verdict"], (s["id"], ans.verdict)
        for m in s["must"]:
            assert m.lower() in ans.text.lower(), (s["id"], m)


def test_english_is_the_default_language():
    ans = AGENT.answer("What do I need to graduate?")
    assert "Answer" in ans.text and "Sources" in ans.text
    assert "الإجابة" not in ans.text


def test_language_switch_changes_the_frame_not_the_evidence():
    en = AGENT.answer("What does Article 10 say about withdrawing from a course?", lang="en")
    ar = AGENT.answer("What does Article 10 say about withdrawing from a course?", lang="ar")
    assert "الإجابة" in ar.text and "المصادر" in ar.text      # the frame is Arabic
    assert ar.citations == en.citations                       # the citations do not move
    assert ar.verdict == en.verdict                           # the verdict does not change with language
    assert [l.split()[0] for l in ar.sections["trace"] if l[:1].isalpha() or l[:1] == "R"] \
        == [l.split()[0] for l in en.sections["trace"] if l[:1].isalpha() or l[:1] == "R"]
    assert "المادة (10)" in ar.text and "المادة (10)" in en.text   # the Arabic evidence survives in both
    assert "because" not in ar.text                           # the Arabic trace is Arabic


def test_llm_composer_is_the_documented_hook():
    from csc4103.explain import LLMComposer
    c = LLMComposer(lang="ar")            # no client configured
    assert c.configured is False
    assert "الإجابة" in c.render({"answer": "x", "meaning": "y", "next": "z", "sources": [],
                                 "trace": [], "lang": "ar"})


LABEL_RE = __import__("re").compile(r"VERDICT LABEL[^:]*:\s*(\w+)")


def json_reply(answer="", meaning="", next_="", verdict=None):
    """A reply in the shape the phraser asks for. `verdict=None` echoes the label in the prompt."""
    import json
    return json.dumps({"verdict": verdict, "answer": answer, "meaning": meaning, "next": next_},
                      ensure_ascii=False)


class StubClient:
    """Stands in for the provider. Counts calls so the retry can be checked.

    It answers in the JSON shape `phrasing.py` asks for. When `text` is given it is
    returned as-is, so a test can send a malformed or a disobedient reply.
    """

    def __init__(self, text="", exc=None, answer="", meaning="", next_="", verdict=None):
        self.text = text
        self.exc = exc
        self.parts = {"answer": answer, "meaning": meaning, "next": next_, "verdict": verdict}
        self.name = "stub"
        self.calls = 0
        self.prompt = ""
        self.system = ""

    def _once(self, prompt, system=None, json_mode=False):
        self.calls += 1
        self.prompt = prompt
        self.system = system or ""
        if self.exc:
            raise self.exc
        if self.text:
            return self.text
        m = LABEL_RE.search(prompt)
        label = self.parts["verdict"] or (m.group(1) if m else "")
        return json_reply(self.parts["answer"], self.parts["meaning"], self.parts["next"], label)


def _llm_agent(client, lang="en"):
    from csc4103.explain import LLMComposer
    from csc4103.llm import LLMConfig
    cfg = LLMConfig(enabled=True, provider="openai", model="stub-model", api_key="test-key",
                    base_url="http://localhost:9999/v1", timeout=1)
    return build_agent(composer=LLMComposer(lang=lang, client=client, config=cfg))


def test_llm_writes_the_explanation():
    stub = StubClient(answer="Graduation needs 136 credit hours and a CGPA of at least 2.00. See p.16.",
                      meaning="You are short of the hours the article asks for.", next_="Check your passed hours on p.16.")
    ans = _llm_agent(stub).answer("What do I need to graduate?")
    assert ans.generated_by == "model", ans.generated_note
    assert "Graduation needs 136" in ans.text
    assert ans.verdict == "answer"
    assert stub.calls == 1
    assert "QUESTION: What do I need to graduate?" in stub.prompt      # grounded payload only
    assert "R10" in stub.prompt and "p.16" in stub.prompt
    assert stub.system and "JSON" in stub.system                       # the writing contract


def test_phrased_prose_reaches_the_answer_sections():
    """The web API and the Streamlit app print sections["answer"], so the phrasing must land there."""
    stub = StubClient(answer="Graduation needs 136 credit hours and a CGPA of at least 2.00.",
                      meaning="You are short of the requirement.", next_="Count your passed hours.")
    ans = _llm_agent(stub).answer("What do I need to graduate?")
    assert ans.generated_by == "model", ans.generated_note
    assert ans.sections["answer"].startswith("Graduation needs 136")
    assert ans.sections["meaning"].startswith("You are short")
    assert ans.sections["next"].startswith("- Count your passed hours")
    assert "Graduation needs 136" in ans.text


def test_model_mode_keeps_the_engine_sources_and_trace():
    stub = StubClient(answer="Graduation needs 136 credit hours and a CGPA of at least 2.00. See p.16.")
    ans = _llm_agent(stub).answer("What do I need to graduate?")
    offline = build_agent().answer("What do I need to graduate?")
    assert ans.generated_by == "model", ans.generated_note
    assert "Sources" in ans.text and "p.16" in ans.text       # citations are the engine's, never the model's
    assert "Why (rule trace)" in ans.text and "R10" in ans.text
    assert "guardrail passed" in ans.generated_note
    # the verdict, the numbered sources and the WHY trace are byte for byte the offline ones
    assert ans.verdict == offline.verdict
    assert ans.citations == offline.citations
    assert ans.trace == offline.trace


def test_llm_inventing_a_course_code_is_rejected():
    stub = StubClient(answer="Take CSC9999 first, then you can graduate with 136 hours.")
    ans = _llm_agent(stub).answer("What do I need to graduate?")
    assert ans.generated_by == "template"
    assert "CSC9999" in ans.generated_note and "guardrail" in ans.generated_note
    assert "CSC9999" not in ans.text


def test_llm_inventing_a_number_is_rejected():
    stub = StubClient(answer="You need 150 credit hours with a CGPA of at least 2.00.")
    ans = _llm_agent(stub).answer("What do I need to graduate?")
    assert ans.generated_by == "template" and "150" in ans.generated_note


def test_llm_timeout_falls_back_after_retries():
    import csc4103.llm as L
    from csc4103.llm import LLMError
    waits = []
    L._sleep = waits.append
    stub = StubClient(exc=LLMError("timed out"))
    ans = _llm_agent(stub).answer("What do I need to graduate?")
    assert ans.generated_by == "template"
    assert "call failed" in ans.generated_note
    L._sleep = __import__("time").sleep
    assert stub.calls == 4 and waits == [1, 2, 4]   # backoff 1s, 2s, 4s, then offline


def test_llm_key_rotation_on_429():
    import csc4103.llm as L
    pool = L.KeyPool(["k1", "k2", "k1"])
    assert pool.keys == ["k1", "k2"] and pool.pick() == "k1"
    pool.cool_down("k1")
    assert pool.pick() == "k2"
    pool.cool_down("k2")
    assert pool.pick() is None                      # all cooling: caller goes offline


def test_llm_answer_cache_avoids_second_call():
    import csc4103.llm as L, tempfile, os
    old = (L.CACHE_PATH, os.environ.get("CSC4103_LLM_CACHE"))
    L.CACHE_PATH = os.path.join(tempfile.mkdtemp(), "c.json"); os.environ["CSC4103_LLM_CACHE"] = "1"
    try:
        passages = [{"citation": "p.1", "cite_short": "ص.1", "text": "AIN3101 has 3 credit hours in the plan."}]
        class C:
            name = "t"; n = 0
            def _once(self, prompt, system=None, json_mode=False):
                C.n += 1
                return 'ANSWER: AIN3101 has 3 credit hours [1]\nQUOTES:\n[1] "AIN3101 has 3 credit hours in the plan"'
        a = L.phrase_from_passages(C(), "hours of AIN3101?", passages)
        b = L.phrase_from_passages(C(), "hours of AIN3101?", passages)
        assert a[0] == "ok" and b[0] == "ok" and C.n == 1 and "cache" in b[2]
    finally:
        L.CACHE_PATH = old[0]; os.environ["CSC4103_LLM_CACHE"] = old[1] or "0"


def test_llm_without_a_key_falls_back():
    from csc4103.explain import LLMComposer
    from csc4103.llm import LLMConfig
    cfg = LLMConfig.from_env({"CSC4103_LLM": "1"})     # switched on, no key
    composer = LLMComposer(config=cfg)
    assert composer.client is None and composer.configured is False
    ans = build_agent(composer=composer).answer("What do I need to graduate?")
    assert ans.generated_by == "template"
    assert "API key" in ans.generated_note


def test_model_cannot_change_the_verdict():
    facts = Facts(passed={"CSB2104"}, target_course="AIN4102", registration_check=True)
    # 1. it answers "yes" and also says so in the echoed label
    stub = StubClient(answer="Yes, you are allowed to register AIN4102 now.", verdict="ALLOWED")
    ans = _llm_agent(stub).answer("Can I register for AIN4102?", facts)
    assert ans.verdict == "blocked"                    # the pipeline decides, not the model
    assert ans.generated_by == "template"              # and its words are not used
    assert "you are allowed" not in ans.text.lower()
    assert "changed the verdict" in ans.generated_note
    # 2. it echoes the right label and then contradicts it in the prose
    stub = StubClient(answer="You can register AIN4102 now, the prerequisites are done.")
    ans = _llm_agent(stub).answer("Can I register for AIN4102?", facts)
    assert ans.verdict == "blocked" and ans.generated_by == "template"
    assert "says yes" in ans.generated_note
    assert "You can register" not in ans.text


def test_model_reply_that_is_not_json_falls_back():
    stub = StubClient(text="Sure! Graduation needs 136 credit hours.")
    ans = _llm_agent(stub).answer("What do I need to graduate?")
    assert ans.generated_by == "template" and "not the JSON" in ans.generated_note


def test_a_refusal_is_never_sent_to_the_model():
    stub = StubClient(answer="Graduation needs 136 credit hours.")
    ans = _llm_agent(stub).answer("What are the prerequisites of XYZ9999?")
    assert ans.verdict == "unknown", ans.verdict
    assert stub.calls == 0 and ans.generated_by == "template"
    assert "engine refused" in ans.generated_note


def test_a_refusal_in_retrieval_mode_is_not_sent_either():
    stub = StubClient(answer="The fee is 5000 pounds.")
    ans = _llm_agent(stub).answer("What is the tuition fee for the faculty?")
    assert ans.verdict == "unknown" and ans.sections.get("mode") == "retrieval"
    assert stub.calls == 0                       # nothing to rephrase, and no chance to guess
    assert "I do not know" in ans.text


def test_model_cannot_turn_a_retrieved_answer_into_a_refusal():
    stub = StubClient(text="NOT_IN_REGULATION")
    ans = _llm_agent(stub).answer("What does Article 10 say about withdrawing from a course?")
    assert ans.verdict == "answer"               # the engine matched the passage, the model does not decide
    assert ans.citations                        # and the sources stay
    assert "the engine's answer stands" in ans.generated_note


def test_model_cannot_swap_the_students_number_with_the_threshold():
    """Both numbers are in the brief; only one of them is the student's."""
    stub = StubClient(answer="Your attendance is 75 per cent, so you meet the requirement.")
    ans = _llm_agent(stub).answer("How much attendance do I need?", Facts(attendance=92))
    assert ans.generated_by == "template", ans.generated_note
    assert "attendance 75" in ans.generated_note
    ok = StubClient(answer="Your attendance is 92 per cent, above the 75 per cent the article asks for.")
    ans = _llm_agent(ok).answer("How much attendance do I need?", Facts(attendance=92))
    assert ans.generated_by == "model", ans.generated_note


def test_phrasing_is_cached_and_rechecked():
    import csc4103.llm as L, tempfile, os
    old = (L.CACHE_PATH, os.environ.get("CSC4103_LLM_CACHE"))
    L.CACHE_PATH = os.path.join(tempfile.mkdtemp(), "c.json")
    os.environ["CSC4103_LLM_CACHE"] = "1"
    try:
        stub = StubClient(answer="Graduation needs 136 credit hours and a CGPA of at least 2.00.")
        agent = _llm_agent(stub)
        first = agent.answer("What do I need to graduate?")
        second = agent.answer("What do I need to graduate?")
        assert first.generated_by == "model" and second.generated_by == "model"
        assert stub.calls == 1, stub.calls                       # the second answer came from the cache
        assert "from cache" in second.generated_note
        assert first.sections["answer"] == second.sections["answer"]
    finally:
        L.CACHE_PATH = old[0]
        os.environ["CSC4103_LLM_CACHE"] = old[1] or "0"



def test_course_hours_question_is_not_a_load_question():
    agent = build_agent()
    ans = agent.answer("How many credit hours is AIN3101?")
    assert ans.intent == "general", ans.intent
    assert "3 credit hours" in ans.text, ans.text[:200]
    load = agent.answer("How many credit hours can I register for with a CGPA of 2.40?")
    assert load.intent == "load", load.intent

def test_arabic_answer_is_arabic_without_a_model():
    agent = build_agent()
    ans = agent.answer("Can I register for AIN4102", Facts(cgpa=2.40, credits_passed=33), lang="ar")
    assert ans.generated_by == "template"           # no model involved
    assert "المتطلبات السابقة" in ans.text, ans.text[:200]
    assert "cannot be registered" not in ans.text and "What this means" not in ans.text
    assert "ص.26" in ans.text                       # the page reference is untouched
    blocked = agent.answer("Can I register 15 hours with a CGPA of 1.99?",
                           Facts(cgpa=1.99, registered_hours=15), lang="ar")
    assert blocked.verdict == "blocked", blocked.verdict
    assert "مش أقدر أقول أيوه" in blocked.text or "ممنوع" in blocked.text or "بيمنع" in blocked.text
    english = agent.answer("Can I register for AIN4102", Facts(cgpa=2.40), lang="en")
    assert "The direct prerequisites" in english.text   # English is unchanged


# ---------------------------------------------------------------------------
# what-if questions: facts the student states, and the values the regulation cannot hold
# ---------------------------------------------------------------------------
def _record_facts():
    """The demo record as the web server hands it over: every value marked as the record's."""
    f = Facts(cgpa=2.40, credits_passed=85, registered_hours=18, attendance=92.0, level=3,
              passed={"CSB1101", "CSB2104", "AIN3102"})
    f.sources = {k: "record" for k in ("cgpa", "credits_passed", "registered_hours",
                                       "attendance", "level", "passed")}
    return f


def test_stated_gpa_is_read_in_arabic_and_english():
    from csc4103.stated import parse_stated
    for question, value in (("معدلي ٣٫٠ إيه تقديري؟", 3.0), ("my GPA is 3.0, what is my classification?", 3.0),
                            ("معدلي 3 إيه تقديري؟", 3.0), ("My CGPA is 2.5 — what is my classification?", 2.5)):
        stated = parse_stated(question)
        assert stated.get("cgpa") == value, (question, stated.values)


def test_classification_bands_are_the_printed_table():
    from csc4103.rules import classification_for
    expected = [(3.90, "ممتاز", "Excellent"), (3.50, "ممتاز", "Excellent"),
                (3.49, "جيد جدا", "Very good"), (3.00, "جيد جدا", "Very good"),
                (2.99, "جيد", "Good"), (2.50, "جيد", "Good"),
                (2.49, "مقبول", "Pass"), (2.00, "مقبول", "Pass"),
                (1.99, "ضعيف", "Weak"), (1.00, "ضعيف", "Weak"),
                (0.99, "ضعيف جدا", "Very weak")]
    for cgpa, name_ar, name_en in expected:
        band = classification_for(cgpa)
        assert (band["name_ar"], band["name_en"]) == (name_ar, name_en), (cgpa, band)


def test_stated_gpa_answers_with_the_classification_and_its_page():
    ans = AGENT.answer("معدلي 3.0، إيه تقديري؟", lang="ar")
    assert ans.verdict == "answer" and ans.intent == "classification", (ans.verdict, ans.intent)
    assert "جيد جدا" in ans.text and "Very good" in ans.text
    assert any("p.14, Article 16(3)" in c for c in ans.citations), ans.citations
    assert any(o.rule_id == "R13" for o in ans.run.outcomes)
    r13 = ans.run.by_id("R13")
    assert r13.page == 14 and r13.article == "16(3)"
    assert "3.00" in ans.text and "2.00" in ans.text          # the band and the warning line
    assert "من سؤالك" in ans.text                              # and where the number came from


def test_stated_gpa_overrides_the_record_for_that_answer_only():
    facts = _record_facts()
    ans = AGENT.answer("my GPA is 3.0, what is my classification?", facts=facts)
    assert ans.facts.cgpa == 3.0, ans.facts.cgpa               # the question wins
    assert facts.cgpa == 2.40                                  # the record is untouched
    assert "Very good" in ans.text and "Pass" not in ans.sections["answer"]
    assert "stated in your question" in ans.text
    assert "your record says 2.40" in ans.text                 # and it says which is which
    assert "credit hours passed 85: from the demo record" in ans.text


def test_a_value_the_regulation_cannot_hold_is_rejected():
    ans = AGENT.answer("my GPA is 4.5, what is my classification?")
    assert ans.verdict == "invalid", ans.verdict
    assert "4.5" in ans.text and "4.00" in ans.text and "p.13" in ans.text
    assert "Art 16(1), p.13" in ans.text
    assert ans.citations == ["p.13, Article 16(1) - Grade points, percentages and the pass line"]
    assert ans.run is None                                     # no rule ran on it
    assert "مقبول" not in ans.text and "ممتاز" not in ans.text   # and nothing was classified


def test_credits_above_the_degree_are_rejected():
    ans = AGENT.answer("I passed 150 credit hours, what level am I?")
    assert ans.verdict == "invalid", ans.verdict
    assert "150" in ans.text and "136" in ans.text and "p.16" in ans.text


def test_a_missing_value_is_asked_for_not_guessed():
    ans = AGENT.answer("What is my classification?")
    assert ans.verdict == "clarify", ans.verdict
    assert ans.text.count("?") == 1, ans.text                  # one short question
    assert "CGPA" in ans.sections["answer"]
    assert ans.citations and "p.14, Article 16(3)" in ans.citations[0]


def test_stated_passed_courses_are_the_only_ones_checked():
    ans = AGENT.answer("I passed CSB2104 and AIN3102. Can I register for AIN4102?")
    assert ans.verdict == "blocked", ans.verdict
    assert "AIN3104" in ans.text and "AIN4102" in ans.text
    assert ans.facts.passed == {"CSB2104", "AIN3102"}          # not the record's list
    assert "stated in your question" in ans.text
    ok = AGENT.answer("I passed CSB2104, AIN3102 and AIN3104. Can I register for AIN4102?")
    assert ok.verdict == "answer" and "All 2 direct prerequisites" in ok.text


def test_a_stated_grade_is_read_against_the_grade_table():
    ans = AGENT.answer("I got a C in CSB2104. Can I register AIN3102?")
    r14 = ans.run.by_id("R14")
    assert r14 is not None and r14.page == 13 and r14.article == "16(1)"
    assert "2.40 points" in ans.text and "p.13" in ans.text
    failed = AGENT.answer("I got an F in CSB2104. Can I register AIN3102?")
    assert failed.verdict == "blocked", failed.verdict
    assert "CSB2104" in failed.text


def test_stated_credits_reach_the_field_training_rule():
    ans = AGENT.answer("عدّيت 120 ساعة، ينفع أدخل التدريب الميداني؟", lang="ar")
    assert ans.facts.credits_passed == 120
    r7 = ans.run.by_id("R7")
    assert r7 is not None and r7.status == "pass" and r7.page == 10
    assert "68" in ans.text


def test_a_stated_semester_and_load_reach_the_summer_cap():
    ans = AGENT.answer("I am registering 21 hours in the summer semester, is that allowed?")
    assert ans.facts.semester == "summer" and ans.facts.registered_hours == 21
    assert ans.verdict == "blocked", ans.verdict
    r5 = ans.run.by_id("R5")
    assert r5 is not None and r5.page == 8 and r5.article == "8(2)"


def test_stated_number_is_kept_by_the_guardrail():
    """The model may not swap the number the student stated for the record's number."""
    stub = StubClient(answer="Your CGPA is 2.40, which puts you in the مقبول band.")
    ans = _llm_agent(stub).answer("my GPA is 3.0, what is my classification?")
    assert ans.generated_by == "template", ans.generated_note
    assert "guardrail" in ans.generated_note
    good = StubClient(answer="Your CGPA of 3.00 puts you in the جيد جدا (Very good) band, above the 2.00 line.")
    ans = _llm_agent(good).answer("my GPA is 3.0, what is my classification?")
    assert ans.generated_by == "model", ans.generated_note
    assert "VALUES THE STUDENT STATED IN THIS QUESTION" in good.prompt


def test_a_rejected_value_and_a_question_never_reach_the_model():
    stub = StubClient(answer="CGPA 4.5 is fine, you are ممتاز.")
    ans = _llm_agent(stub).answer("my GPA is 4.5, what is my classification?")
    assert ans.verdict == "invalid" and stub.calls == 0
    stub = StubClient(answer="Your CGPA is 3.00.")
    ans = _llm_agent(stub).answer("What is my classification?")
    assert ans.verdict == "clarify" and stub.calls == 0


def test_record_values_are_marked_as_the_records():
    ans = AGENT.answer("What is my classification?", facts=_record_facts())
    assert "CGPA 2.40: from the demo record" in ans.text
    assert "stated in your question" not in ans.text
    assert ans.verdict == "answer" and "مقبول" in ans.text


# ---------------------------------------------------------------------------
# the analysis layer: several rules reasoned over together, every number computed
# ---------------------------------------------------------------------------
def test_bare_cgpa_question_leads_with_the_classification():
    """The bug the student hit: "معدلي 3" answered with the load cap instead of the band."""
    for question, name_ar in (("معدلي 3", "جيد جدا"), ("معدلي 2.5", "جيد"),
                              ("my GPA is 3.2", "جيد جدا"), ("إيه تقديري؟", "مقبول")):
        ans = AGENT.answer(question, facts=_record_facts())
        assert ans.intent == "classification", (question, ans.intent)
        assert ans.verdict == "answer", (question, ans.verdict)
        assert name_ar in ans.text, (question, name_ar, ans.text[:200])
        # the band is the answer, and the load cap is a consequence underneath it
        first = ans.sections["answer"].splitlines()[0]
        assert "CGPA" in first, (question, first)
        assert any("p.14, Article 16(3)" in c for c in ans.citations), (question, ans.citations)
        assert "load cap" in ans.sections["answer"] or "الحد الأقصى للساعات" in ans.sections["answer"], question


def test_a_bare_cgpa_is_stated_and_overrides_the_record():
    ans = AGENT.answer("معدلي 3", facts=_record_facts(), lang="ar")
    assert ans.facts.cgpa == 3.0
    assert "من سؤالك" in ans.text and "2.40" in ans.text      # the record's value is named beside it


def test_the_registration_analysis_synthesises_several_rules():
    ans = AGENT.answer("I passed CSB2104 and AIN3102. Can I register for AIN4102?", facts=_record_facts())
    analysis = ans.sections["analysis"]
    assert analysis and analysis["case"] == "registration", analysis
    keys = [f["key"] for f in analysis["findings"]]
    assert "interaction" in keys and "chain" in keys and "numbers" in keys, keys
    joined = " ".join(line for f in analysis["findings"] for line in f["lines"])
    assert "Art 9(5), p.8" in joined          # the prerequisite rule
    assert "Art 8(1), p.8" in joined          # the load cap, in the same answer
    assert "Art 17(1), p.16" in joined        # and the graduation clock
    assert "51" in joined                     # 136 - 85, computed


def test_the_blocking_chain_names_what_else_the_gap_holds_shut():
    ans = AGENT.answer("I passed CSB2104 and AIN3102. Can I register for AIN4102?", facts=_record_facts())
    chain = next(f for f in ans.sections["analysis"]["findings"] if f["key"] == "chain")
    text = " ".join(chain["lines"])
    assert "AIN3104" in text and "AIN3205" in text     # both courses the missing one gates
    assert "opens 2 course" in text, text


def test_the_plan_is_ordered_and_every_step_cites_its_article():
    ans = AGENT.answer("I passed CSB2104 and AIN3102. Can I register for AIN4102?", facts=_record_facts())
    steps = [l for l in ans.sections["next"].splitlines() if l.strip().startswith("- ")]
    assert len(steps) >= 2, steps
    assert "AIN3104" in steps[0], steps[0]             # the prerequisite comes first
    for step in steps:
        assert "Art " in step and "p." in step, step


def test_the_projection_shows_its_arithmetic():
    ans = AGENT.answer("If I take 12 more hours and get a B average, what is my CGPA and does my "
                       "classification change?", facts=_record_facts())
    analysis = ans.sections["analysis"]
    assert analysis["case"] == "projection", analysis["case"]
    assert abs(analysis["numbers"]["projected_cgpa"] - 2.4742) < 1e-4, analysis["numbers"]
    assert "(2.40 x 85 + 3.00 x 12) / 97 = 2.47" in ans.text, ans.text[:600]
    assert "does not change" in ans.text                  # 2.47 is still مقبول
    assert "3.21" in ans.text                             # the average the next band needs


def test_the_cgpa_the_next_band_needs_is_solved_from_the_table():
    ans = AGENT.answer("What CGPA do I need to reach the next classification band?", facts=_record_facts())
    numbers = ans.sections["analysis"]["numbers"]
    assert numbers["next_band_low"] == 2.50, numbers
    assert numbers["min_hours_at_max"] == 6, numbers       # (85 * 0.10) / (4.00 - 2.50), rounded up
    assert "4.00" in ans.text and "p.13" in ans.text       # the top of the printed table


def test_a_target_the_scale_cannot_reach_says_how_many_hours_it_takes():
    ans = AGENT.answer("my CGPA is 2.40, if I take 3 more hours at an A average can I reach 3.50?",
                       facts=_record_facts())
    numbers = ans.sections["analysis"]["numbers"]
    assert numbers.get("needed_average", 0) > 4.00, numbers
    assert numbers["min_hours_at_max"] > 3, numbers
    assert "4.00" in ans.text


def test_the_load_cap_case_names_the_excess_and_the_drop_deadline():
    ans = AGENT.answer("I am registering 21 hours with a CGPA of 2.40, is that allowed?",
                       facts=_record_facts())
    assert ans.verdict == "blocked", ans.verdict
    assert ans.sections["analysis"]["numbers"]["excess_hours"] == 3
    assert "Art 10(1), p.9" in ans.sections["next"]        # the regulation's own deadline
    assert "Art 10(2), p.9" in ans.sections["next"]        # and what is left after it


def test_graduation_progress_counts_the_hours_left_and_every_condition():
    ans = AGENT.answer("I passed 120 hours, my CGPA is 2.60, I finished 6 semesters and my field "
                       "training, can I graduate?", facts=_record_facts())
    analysis = ans.sections["analysis"]
    assert analysis["case"] == "graduation", analysis["case"]
    assert analysis["numbers"]["remaining_hours"] == 16
    assert analysis["numbers"]["semesters_left"] == 1
    every_line = " ".join(l for f in analysis["findings"] for l in f["lines"])
    assert "136 - 120 = 16" in every_line, every_line
    inter = " ".join(analysis["findings"][0]["lines"])
    assert "regular semesters" in inter, inter              # Article 17(3) is checked too
    assert ans.verdict == "blocked"


def test_a_value_nobody_gave_is_named_not_guessed():
    ans = AGENT.answer("What do I need to graduate?", facts=_record_facts())
    unknowns = ans.sections["analysis"]["unknowns"]
    assert unknowns, ans.sections["analysis"]
    assert any("semester" in u["text"] for u in unknowns), unknowns


def test_the_analysis_never_runs_on_a_refusal_or_a_question():
    assert AGENT.answer("my GPA is 4.7, what is my classification?").sections["analysis"] is None
    assert AGENT.answer("What is my classification?").sections["analysis"] is None
    assert AGENT.answer("What is the tuition fee for the faculty?").sections["analysis"] is None


def test_the_analysis_is_arabic_in_an_arabic_answer():
    ans = AGENT.answer("معدلي 3، إيه تقديري؟", facts=_record_facts(), lang="ar")
    analysis = ans.sections["analysis"]
    assert analysis["findings"], analysis
    text = " ".join([f["title"] for f in analysis["findings"]]
                    + [l for f in analysis["findings"] for l in f["lines"]])
    assert "إزاي القواعد" in text
    assert "because" not in ans.text and "How the rules interact" not in ans.text
    assert "المادة" in text and "Art " not in text          # citations read Arabic inside Arabic


def test_the_model_rewrites_the_prose_and_not_the_analysis():
    stub = StubClient(answer="No: AIN4102 waits on AIN3104, and until you pass it the course stays shut.",
                      meaning="One semester of catch-up stands between you and the course.",
                      next_=AGENT.answer("I passed CSB2104 and AIN3102. Can I register for AIN4102?",
                                         facts=_record_facts()).sections["next"])
    ans = _llm_agent(stub).answer("I passed CSB2104 and AIN3102. Can I register for AIN4102?",
                                  facts=_record_facts())
    assert ans.generated_by == "model", ans.generated_note
    assert ans.sections["answer"].startswith("I cannot say yes to this. No: AIN4102 waits")
    assert ans.sections["analysis_text"] in ans.sections["answer"]     # the analysis survived verbatim
    assert "ENGINE ANALYSIS" in stub.prompt                            # and the model saw it as fixed


def test_the_model_cannot_mangle_the_plan():
    stub = StubClient(answer="No: AIN4102 waits on AIN3104.", meaning="One semester of catch-up.",
                      next_="- Register AIN3104 first.")
    ans = _llm_agent(stub).answer("I passed CSB2104 and AIN3102. Can I register for AIN4102?",
                                  facts=_record_facts())
    assert ans.generated_by == "template", ans.generated_note
    assert "lost steps" in ans.generated_note


def test_the_analysis_does_not_change_a_verdict():
    """The verdict is still the engine's: the analysis explains, it never decides."""
    blocked = AGENT.answer("Can I register 15 hours with a CGPA of 1.99?", facts=_record_facts())
    assert blocked.verdict == "blocked" and blocked.sections["analysis"]["case"] == "load"
    allowed = AGENT.answer("How many hours can I register with a CGPA of 2.40?", facts=_record_facts())
    assert allowed.verdict == "answer" and allowed.sections["analysis"]["case"] == "load"


# ---------------------------------------------------------------------------
# numbers written in words
# ---------------------------------------------------------------------------
def test_a_spoken_cgpa_is_read_as_a_cgpa():
    for question, want in (("معدلي ثلاثة ونص", 3.5), ("اتنين فاصلة خمسة", 2.5),
                           ("my gpa is three point five", 3.5), ("my gpa is two and a half", 2.5),
                           ("معدلي تلاتة", 3.0)):
        facts = parse_stated(question)
        assert facts.get("cgpa") == want, (question, facts.values)


def test_a_spoken_number_of_hours_is_read_as_hours():
    facts = parse_stated("عديت مية وعشرين ساعة، ينفع أدخل التدريب الميداني؟")
    assert facts.get("credits_passed") == 120, facts.values
    assert "cgpa" not in facts.values


def test_an_ambiguous_spoken_number_asks_instead_of_guessing():
    facts = parse_stated("تلاتة")
    assert "cgpa" not in facts.values and facts.ambiguous, facts.values
    ans = AGENT.answer("تلاتة", lang="ar")
    assert ans.verdict == "clarify", ans.verdict
    assert "CGPA" in ans.text


def test_a_spoken_cgpa_answers_with_the_classification():
    ans = AGENT.answer("معدلي ثلاثة ونص", lang="ar")
    assert ans.intent == "classification" and ans.verdict == "answer"
    assert "3.50" in ans.text and "ممتاز" in ans.text      # 3.50 is the top band, not جيد جدا
    assert "Article 16(3)" in " ".join(ans.citations)


# ---------------------------------------------------------------------------
# the model registry: three roles, fallback, cost guards, and the badge
# ---------------------------------------------------------------------------
REG_Q = "I passed CSB2104 and AIN3102. Can I register for AIN4102?"
REC = Facts(credits_passed=85, cgpa=2.4, registered_hours=18, level=3)


def _label_of(sections):
    from csc4103.phrasing import verdict_label
    return verdict_label(sections)


def _note(engine, order=("chain", "interaction"), lead="The prerequisite holds it out.",
          recommend="Register AIN3104 next semester."):
    import json as _json
    return _json.dumps({"verdict": _label_of(engine.sections), "order": list(order),
                        "lead": lead, "recommend": recommend}, ensure_ascii=False)


class DeadStub(StubClient):
    """Fails immediately, with no retry sleep: the role it stands in for was not part of the test."""

    def _once(self, prompt, system=None, json_mode=False):
        self.calls += 1
        raise RuntimeError("not stubbed for this test")


def _registry_agent(clients, lang="en"):
    from csc4103.explain import LLMComposer
    from csc4103.llm import LLMConfig
    from csc4103.models import Registry, RoleRouter
    env = {"GEMINI_API_KEY": "test-key"}
    cfg = LLMConfig(enabled=True, provider="gemini", model="stub", api_key="test-key", timeout=1)
    # every role the test did not stub gets a stub that fails at once: no test may reach the network
    filled = {role: clients.get(role) or [DeadStub()]
              for role in ("analysis", "explain", "critic")}
    router = RoleRouter(Registry.load(env=env), env=env, clients=filled)
    return build_agent(composer=LLMComposer(lang=lang, config=cfg, router=router)), router


def test_the_registry_names_a_model_per_role_and_its_limits():
    from csc4103.models import ROLES, Registry
    reg = Registry.load(env={})
    for role in ROLES:
        entries = [e for e in reg.entries if e.role == role]
        assert entries, role
        assert all(e.model and e.api_key_env and e.max_tokens for e in entries)
    assert reg.for_role("analysis", env={}) == []                  # no key: nothing callable
    assert "GEMINI_API_KEY" in reg.why_not("analysis", env={})
    assert len(reg.for_role("analysis", env={"GEMINI_API_KEY": "k"})) == 2   # primary and fallback
    # the OpenRouter entries exist but stay asleep until their own key is set
    names = [e.name for e in reg.for_role("analysis", env={"GEMINI_API_KEY": "k"})]
    assert not any(n.startswith("openrouter") for n in names), names
    both = reg.for_role("analysis", env={"GEMINI_API_KEY": "k", "OPENROUTER_API_KEY": "r"})
    assert [e.provider for e in both] == ["gemini", "gemini", "openai"], [e.name for e in both]


def test_a_model_can_be_added_without_touching_code():
    import json as _json, tempfile, os
    from csc4103.models import Registry
    path = os.path.join(tempfile.mkdtemp(), "models.json")
    with open(path, "w", encoding="utf-8") as fh:
        _json.dump({"version": 1, "roles": {"explain": [
            {"name": "local-llama", "provider": "openai", "model": "llama-3.1-8b-instruct",
             "base_url": "http://127.0.0.1:11434/v1", "api_key_env": "OLLAMA_API_KEY",
             "priority": 1, "max_tokens": 400, "timeout": 9}]}}, fh)
    reg = Registry.load(path, env={"OLLAMA_API_KEY": "k"})
    ready = reg.for_role("explain", env={"OLLAMA_API_KEY": "k"})
    assert [e.name for e in ready] == ["local-llama"]
    conf = ready[0].config({"OLLAMA_API_KEY": "k"})
    assert conf.provider == "openai" and conf.base_url.endswith("/v1") and conf.max_tokens == 400


def test_the_analysis_role_decides_what_leads():
    engine = AGENT.answer(REG_Q, facts=REC)
    assert engine.verdict == "blocked", engine.verdict
    analysis = StubClient(text=_note(engine))
    explain = StubClient(answer="No: AIN4102 waits on AIN3104.",
                         meaning="One semester of catch-up stands between you and the course.",
                         next_=engine.sections["next"])
    agent, _router = _registry_agent({"analysis": [analysis], "explain": [explain]})
    ans = agent.answer(REG_Q, facts=REC)
    assert ans.generated_by == "model", ans.generated_note
    assert "THE ANALYST'S READING" in explain.prompt
    assert "order the findings: chain -> interaction" in explain.prompt
    assert "Register AIN3104 next semester." in explain.prompt
    assert ans.sections["models"]["analysis"]["status"] == "ok", ans.sections["models"]
    assert ans.sections["models"]["analysis"]["model"] == "gemini-pro"


def test_the_analysis_role_cannot_invent_a_number():
    engine = AGENT.answer(REG_Q, facts=REC)
    analysis = StubClient(text=_note(engine, lead="Your CGPA of 2.90 keeps you inside the cap."))
    explain = StubClient(answer="No: AIN4102 waits on AIN3104.",
                         meaning="One semester of catch-up.", next_=engine.sections["next"])
    agent, _router = _registry_agent({"analysis": [analysis], "explain": [explain]})
    ans = agent.answer(REG_Q, facts=REC)
    assert ans.generated_by == "model"                       # the wording still goes ahead
    assert "THE ANALYST'S READING" not in explain.prompt     # the invented figure was dropped
    assert ans.sections["models"]["analysis"]["status"] != "ok"


def test_the_fallback_inside_a_role_takes_over():
    from csc4103.llm import LLMError
    engine = AGENT.answer(REG_Q, facts=REC)
    dead = StubClient(exc=LLMError("503 unavailable"))
    alive = StubClient(text=_note(engine, lead="AIN3104 is the binding constraint."))
    explain = StubClient(answer="No: AIN4102 waits on AIN3104.",
                         meaning="One semester of catch-up.", next_=engine.sections["next"])
    agent, _router = _registry_agent({"analysis": [dead, alive], "explain": [explain]})
    ans = agent.answer(REG_Q, facts=REC)
    assert dead.calls >= 1 and alive.calls == 1
    assert ans.sections["models"]["analysis"]["model"] == "gemini-flash", ans.sections["models"]
    assert ans.sections["models"]["analysis"]["status"] == "ok"


def test_every_role_failing_falls_back_to_the_template():
    from csc4103.llm import LLMError
    engine = AGENT.answer(REG_Q, facts=REC)
    agent, _router = _registry_agent({"analysis": [StubClient(exc=LLMError("down"))],
                                     "explain": [StubClient(exc=LLMError("down"))]})
    ans = agent.answer(REG_Q, facts=REC)
    assert ans.generated_by == "template"
    assert ans.verdict == "blocked"                          # the engine's verdict survives
    assert ans.sections["analysis_text"] in ans.sections["answer"]
    assert "failed" in ans.sections["models"]["explain"]["status"]


def test_the_critic_is_skipped_when_the_answer_is_short_and_allowed():
    critic = StubClient(text=json_reply(verdict="ok"))
    explain = StubClient(answer="The cap for your band is 18 hours.",
                         meaning="You are inside it.", next_="- Keep the load at or below 18.")
    agent, _router = _registry_agent({"explain": [explain], "critic": [critic]})
    ans = agent.answer("How many hours can I register with a CGPA of 2.40?", facts=REC)
    assert critic.calls == 0
    assert ans.sections["models"]["critic"]["status"] == "skipped", ans.sections["models"]


def test_the_critic_runs_on_a_blocked_answer_and_can_correct_it():
    """The worked example: the analysis says what leads, the wording misses it, the review fixes it."""
    engine = AGENT.answer(REG_Q, facts=REC)
    analysis = StubClient(text=_note(engine, order=("interaction", "chain"),
                                     lead="AIN3104 is what holds AIN4102 out, not the load cap.",
                                     recommend="Register AIN3104 first."))
    explain = StubClient(answer="You are inside the 18-hour cap for this semester, so the load is fine.",
                         meaning="The semester itself is within the rules.",
                         next_=engine.sections["next"])
    corrected = ("AIN3104 is what holds AIN4102 out: it is not passed, so the course cannot be "
                 "registered yet.")
    critic = StubClient(text=json_reply(answer=corrected,
                                        meaning="One semester of catch-up stands between you and the course.",
                                        next_=engine.sections["next"], verdict="fix"))
    agent, _router = _registry_agent({"analysis": [analysis], "explain": [explain],
                                      "critic": [critic]})
    ans = agent.answer(REG_Q, facts=REC)
    assert ans.sections["models"]["critic"]["status"] == "changed", ans.sections["models"]
    assert corrected in ans.sections["answer"]
    assert "load is fine" not in ans.sections["answer"]
    assert ans.verdict == "blocked" and ans.sections["analysis_text"] in ans.sections["answer"]


def test_a_critic_that_invents_a_number_is_rejected():
    engine = AGENT.answer(REG_Q, facts=REC)
    explain = StubClient(answer="No: AIN4102 waits on AIN3104.",
                         meaning="One semester of catch-up.", next_=engine.sections["next"])
    critic = StubClient(text=json_reply(
        answer="AIN4102 needs a 3.90 average before you can register it.", verdict="fix"))
    agent, _router = _registry_agent({"explain": [explain], "critic": [critic]})
    ans = agent.answer(REG_Q, facts=REC)
    assert ans.sections["models"]["critic"]["status"] == "rejected", ans.sections["models"]
    assert "3.90" not in ans.sections["answer"]
    assert "AIN4102 waits on AIN3104" in ans.sections["answer"]


def test_the_router_cache_makes_a_repeat_free():
    import os, tempfile
    from csc4103.models import Registry, RoleRouter
    old = os.environ.get("CSC4103_LLM_CACHE_FILE")
    os.environ["CSC4103_LLM_CACHE"] = "1"
    os.environ["CSC4103_LLM_CACHE_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
    try:
        stub = StubClient(answer="same answer")
        env = {"GEMINI_API_KEY": "k"}
        router = RoleRouter(Registry.load(env=env), env=env, clients={"explain": [stub]})
        first = router.call("explain", "a prompt that does not change", system="s")
        second = router.call("explain", "a prompt that does not change", system="s")
        assert first.ok and second.ok and stub.calls == 1, stub.calls
        assert second.cached is True
    finally:
        os.environ["CSC4103_LLM_CACHE"] = "0"
        if old is None:
            os.environ.pop("CSC4103_LLM_CACHE_FILE", None)
        else:
            os.environ["CSC4103_LLM_CACHE_FILE"] = old


def test_the_badge_names_the_three_roles():
    engine = AGENT.answer(REG_Q, facts=REC)
    agent, _router = _registry_agent({"analysis": [StubClient(text=_note(engine))],
                                      "explain": [StubClient(
                                          answer="No: AIN4102 waits on AIN3104.",
                                          meaning="One semester of catch-up.",
                                          next_=engine.sections["next"])]})
    ans = agent.answer(REG_Q, facts=REC)
    badge = ans.sections["models_note"]
    assert "analysis" in badge and "wording" in badge and "review" in badge, badge
    assert ans.sections["models"]["analysis"]["model"] == "gemini-pro"


def test_a_number_the_student_stated_is_never_invented():
    """The bug: a question that states the CGPA in words, prose that says 3.5, and the guardrail
    threw the prose away as an invented number."""
    from csc4103.llm import check_grounded
    question = "معدلي ثلاثة ونص"
    ans = AGENT.answer(question, lang="en")
    ok, why = check_grounded("Your CGPA of 3.5 is in the top band, so no warning applies.",
                             ans.sections)
    assert ok, why
    stub = StubClient(answer="Your CGPA of 3.5 is in the top band, so no warning applies.",
                      meaning="Your average is above every line the regulation draws.",
                      next_=ans.sections["next"])
    phrased = _llm_agent(stub).answer(question, lang="en")
    assert phrased.generated_by == "model", phrased.generated_note
    assert "guardrail passed" in phrased.generated_note, phrased.generated_note
    assert "3.5" in phrased.sections["answer"]


# ---------------------------------------------------------------------------
# general mode: an ordinary answer, and a one-sided split
# ---------------------------------------------------------------------------
def test_the_split_sends_academic_questions_to_the_advisor():
    from csc4103.general import looks_academic
    assert looks_academic("ينفع أسجل AIN4102؟", "prereq", None, 0)
    assert looks_academic("معدلي 3.5", "general", parse_stated("معدلي 3.5"), 0)
    assert looks_academic("اشرحلي المادة 9", "general", None, 0)
    assert looks_academic("امتى معاد التسجيل", "general", None, 6.9)     # a strong regulation hit
    assert not looks_academic("who won the world cup in 2014?", "general", parse_stated(""), 0)


def test_general_mode_refuses_a_regulation_question():
    from csc4103.general import Generalist, NOT_ADVISOR
    from csc4103.models import Registry, RoleRouter
    env = {"GEMINI_API_KEY": "k"}
    stub = StubClient(text=NOT_ADVISOR)
    router = RoleRouter(Registry.load(env=env), env=env, clients={"explain": [stub]})
    assert Generalist(router).answer("إيه شروط التخرج؟", "ar") is None
    # and it refuses prose that drifted into the regulation
    stub2 = StubClient(text="Under Article 16(3) on p.14 you are جيد جدا.")
    router2 = RoleRouter(Registry.load(env=env), env=env, clients={"explain": [stub2]})
    assert Generalist(router2).answer("إيه تقديري؟", "ar") is None


def test_general_mode_answers_a_general_question():
    from csc4103.general import Generalist
    from csc4103.models import Registry, RoleRouter
    env = {"GEMINI_API_KEY": "k"}
    stub = StubClient(text="A CGPA is an average of your grade points, weighted by credit hours.")
    router = RoleRouter(Registry.load(env=env), env=env, clients={"explain": [stub]})
    out = Generalist(router).answer("what is a CGPA, in general?", "en")
    assert out and "grade points" in out["answer"]
    assert out["model"]


def test_general_mode_without_a_model_hands_over():
    from csc4103.general import Generalist
    from csc4103.models import Registry, RoleRouter
    router = RoleRouter(Registry.load(env={}), env={})          # no key anywhere
    assert Generalist(router).available is False
    assert Generalist(router).answer("anything", "ar") is None


def test_a_question_about_a_courses_prerequisites_is_answered_not_refused():
    """A question about a course's structure is about the regulation, not about this student.

    The demo record has not passed AIN3102 or AIN3104, so the prerequisite rule fails on it. That
    failure decides a registration question, and it must not decide a request for the list.
    """
    record = Facts(cgpa=2.40, credits_passed=85, registered_hours=18,
                   passed={"CSB1101", "CSB2104"})
    ans = AGENT.answer("What are the prerequisites of AIN4102?", record)
    assert ans.verdict == "answer", ans.verdict
    assert "AIN3102" in ans.text and "AIN3104" in ans.text
    assert "p.26" in ans.text
    # the same record, asked as a registration question, still blocks
    blocked = AGENT.answer("Can I register for AIN4102?", record)
    assert blocked.verdict == "blocked", blocked.verdict
    # and a question that names a passed course is about the student's own case, so it blocks too
    stated = AGENT.answer("Can I register for AIN4102 if I passed CSB1101?",
                          Facts(passed={"CSB1101"}, target_course="AIN4102",
                                registration_check=True))
    assert stated.verdict == "blocked", stated.verdict


def test_no_answer_prints_none_when_a_value_is_missing():
    """A figure the engine does not have is left out of the sentence, never printed as None."""
    cases = [
        ("Can I register for AIN4102 if I passed CSB1101?",
         Facts(passed={"CSB1101"}, target_course="AIN4102", registration_check=True)),
        ("Can I register for AIN4102?", Facts(target_course="AIN4102", registration_check=True)),
        ("What are the prerequisites of AIN4102?", Facts()),
        ("What do I need to graduate?", Facts()),
        ("How many hours can I register?", Facts()),
        ("Can I sit the final exam with 60% attendance?", Facts(attendance=60)),
    ]
    for question, facts in cases:
        for lang in ("en", "ar"):
            ans = AGENT.answer(question, facts, lang=lang)
            assert "None" not in ans.text, (question, lang, ans.text[:240])


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"ok    {name}")
            except AssertionError as exc:
                failed += 1
                print(f"FAIL  {name}: {exc}")
    print(f"\n{failed} failed")
    sys.exit(1 if failed else 0)
