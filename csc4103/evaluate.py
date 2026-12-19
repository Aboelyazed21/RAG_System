"""Ten scenarios, one baseline, one table, one figure.

Each scenario states what a correct answer must contain and what verdict it must
reach. The system runs the full pipeline. The baseline is retrieval only: the top
two chunks, pasted, with no graph and no rules. Both are scored by the same
checks, so the table measures one thing: what the graph and the rules add.
"""
from __future__ import annotations

import csv
import json
import os

from . import config
from .agent import build_agent
from .rules import Facts

OUT = config.ROOT / "eval" / "results"

SCENARIOS = [
    dict(id="S1", kind="normal", question="What are the prerequisites of AIN4102?",
         facts={}, verdict="answer", must=["AIN3102", "AIN3104", "p.26"]),
    dict(id="S2", kind="normal", question="What does CSB1101 unlock?",
         facts={}, verdict="answer", must=["CSB2104"]),
    dict(id="S3", kind="normal", question="How many hours can I register with a CGPA of 2.40?",
         facts=dict(cgpa=2.40, registered_hours=18), verdict="answer", must=["within the cap of 18"]),
    dict(id="S4", kind="normal", question="What do I need to graduate?",
         facts={}, verdict="answer", must=["136", "2.00", "field training"]),
    dict(id="S5", kind="edge", question="How many hours can I register with a CGPA of 3.00?",
         facts=dict(cgpa=3.00, registered_hours=21), verdict="answer", must=["within the cap of 21"]),
    dict(id="S6", kind="edge", question="Am I eligible for the graduation project with 96 passed hours?",
         facts=dict(credits_passed=96), verdict="answer", must=["level 4", "Eligible"]),
    dict(id="S7", kind="edge", question="Can I register 15 hours with a CGPA of 1.99?",
         facts=dict(cgpa=1.99, registered_hours=15), verdict="blocked", must=["12"]),
    dict(id="S8", kind="failure", question="Can I register for AIN4102 if I passed CSB1101?",
         facts=dict(passed={"CSB1101"}, target_course="AIN4102", registration_check=True),
         verdict="blocked", must=["AIN3102"]),
    dict(id="S9", kind="failure", question="Can I sit the final exam with 60% attendance?",
         facts=dict(attendance=60), verdict="blocked", must=["75"]),
    dict(id="S10", kind="failure", question="What is the tuition fee for the faculty?",
         facts={}, verdict="unknown", must=["I do not know"]),
]


def _facts(d: dict) -> Facts:
    f = Facts()
    for k, v in d.items():
        setattr(f, k, v)
    return f


def baseline(agent, question: str) -> dict:
    """Retrieval only: paste the top two chunks. No graph, no rules, no refusal."""
    hits = agent.retriever.search(question, k=2)
    text = "\n\n".join(h.chunk["text"] for h in hits) if hits else ""
    return {"text": text, "verdict": "answer", "citations": [h.citation() for h in hits]}


def score(result: dict, scenario: dict) -> dict:
    text = result["text"]
    verdict_ok = result["verdict"] == scenario["verdict"]
    contained = [m for m in scenario["must"] if m.lower() in text.lower()]
    content_ok = len(contained) == len(scenario["must"])
    cited = bool(result.get("citations"))
    return {
        "correct": bool(verdict_ok and content_ok),
        "verdict_ok": verdict_ok,
        "content_ok": content_ok,
        "cited": cited,
        "missing": [m for m in scenario["must"] if m not in contained],
        "got_verdict": result["verdict"],
    }


def run(verbose: bool = True) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    agent = build_agent()
    rows = []
    for s in SCENARIOS:
        ans = agent.answer(s["question"], _facts(s["facts"]))
        ours = {"text": ans.text, "verdict": ans.verdict, "citations": ans.citations}
        base = baseline(agent, s["question"])
        so, sb = score(ours, s), score(base, s)
        rows.append({
            "id": s["id"], "kind": s["kind"], "question": s["question"],
            "expected": s["verdict"],
            "system_verdict": so["got_verdict"], "system_correct": so["correct"],
            "system_cited": so["cited"], "system_missing": "; ".join(so["missing"]),
            "baseline_verdict": sb["got_verdict"], "baseline_correct": sb["correct"],
            "baseline_cited": sb["cited"], "baseline_missing": "; ".join(sb["missing"]),
        })
        if verbose:
            print(f"{s['id']} {s['kind']:<8} system={'PASS' if so['correct'] else 'fail'} "
                  f"({so['got_verdict']})  baseline={'PASS' if sb['correct'] else 'fail'} "
                  f"({sb['got_verdict']})  {s['question'][:60]}")

    with open(OUT / "results.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    summary = summarise(rows)
    write_markdown(rows, summary)
    make_figure(summary)
    print()
    print(f"system accuracy {summary['system']:.0%}   baseline accuracy {summary['baseline']:.0%}")
    print(f"written to {OUT}")
    return 0


def summarise(rows: list) -> dict:
    def acc(sel, key):
        sel = list(sel)
        return sum(1 for r in sel if r[key]) / len(sel) if sel else 0.0

    out = {
        "system": acc(rows, "system_correct"),
        "baseline": acc(rows, "baseline_correct"),
        "by_kind": {},
    }
    for kind in ("normal", "edge", "failure"):
        sel = [r for r in rows if r["kind"] == kind]
        out["by_kind"][kind] = {"system": acc(sel, "system_correct"),
                                "baseline": acc(sel, "baseline_correct"),
                                "n": len(sel)}
    out["system_cited"] = acc(rows, "system_cited")
    out["baseline_cited"] = acc(rows, "baseline_cited")
    return out


def write_markdown(rows: list, summary: dict) -> None:
    lines = [
        "# Evaluation: ten scenarios against a retrieval-only baseline",
        "",
        "| id | kind | question | expected | system | baseline |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        lines.append(f"| {r['id']} | {r['kind']} | {r['question']} | {r['expected']} | "
                     f"{'pass' if r['system_correct'] else 'fail'} ({r['system_verdict']}) | "
                     f"{'pass' if r['baseline_correct'] else 'fail'} ({r['baseline_verdict']}) |")
    lines += [
        "",
        "| slice | system | baseline |",
        "| --- | --- | --- |",
    ]
    for kind, v in summary["by_kind"].items():
        lines.append(f"| {kind} ({v['n']}) | {v['system']:.0%} | {v['baseline']:.0%} |")
    lines.append(f"| all ({len(rows)}) | {summary['system']:.0%} | {summary['baseline']:.0%} |")
    lines += [
        "",
        "The baseline is retrieval only: it pastes the top two chunks and never refuses, so it "
        "cannot pass a scenario that needs a rule verdict or a refusal.",
        "",
        f"Answers carrying a citation: system {summary['system_cited']:.0%}, "
        f"baseline {summary['baseline_cited']:.0%}. The system is below 100% because the unknown case "
        f"(S10) cites nothing on purpose: it refuses rather than quoting a passage it does not have.",
    ]
    (OUT / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")


def make_figure(summary: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    kinds = list(summary["by_kind"]) + ["all"]
    ours = [summary["by_kind"][k]["system"] * 100 for k in summary["by_kind"]] + [summary["system"] * 100]
    base = [summary["by_kind"][k]["baseline"] * 100 for k in summary["by_kind"]] + [summary["baseline"] * 100]
    x = range(len(kinds))
    fig, ax = plt.subplots(figsize=(7.2, 4.0), dpi=160)
    w = 0.36
    b1 = ax.bar([i - w / 2 for i in x], ours, w, label="graph + rules + retrieval", color="#1f6f8b")
    b2 = ax.bar([i + w / 2 for i in x], base, w, label="retrieval only", color="#d9a441")
    ax.bar_label(b1, fmt="%.0f%%", fontsize=8, padding=2)
    ax.bar_label(b2, fmt="%.0f%%", fontsize=8, padding=2)
    ax.set_xticks(list(x))
    ax.set_xticklabels([f"{k}\n({summary['by_kind'][k]['n']})" if k in summary["by_kind"] else
                        f"{k}\n({sum(v['n'] for v in summary['by_kind'].values())})" for k in kinds])
    ax.set_ylabel("scenarios passed (%)")
    ax.set_ylim(0, 115)
    ax.set_title("Ten scenarios: full pipeline against a retrieval-only baseline", pad=26)
    ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=2, fontsize=8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "figure.png")
    plt.close(fig)
