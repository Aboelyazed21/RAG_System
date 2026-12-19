"""One screen that shows the whole component working on the real regulation."""
from __future__ import annotations

from .agent import build_agent
from .i18n import DEFAULT_LANG
from .rules import Facts


def _line(title: str) -> None:
    print("\n" + title)
    print("-" * len(title))


def run_demo(lang: str = DEFAULT_LANG) -> int:
    agent = build_agent(lang=lang)
    g = agent.graph
    c = g.counts()
    chain, ties = g.longest_chain()

    _line("1. WHAT LOADED")
    print(f"   courses: {c['courses']}   prerequisite edges: {c['edges']} "
          f"({c['edges_documented']} documented)")
    print(f"   courses with no prerequisite: {c['courses_without_prerequisites']}")
    print(f"   prerequisite codes that name no course: {c['dangling_rows']} rows, "
          f"{c['dangling_codes']} distinct codes")
    print(f"   cycles in the graph: {len(g.cycles())}")
    print(f"   longest chain: {len(chain)} courses ({len(chain) - 1} steps), {ties} chains tie")
    print("   " + " -> ".join(chain))
    print(f"   chunks indexed: {len(agent.retriever.chunks)} "
          f"(courses {sum(1 for x in agent.retriever.chunks if x['kind'] == 'course')}, "
          f"articles {sum(1 for x in agent.retriever.chunks if x['kind'] == 'article')}, "
          f"pages {sum(1 for x in agent.retriever.chunks if x['kind'] == 'page')})")

    _line("2. A REAL CHAIN, FROM THE GRAPH ONLY")
    print("\n".join(g.chain_tree("AIN4102")))

    _line("3. THE RULES, EACH WITH ITS WHY TRACE")
    cases = [
        ("A student with CGPA 2.40 asks how many hours he can register",
         "How many hours can I register with a CGPA of 2.40?", Facts(cgpa=2.40, registered_hours=18)),
        ("A student with CGPA 1.80 tries to register 15 hours",
         "Can I register 15 hours with a CGPA of 1.80?", Facts(cgpa=1.80, registered_hours=15)),
        ("A student tries to register AIN4102 having passed only CSB2104",
         "Can I register for AIN4102?", Facts(passed={"CSB2104"}, target_course="AIN4102",
                                              registration_check=True)),
        ("A student asks about field training with 70 passed hours",
         "Am I eligible for field training with 70 passed hours?", Facts(credits_passed=70)),
        ("A student with 60 per cent attendance",
         "Can I sit the final exam with 60% attendance?", Facts(attendance=60)),
    ]
    for label, question, facts in cases:
        ans = agent.answer(question, facts)
        print(f"\n   {label}")
        print(f"   verdict: {ans.verdict.upper()}")
        for line in ans.trace:
            print("   " + line)

    _line("4. RETRIEVAL WITH A CITATION")
    ans = agent.answer("What does Article 10 say about withdrawing from a course?")
    print(ans.sections["answer"][:600])
    print("   sources: " + "; ".join(ans.citations))

    _line("5. WHAT IT REFUSES TO ANSWER")
    ans = agent.answer("What is the tuition fee for the faculty?")
    print(f"   verdict: {ans.verdict.upper()}")
    print("   " + ans.sections["answer"])

    print("\ndemo finished: every answer above came from the graph, the rule table or a cited page.")
    return 0
