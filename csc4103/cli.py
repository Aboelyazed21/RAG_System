"""Command line entry point: build, ask, demo, stats, eval, serve."""
from __future__ import annotations

import argparse
import sys

from . import config
from .agent import Agent, build_agent
from .corpus import build_graph, load_graph, save_graph
from .i18n import DEFAULT_LANG, t
from .rules import Facts, RuleEngine


def _facts_from_args(a) -> Facts:
    f = Facts()
    for name in ("cgpa", "semester_gpa", "credits_passed", "registered_hours", "attendance",
                 "semesters_completed", "warnings_consecutive", "warnings_total",
                 "remaining_to_graduate"):
        v = getattr(a, name, None)
        if v is not None:
            setattr(f, name, v)
    if getattr(a, "summer", False):
        f.semester = "summer"
    if getattr(a, "first_semester", False):
        f.first_semester = True
    if getattr(a, "graduation_possible", False):
        f.graduation_possible = True
    if getattr(a, "passed", None):
        f.passed = {c.strip().upper() for c in a.passed.split(",") if c.strip()}
    if getattr(a, "field_training_done", None) is not None:
        f.field_training_done = a.field_training_done
    if getattr(a, "course", None):
        f.target_course = a.course.upper()
    return f


def cmd_build(a) -> int:
    g = build_graph(policy=a.policy, programme=a.programme)
    path = save_graph(g)
    c = g.counts()
    print(f"built {path}")
    print(f"  courses {c['courses']}   edges {c['edges']} (documented {c['edges_documented']}, "
          f"study-plan-only {c['edges_study_plan_only']})")
    print(f"  dangling prerequisite codes {c['dangling_codes']}   rule rows kept aside {c['rule_rows']}")
    print(f"  courses with no prerequisite {c['courses_without_prerequisites']}")
    cyc = g.cycles()
    print(f"  cycles {len(cyc)}" + (f": {cyc}" if cyc else ""))
    return 0


def cmd_stats(a) -> int:
    g = load_graph()
    c = g.counts()
    print("course graph")
    for k, v in c.items():
        print(f"  {k}: {v}")
    cyc = g.cycles()
    print(f"  cycles: {len(cyc)}" + (f" {cyc}" if cyc else ""))
    chain, ties = g.longest_chain()
    print(f"  longest chain: {len(chain)} courses ({len(chain) - 1} steps), {ties} chain(s) tie")
    print("  " + " -> ".join(chain))
    print(f"  dangling codes: {', '.join(sorted({p for v in g.dangling.values() for p in v}))}")
    return 0


def cmd_course(a) -> int:
    g = load_graph()
    code = a.code.upper()
    if not g.has(code):
        print(f"{code} is not a course in this regulation.")
        return 1
    print(g.courses[code].label())
    print("\ndirect prerequisites")
    pre = g.direct_prereqs(code)
    print("  " + ("\n  ".join(f"{p['code']} {p['title']} ({p['kind']}, {p['page']})" for p in pre)
                  if pre else "none"))
    print("\nfull chain")
    print("\n".join(g.chain_tree(code)))
    print("\nunlocks")
    up = g.unlocks(code)
    print("  " + ("\n  ".join(f"step {d}: {c}" for d, c in up) if up else "nothing"))
    return 0


def cmd_ask(a) -> int:
    agent = build_agent(use_embeddings=a.embeddings, lang=a.lang)
    if a.lang != DEFAULT_LANG and getattr(agent.composer, "name", "template") == "template":
        print(t(a.lang, "ar_note") + "\n", file=sys.stderr)
    ans = agent.answer(a.question, _facts_from_args(a))
    print(ans.text)
    print(f"\n[verdict: {ans.verdict}]")
    if ans.generated_by == "model":
        print(f"[explanation: written by the model, {ans.generated_note}]")
    else:
        print(f"[explanation: templates, {ans.generated_note}]")
    return 0


def cmd_demo(a) -> int:
    from .demo import run_demo
    return run_demo(lang=getattr(a, "lang", DEFAULT_LANG))


def cmd_eval(a) -> int:
    from .evaluate import run
    return run()


def cmd_samples(a) -> int:
    from .samples import main as samples_main
    return samples_main(getattr(a, "part", "analysis"))


def cmd_serve(a) -> int:
    import subprocess
    import os
    app = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "streamlit_app.py")
    return subprocess.call([sys.executable, "-m", "streamlit", "run", app])


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="csc4103", description="CSC4103 RAG system for the AIDM regulation")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="rebuild data/course_graph.json from the spreadsheet")
    b.add_argument("--policy", default="documented", choices=["documented", "all"])
    b.add_argument("--programme", default=None, help="CS, IT, AI or DS")
    b.set_defaults(func=cmd_build)

    s = sub.add_parser("stats", help="graph counts, longest chain, data problems")
    s.set_defaults(func=cmd_stats)

    c = sub.add_parser("course", help="prerequisites, chain and unlocks of one course")
    c.add_argument("code")
    c.set_defaults(func=cmd_course)

    k = sub.add_parser("ask", help="ask one question")
    k.add_argument("question")
    k.add_argument("--cgpa", type=float)
    k.add_argument("--semester-gpa", type=float)
    k.add_argument("--credits-passed", type=int)
    k.add_argument("--registered-hours", type=int)
    k.add_argument("--attendance", type=float)
    k.add_argument("--semesters-completed", type=int)
    k.add_argument("--warnings-consecutive", type=int)
    k.add_argument("--warnings-total", type=int)
    k.add_argument("--remaining-to-graduate", type=int)
    k.add_argument("--passed", help="comma separated course codes the student passed")
    k.add_argument("--course", help="course code the question is about")
    k.add_argument("--summer", action="store_true")
    k.add_argument("--first-semester", action="store_true")
    k.add_argument("--graduation-possible", action="store_true")
    k.add_argument("--field-training-done", type=lambda v: v.lower() == "true", default=None)
    k.add_argument("--embeddings", action="store_true", help="use sentence-transformers if installed")
    k.add_argument("--lang", default=DEFAULT_LANG, choices=["en", "ar"],
                   help="language of the composed answer (default en; ar needs the LLM composer)")
    k.set_defaults(func=cmd_ask)

    d = sub.add_parser("demo", help="the whole component in one screen")
    d.add_argument("--lang", default=DEFAULT_LANG, choices=["en", "ar"])
    d.set_defaults(func=cmd_demo)

    e = sub.add_parser("eval", help="run the ten scenarios and the baseline")
    e.set_defaults(func=cmd_eval)

    w = sub.add_parser("samples", help="the worked samples as markdown: the analysis page by "
                                       "default (docs/analysis-samples.md), --part whatif for the "
                                       "what-if page (docs/what-if-samples.md)")
    w.add_argument("--part", default="analysis", choices=["analysis", "whatif"])
    w.set_defaults(func=cmd_samples)

    m = sub.add_parser("models", help="the model registry: which model does which job, and whether "
                                      "each one can be called right now")
    m.set_defaults(func=cmd_models)

    v = sub.add_parser("serve", help="start the Streamlit app")
    v.set_defaults(func=cmd_serve)
    return p


def cmd_models(args) -> int:
    """The registry as a table, with each entry's state, then the keys that are missing."""
    from .models import keys_status, registry_table
    print(registry_table())
    missing = keys_status()
    if missing:
        print()
        for name, why in missing.items():
            print(f"- {name}: {why}")
    return 0


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    return a.func(a)
