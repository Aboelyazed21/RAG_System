"""The worked samples, printed as the markdown pages in `docs/`.

Each one runs through the real pipeline - the same parser, the same rule engine, the same
analysis layer, the same composer - so the page cannot drift from what the app answers:

    python -m csc4103 samples                     # the analysis page  -> docs/analysis-samples.md
    python -m csc4103 samples --part whatif       # the what-if page   -> docs/what-if-samples.md
"""
from __future__ import annotations

import datetime
from typing import Optional

from .agent import build_agent
from .i18n import DEFAULT_LANG
from .rules import Facts

# The demo record every sample starts from (`web/record.json`): CGPA 2.40, 85 passed hours,
# 18 registered hours, level 3. A sample that states its own value overrides it, and the answer
# says which value it used.
RECORD = Facts(cgpa=2.40, credits_passed=85, registered_hours=18, attendance=92.0, level=3,
               passed={"CSB1101", "CSB1201", "CSB1202", "CSB2101", "CSB2102", "CSB2103",
                       "CSB2104", "CSB2105", "CSB2201", "MTH1101", "MTH1102", "GNR1101"})
RECORD.sources = {name: "record" for name in
                  ("cgpa", "credits_passed", "registered_hours", "attendance", "level", "passed")}

# The five analyses the advisor has to be able to do, one per kind of depth.
ANALYSES = [
    dict(
        title="1. A registration question: the blocking chain, the semester, and the plan",
        question="عديت CSB2104 وAIN3102، ينفع أسجل AIN4102؟", lang="ar",
        shows="The prerequisite rule is not the only rule in the answer: the load cap, the warning "
              "line and the graduation clock are all read for the same semester, and the analysis "
              "says which one binds. The chain is walked by the graph, so it names what else the "
              "same missing course holds shut, what passing it opens, and the credit hours the "
              "plan adds. The plan is ordered by the graph, and each step carries its article.",
    ),
    dict(
        title="2. A classification question: the band, and the CGPA the next band needs",
        question="معدلي 2.40، إيه تقديري؟ وكام محتاج عشان أوصل لجيد؟", lang="ar",
        shows="The classification comes from the table on p.14. The same CGPA line also sets the "
              "warning line and the load band, and the analysis says where those tables break "
              "differently. The CGPA needed for the next band is solved from the printed table: "
              "the fewest hours at the top of the scale, and the average a 12-hour semester needs.",
    ),
    dict(
        title="3. A load cap: what to drop, by when, and what it costs on the clock",
        question="أنا مسجل 21 ساعة والـCGPA بتاعي 2.40، ينفع؟", lang="ar",
        shows="The cap is a band of the CGPA (Art 8(1), p.8), and the analysis shows the excess "
              "hours, the room left, and the semesters the remaining hours need at the cap against "
              "the load that was asked for. The plan names the regulation's own deadline for "
              "dropping (Art 10(1), p.9) and what happens after it (Art 10(2), p.9).",
    ),
    dict(
        title="4. Graduation progress: every Article 17 condition, and the hours left",
        question="عديت 120 ساعة، والـCGPA 2.60، وخلصت 6 فصول، والتدريب خلص. ينفع أتخرج؟", lang="ar",
        shows="Article 17 is a list of conditions that have to hold together, so the analysis checks "
              "each one and says which are met. The arithmetic is shown: 136 - 120 = 16 hours left, "
              "which is one semester at the cap. Field training and the project are read from the "
              "same hours, and the one value nobody gave is named instead of guessed.",
    ),
    dict(
        title="5. A projection in English: what 12 more hours at a B average does",
        question="If I take 12 more hours and get a B average, what is my CGPA and does my "
                 "classification change?", lang="en",
        shows="The arithmetic is written out with the terms: (2.40 x 85 + 3.00 x 12) / 97 = 2.47, "
              "with B = 3.00 from the grade table on p.13. The band is re-read at the new CGPA, "
              "and the answer says the classification does not move, what average would move it, "
              "and which other rules the new CGPA would touch. The assumption behind the weight "
              "is stated as an assumption.",
    ),
]

# The four what-if samples from the previous change, kept because the page is still linked.
WHATIF = [
    dict(title="1. A stated CGPA of 3.0, asked in Arabic: the classification (تقدير)",
         question="معدلي 3.0، إيه تقديري؟", lang="ar",
         shows="The question states the CGPA, so the record is overridden and the answer says so. "
               "R13 reads the band from the table on p.14 and states what the same CGPA does to the "
               "warning line, the load cap and the graduation minimum."),
    dict(title="2. A stated CGPA of 2.0, asked in English: the bottom of the مقبول band",
         question="My GPA is 2.0. What is my classification?", lang="en",
         shows="2.00 is the lowest CGPA that is not on probation, and the top of the load band is 18 "
               "hours. The band table is half-open, so 2.00 belongs to مقبول and not to ضعيف."),
    dict(title="3. A what-if registration: only the courses the question names are counted",
         question="I passed CSB2104 and AIN3102. Can I register for AIN4102?", lang="en",
         shows="The student names two passed courses. The engine checks AIN4102 against those and no "
               "others, so the answer is blocked on AIN3104 and cites Article 9(5) and the course page."),
    dict(title="4. A value the regulation cannot hold: refused, not computed",
         question="my GPA is 4.7, what is my classification?", lang="en",
         shows="4.7 is above the 4.00 the grade table tops out at, so no rule runs and no band is "
               "reported. The answer names the scale and the article that prints it."),
]


def _fence(text: str) -> str:
    body = (text or "").strip("\n")
    return f"```text\n{body}\n```"


def _sample_block(agent, sample: dict) -> list:
    ans = agent.answer(sample["question"], facts=RECORD, lang=sample["lang"])
    analysis = ans.sections.get("analysis") or {}
    lines = [
        f"## {sample['title']}",
        "",
        f"**Question** `{sample['question']}`  ",
        f"**Verdict** `{ans.verdict}` · intent `{ans.intent}` · analysis case "
        f"`{analysis.get('case', 'none')}` · explanation: `{ans.generated_by}` - {ans.generated_note}",
        "",
        f"**What it shows.** {sample['shows']}",
        "",
        "**Answer**",
        "",
        _fence(ans.sections.get("answer", "")),
        "",
    ]
    if ans.sections.get("fact_lines"):
        lines += ["**Values used, and where each came from**", ""]
        lines += [f"- {line.lstrip('- ').strip()}" for line in ans.sections["fact_lines"]]
        lines += [""]
    if ans.sections.get("next"):
        lines += ["**The plan**", ""]
        lines += [line for line in ans.sections["next"].splitlines() if line.strip()]
        lines += [""]
    lines += ["**Citations**", ""]
    lines += [f"{n}. `{c}`" for n, c in enumerate(ans.citations, 1)] or ["(none)"]
    lines += ["", "**WHY trace (every rule that fired)**", "", _fence("\n".join(ans.trace)), ""]
    return lines


def render_analysis(lang_note: str = "") -> str:
    agent = build_agent(lang=DEFAULT_LANG)
    today = datetime.date.today().isoformat()
    lines = [
        "# Worked analyses: several rules reasoned over together",
        "",
        f"Generated by `python -m csc4103 samples` on {today}. Every line below is the engine's own "
        "output: the same parser, the same rule engine, the same analysis layer and the same "
        "composer the app runs. Nothing here is written by hand, so the page cannot drift from the "
        "answers the app gives.",
        "",
        "Each sample starts from the demo record (`web/record.json`: CGPA 2.40, 85 passed hours, "
        "18 registered hours, level 3). Where a sample states its own value, the question's value "
        "wins and the `Values used` block says which value came from where.",
        "",
        "The **analysis** is computed, not phrased: the figures come from the regulation's own "
        "tables (`Art 8(1)` load bands, `Art 16(1)` grade points, `Art 16(3)` classification, "
        "`Art 17` graduation) and from the course graph, and every line carries the article and "
        "page it rests on. The model, when one is configured, may rewrite only the prose above it.",
        "",
    ]
    if lang_note:
        lines += [lang_note, ""]
    for sample in ANALYSES:
        lines += _sample_block(agent, sample)
    return "\n".join(lines).rstrip() + "\n"


def render_whatif(lang_note: str = "") -> str:
    agent = build_agent(lang=DEFAULT_LANG)
    today = datetime.date.today().isoformat()
    lines = [
        "# What-if samples: the student states his own facts",
        "",
        f"Generated by `python -m csc4103 samples --part whatif` on {today}. Every line below is the "
        "engine's own output, not a transcription: run the command again after a change and the page "
        "follows.",
        "",
        "The record used here is the demo record (`web/record.json`: CGPA 2.40, 85 passed hours, "
        "18 registered hours, level 3), so sample 1 shows a value the question replaced and sample 3 "
        "shows a list the question replaced.",
        "",
    ]
    if lang_note:
        lines += [lang_note, ""]
    for sample in WHATIF:
        lines += _sample_block(agent, sample)
    return "\n".join(lines).rstrip() + "\n"


def render(part: str = "analysis", lang_note: str = "") -> str:
    return render_whatif(lang_note) if part == "whatif" else render_analysis(lang_note)


def main(part: str = "analysis") -> int:
    from .llm import LLMConfig
    config = LLMConfig.from_env()
    note = ("Answers phrased by the model: " + config.ready()[1] if config.enabled else
            "The model was off for this run (`CSC4103_LLM` is not 1, or there is no key), so every "
            "answer below is the engine's templates. That is the documented fallback, not a failure.")
    print(render(part, note))
    return 0
