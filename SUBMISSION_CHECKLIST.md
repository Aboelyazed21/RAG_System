# Pre-submission checklist

Every line is one requirement from the brief, where it is satisfied, and an honest state. `[x]` means
done and checkable in this repository. `[ ]` means open, and the open ones are all things a person has
to do, not things a file can do.

Last run of the checks below: 19 December 2026, on the commit this file ships with.

## A. Deliverables (brief section 8)

- [x] **The report (PDF).** `docs/report/CSC4103_Report.pdf`, 8 pages, built from
      `docs/report/CSC4103_Report.md`. Inside the 6 to 10 page range.
- [x] **The code, running end to end and reproducing the results.** `python -m web.server`, then
      `python -m csc4103 eval` regenerates `eval/results/` (table, CSV, summary, figure).
- [x] **The knowledge and data files, with their sources.** `data/` (regulation PDF, spreadsheet,
      CSVs, course graph, 13 article chunks, 60 page chunks), and `docs/DATA_DECISIONS.md` records
      where every number came from.
- [x] **A README naming the team and explaining how to run the system.** `README.md` names the three
      members and gives the three-line setup; `RUN.md` is the same in Arabic.
- [ ] **A short demo, live at the defense.** The system is ready to demo; the run-through is not done.
      A 3-minute video is optional in the brief and was not made.

## B. What the brief requires you to do (section 5)

- [x] **1. Problem, goal, users, PEAS, environment classification.** Report sections 1, 2.1 (Table 1)
      and 2.2 (Table 2).
- [x] **2. Architecture block diagram** showing inputs, knowledge, reasoning, decision, action and the
      interface, with each technique placed. Report section 2.3, Figure 1.
- [x] **3. The knowledge and the data**, with where every number comes from. Report section 3.1,
      Table 3, and `docs/DATA_DECISIONS.md` (rule constants, conflicts, assumptions).
- [x] **4. Each technique implemented, and working on its own.** `csc4103/graph.py` (L3),
      `csc4103/rules.py` (L4), `csc4103/agent.py` (L2), `csc4103/analysis.py` (L8); each has its own
      tests in `tests/test_all.py`.
- [x] **5. Integration**, one input through the whole system. Report section 3.6 with a real trace,
      and `POST /api/ask` behind the interface.
- [x] **6. Evaluation**: at least 10 scenarios including normal, edge and failure cases, against a
      baseline, with metrics, a results table and a figure. Report section 4, Tables 4 to 7, Figures 2
      and 3, and `eval/results/`.
- [x] **7. Discussion**: results, limitations, explainability, ethics and human oversight. Report
      section 5.
- [ ] **8. Prepare the oral and practical defense.** The report is written and the runbook is in
      `MODULE_NOTES.md`; the rehearsal itself is open (see section G).

## C. Techniques (brief section 3)

- [x] **At least two techniques from different rows.** Four are implemented: L2 intelligent agents,
      L3 knowledge engineering and knowledge graphs, L4 expert systems, L8 decision support and
      generative AI. Report section 2.4 gives the reason for each and the reason L5, L6 and L7 were
      not used.
- [x] **No trained ML model is counted as a technique.** There is no trained model in the project.
      The optional language model is a phrasing layer, not one of the counted techniques.

## D. Report style (brief section 7)

- [x] **The six sections in the brief's order.** Introduction; System Design; Methodology and
      Implementation; Experiments and Results; Technical Discussion; Conclusion and References.
- [x] **Every figure and table numbered and referred to in the text.** 4 figures, 7 tables, all
      called out by number in the prose.
- [x] **No long code blocks.** The code is in the repository; the report quotes one trace excerpt of
      eight lines because the trace is the explanation the report is describing.
- [x] **Clear scientific English**, written for the examiner rather than translated.

## E. Where each mark in section 9 is earned

| Criterion | Marks | Where |
|---|---|---|
| Problem definition, PEAS and architecture | 1.5 | Report 1, 2.1, 2.2, 2.3, Figure 1 |
| Correct implementation of at least two techniques | 2.0 | Report 2.4, 3.2 to 3.5; `csc4103/`; `tests/test_all.py` |
| Integration end to end | 1.5 | Report 3.6; the running server; the CLI |
| Evaluation: scenarios, baseline, metrics | 1.0 | Report 4; `eval/results/`; `docs/report/response-times.md` |
| Report quality | 2.0 | The report as a whole, and section 5 in particular |
| Oral and practical defense | 2.0 | `MODULE_NOTES.md`, `AI_DISCLOSURE.md` section 5, and the rehearsal that is still open |

## F. The rules

- [x] **Team of at most three.** Three members, named in the README and on the title slide of the
      deck and the first page of the report.
- [x] **A distinct problem.** A regulation-grounded academic advisor for this faculty's own
      regulation; the topic is registered with the instructor.
- [x] **Our own work, with every source cited.** Report section 6 lists the regulation, BM25, the
      brief and the libraries with the files that pin their versions.
- [x] **Generative AI stated, and every line explainable.** `AI_DISCLOSURE.md` states where it was
      used in the product and in the making of the project, what it may not do, and what each member
      must be able to explain.
- [ ] **A runnable system at the defense.** It runs offline today; it has not been run on the machine
      that will be used at the defense.

## G. Open items, stated plainly

These are the things that are not done. Each one is a person's job, and none of them is hidden in the
report.

Closed since the first draft: the two defects found after the first evaluation run. A question about a
course's prerequisites or what it unlocks is now answered from the graph instead of being refused on
the student's record, and no answer can print "None" for a value the engine does not have. Report
section 5.2 describes both, and each carries a regression test
(`test_a_question_about_a_courses_prerequisites_is_answered_not_refused`,
`test_no_answer_prints_none_when_a_value_is_missing`).

- [ ] **Rehearse the demo on the defence machine.** No network, no key, `python -m web.server`, open
      `http://127.0.0.1:8000`, ask the five questions in `AI_DISCLOSURE.md` section 5, then
      `python tests/test_all.py` and `python -m csc4103 eval`.
- [ ] **Each member answers the five defense questions without notes**, for the modules he is asked
      about. `MODULE_NOTES.md` is the material.
- [ ] **Introduce the demo record as invented.** `web/record.json` is not a real student; the
      interface says so and so should the presenter.
- [ ] **The optional 3-minute video is not made.** The brief makes it optional.
- [ ] **The language model path needs a key**, so it cannot be shown offline. Demo the offline path
      and say that the model is optional, off by default, and guarded by three checks.

## H. Run these three commands before you submit

```
python tests/test_all.py        # expect: 87 checks, 0 failed
python -m csc4103 eval          # expect: system 100%, baseline 20%
python -m csc4103 stats         # expect: 104 courses, 82 edges, 0 cycles
```

If any of the three prints something else, do not submit: the numbers in the report are these numbers.
