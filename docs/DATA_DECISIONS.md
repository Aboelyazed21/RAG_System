# Data decisions: where every number comes from

The brief asks the project to explain, for every number in the knowledge and the data, whether it
comes from an expert, from the data, or from an assumption. This file answers that question row by
row, for the course data, the rule constants, the conflicts inside the regulation, and the handful of
values that are assumptions rather than regulation.

Everything here is checkable. The source document is `data/BUA-AIDM-regulation-2023.pdf` (60 pages,
2023), the spreadsheet `data/AIDM_Regulation_Course_Data.xlsx` is the source of truth for the course
data, and `python -m csc4103 stats` prints the audit numbers quoted below.

## 1. Where the data was read from

| Source | What was taken from it | How it was read |
|---|---|---|
| `BUA-AIDM-regulation-2023.pdf`, 60 pages | The 13 article texts, the 60 page texts, every rule constant, every page citation | The text layer for English and for the article transcriptions; the rendered page images wherever the Arabic text layer was unreliable (it returns presentation order and broken ligatures) |
| `AIDM_Regulation_Course_Data.xlsx`, sheet `Courses` | 104 course rows: code, English and Arabic title, theory, practical and credit hours, requirement type, programme(s), level, semester, source pages | Typed from the requirement tables and course descriptions, one row per course, with the page(s) in the row |
| `AIDM_Regulation_Course_Data.xlsx`, sheet `Prerequisites` | 118 prerequisite rows: course, prerequisite, the page in the course description, in the requirement table and in the study plan, and a status | Same, one row per printed prerequisite statement |
| `AIDM_Regulation_Course_Data.xlsx`, sheet `Notes` | 30 audit notes: totals, rules, uncertain items, unreadable pages | Written during the transcription, each with the page it refers to |
| `data/courses.csv`, `data/prerequisites.csv` | The same two sheets as CSV | Exported, so a machine without `openpyxl` still builds the graph |
| `data/regulation_articles.json` | 13 article chunks with Arabic text, English rendering and page | Transcribed from the rendered page images |
| `data/regulation_pages.json` | 60 page chunks from the PDF text layer | Extracted, one chunk per page, page number kept |
| `data/course_graph.json` | 104 nodes, 82 edges, the audit lists | Exported by `python -m csc4103 build` |

## 2. The course data in numbers

| Quantity | Value | Where it comes from |
|---|---|---|
| Courses | 104 | One row per course in the requirement tables and course descriptions |
| Prerequisite rows | 118 | One row per printed prerequisite statement |
| Rows that are rules, not edges | 4 | Rows that state a condition ("at least 68 hours") rather than a course-to-course edge |
| Rows excluded by the documented-only policy | 21 | Study-plan rows, kept in the file and excluded from the graph |
| Prerequisite codes that name no course | 11 | Printed in the regulation, no such course in it (section 4) |
| Edges in the graph | 82 | 118 minus the 4 rule rows, the 21 study-plan-only rows and the 11 dangling rows |
| Courses without a prerequisite | 24 | Level 1 and 2 courses, and courses whose prerequisite is printed only in the study plan |
| Cycles | 0 | Checked by the build |
| Longest chain | 5 courses (4 steps), 6 chains tie | Checked by the build |
| Degree credit hours | 136 | Art 17(1), p.16; also the total in Table 1, p.20 |

## 3. The rule constants, and the page each one is printed on

Every constant at the top of `csc4103/rules.py` carries its article and page. This table is that list.

| Constant | Value | Source | Used by |
|---|---|---|---|
| `TOTAL_CREDITS` | 136 | Art 17(1), p.16 | R10, the scale for passed hours |
| `MIN_LOAD` | 9 | Art 8(1), p.8 | R4 |
| `SUMMER_MAX` | 9 | Art 8(2), p.8 | R5 |
| `PROBATION_LOAD` | 12 | Art 16(5), p.14 | R2, and R3 through working memory |
| `LOAD_BANDS` | 21 / 18 / 15 / 12 | Art 8(1), p.8 | R3 |
| New-student cap | 18 | Art 8(1), p.8 | R3 |
| Graduating-semester cap | 21 | Art 8(1), p.8 | R3 |
| Level thresholds | 0, 26, 62, 96 passed hours | Art 12(1), p.10 | R1, R8 |
| `FIELD_TRAINING_CREDITS` | 68 (50 per cent of 136) | Art 13(3), p.10 | R7 |
| `PROJECT_CREDITS` | 96 (70 per cent of 136, printed as 96) | Art 13(7), p.10 | R8 |
| `ATTENDANCE_MIN` | 75 per cent | Art 11(1), p.9 | R9 |
| `GRAD_CGPA` | 2.00 | Art 17(1), p.16 | R10, R2 |
| `MIN_SEMESTERS` | 6 | Art 17(3), p.16 | R10 |
| `DISMISS_CONSECUTIVE`, `DISMISS_TOTAL` | 4, 6 | Art 21(1), p.18 | R11 |
| `GRADE_POINTS` | A+ 4.00 down to F 0.00, 13 letters | Art 16(1), p.13 | R14 |
| `GRADE_PASS_POINTS` | 1.00 (D- is the lowest pass) | Art 16(1), p.13 | R14 |
| `CLASSIFICATION` | 3.50 / 3.00 / 2.50 / 2.00 / 1.00 | Art 16(3), p.14 | R13 |
| `SCALE` (CGPA) | 0.00 to 4.00 | Art 16(1), p.13 | the refusal of an impossible value |
| `SCALE` (passed and registered hours) | 0 to 136 | Art 17(1), p.16 | the refusal of an impossible value |
| `SCALE` (level) | 1 to 4 | Art 12(1), p.10 | the refusal of an impossible value |
| `SCALE` (attendance) | 0 to 100 per cent | Art 11(1), p.9 | the refusal of an impossible value |

## 4. Where the regulation contradicts itself, and what was decided

The document disagrees with itself in several places. The project reports each one instead of hiding
it, and the graph or the rule table takes the reading named below.

**4.1 MTH1201 or MTH1210 (Discrete Mathematics).** The requirement table prints MTH1201 (p.22) and
sixteen pages print it that way; MTH1210 appears once, in the Level 1 study plan on p.28, on a line
that already prints MTH1101 twice. Decision: MTH1201 is the course. MTH1210 is recorded as a
misprint and is not a node in the graph.

**4.2 Eleven prerequisite codes that name no course.** None of them becomes a node, and no edge is
invented for them. Seven are printed in one half of the document while the same prerequisite is
printed with its real code in the other half, so the edge already exists under the real code:

| Printed code | Real code | Evidence |
|---|---|---|
| CSC2101 | CSB2101 | Printed on p.48, the requirement tables print CSB2101 |
| CSC2113 | CSB2101 | Printed on p.50, same course and title |
| CSC2106 | CSB2103 | Printed on p.25 |
| GNR1110 | GNR1202 | Printed on p.43 |
| INF2102 | INF3102 | Printed on p.25 |
| DSC3103 | DSC3105 | Printed on p.27 |
| DSC4120 | DSC4105 | Printed on p.30 |

Two more are identified by the title the regulation prints beside them: MTH1108 is MTH1102
(Probability and Statistics) and MTH1210 is MTH1201. Two have no counterpart anywhere in the
document and stay unresolved: **CSB2107** (p.29) and **CSC2105** (p.30 and p.34). An answer that
would need one of those says the code is printed as a prerequisite but is not a course in this
regulation.

**4.3 DSC4104 has no credit hours anywhere.** It is described on p.59 and appears in no requirement
table and no study plan. Decision: its hours are blank, the row says why, and the system says the
regulation does not print them. Nothing was guessed.

**4.4 AIN4105 and AIN4205 hour values.** The AI requirement table prints 3 theory / 3 practical / 1
credit on p.26; the CS and IT graduation projects print 1 / 4 / 3. Decision: the printed values are
kept as printed and the disagreement is recorded in the `Notes` sheet. No calculation in the system
depends on those two rows.

**4.5 Elective rows whose hours sit in a merged cell.** GNR2102, GNR2103, GNR2201, CSB2207 and
AIN3103 print one hours cell covering several rows. The values were read from the page image and are
marked in the `Note` column of the `Courses` sheet. They are used only for display; no rule reads
them.

**4.6 The field-training code in the Data Science plan.** The plan prints DSC3205 in the field-training
row (p.37); the requirement table lists DSC3206 as field training (p.27). Decision: DSC3206 is field
training, DSC3205 is flagged as a typo in the plan.

**4.7 The top load band, and a stale note about it.** The `Notes` sheet states the load as "18 h for
CGPA 3.00 and above and for 2.00 to under 3.00". Article 8(1) on p.8 prints **21** for a CGPA of 3.00
or above. Decision: the article wins. `LOAD_BANDS` holds 21 / 18 / 15 / 12, scenario S5 tests the
3.00 boundary against the 21-hour cap, and the `Notes` row is recorded here as stale rather than
edited in place, so the audit trail shows the disagreement.

**4.8 Study-plan ordering.** The study plans list a course before its own prerequisite in places, so
taking every study-plan row as an edge would produce 103 edges and 9 cycles. Decision: the default
policy keeps the 82 edges that the course descriptions and requirement tables state, and
`build --policy all` is available for anyone who wants the study-plan set. A prerequisite system that
contains cycles cannot be right, and 82 documented edges is the defensible default.

**4.9 The stricter article wins.** For a CGPA between 1.00 and 2.00, Article 8(1) allows 15 hours and
Article 16(5) puts the student under probation at 12. Decision: 12, and both premises are printed in
the trace. The engine never silently picks the more permissive reading.

## 5. Values that are assumptions, not regulation

These are the only places where a number or a behaviour is not taken from the document. Each one is
visible in the answer, in the code, or both.

| Assumption | What it is | Where it is visible |
|---|---|---|
| The demo record | `web/record.json` describes an invented student (CGPA 2.40, 85 passed hours, 18 registered, 35 passed courses). No real student data exists in the project. | The interface labels the record as a demo on every answer card |
| The projection weight | The CGPA projection treats passed hours as the graded hours: `(2.40 x 85 + 3.00 x 12) / 97 = 2.47`. The regulation averages over graded hours, and the record does not carry the failed ones. | The analysis block prints the terms, so the assumption is checkable |
| The extra course for an incomplete grade | Art 8(1) allows one extra course after an incomplete grade. The system has no input for an incomplete grade, so it does not model the extra hour allowance. | Not modelled anywhere; stated here |
| 68 hours for field training | Art 13(3) prints 50 per cent of the credit hours; 50 per cent of 136 is 68, which the requirement tables also print. | `FIELD_TRAINING_CREDITS`, R7 |
| 96 hours for the graduation project | Art 13(7) prints 70 per cent; 70 per cent of 136 is 95.2, and the article prints 96. The printed 96 is used. | `PROJECT_CREDITS`, R8 |
| A missing value is never assumed | With no CGPA the load cap is not guessed: the answer asks for it. With no passed list a registration question shows the prerequisite list and asks for the one value it needs. | Verdict `clarify`, with the page that needs the value |
| A stated value overrides the record for one answer | The question is the student's hypothesis, and the record is a demo. The answer prints both values when they differ. | The `Values used` block and the premise sources in the trace |
| Level stated against level derived | When the student states a level that disagrees with his passed hours, both are printed and neither is silently corrected. | R15 |

## 6. What was never done

No course was invented. No prerequisite edge was invented, including for the eleven codes in 4.2. No
credit hour was guessed, including for DSC4104. No rule was written for anything the regulation does
not state: a question that needs a number no article prints gets no rule and the answer says the
regulation does not settle it. No page citation was written by hand into an answer: every citation
comes from the chunk, the rule or the edge that carries the page.

## 7. How to reproduce this file

```
python -m csc4103 build      # rebuild data/course_graph.json from the spreadsheet
python -m csc4103 stats      # the audit numbers in section 2
python tests/test_all.py     # the data checks, among 85 tests
```

The `Notes` sheet of `data/AIDM_Regulation_Course_Data.xlsx` is the transcription log behind sections
1 and 4; this file is its reading order and its decisions.
