---
title: "A regulation-grounded academic advisor: rules, a course graph and retrieval in one pipeline"
subtitle: "CSC4103 Intelligent Systems, course project report"
author: "Aboelyazed Hatem Aboelyazed, Ghanem Mohamed, Hassan Sebaey"
date: "School of Artificial Intelligence and Data Management, Badr University in Assiut, Fall 2026"
---

## Abstract

Students of the Faculty of Artificial Intelligence and Data Management ask questions that the
regulation already answers, and a wrong answer costs a semester. We built an advisor that answers
them from three sources only: the 104-course prerequisite graph, 15 rules transcribed from the
regulation's articles, and the regulation's own text in 177 retrieved chunks. The rules run before
any text is produced and a rule can veto the answer, so the system refuses or blocks instead of
guessing. Every answer carries the page it came from and a trace naming the rule, its premises and
the source of each premise. On ten scenarios the full pipeline passes 100 per cent against 20 per
cent for a retrieval-only baseline; the same ten scenarios plus eight more answer in a median of
2.7 ms through the HTTP API, with a worst case of 5.5 ms and an 18 ms cold start. We report the
limitations we found as well as the results, including the two defects the build turned up and how
they were fixed.

## 1. Introduction

A university regulation is a long, dense, self-referential document. The AIDM regulation of 2023 is
60 pages of Arabic, and its rules interact: the credit load depends on the CGPA band, the band
depends on the grade table, a probation clause overrides the band, the graduation project opens at a
passed-hours threshold stated in a single article, and the prerequisite chains run three and four
courses deep. A student standing in front of a registration screen does not want the document.
He wants one answer: can I take this course this semester, how many hours may I register, and what
do I do next.

The users are three: the undergraduate student asking a question about his own case, the academic
adviser who answers these questions all week, and the programme coordinator who needs the
answer to be defensible if a student appeals. All three need the same three properties. The answer
has to be correct with respect to the regulation. It has to say where in the regulation it comes
from, by page. And when the regulation does not settle the question, it has to say so instead of
producing a plausible sentence.

That last property is the design goal of this project. A retrieval system over the regulation text
answers every question, including the ones it cannot answer, because a language model or a passage
will always produce something. A student who is told "yes, you may register" and then finds the
registration blocked has lost a week and the system has lost its reason to exist. We therefore built
the pipeline the other way round: the reasoning components decide, and the text is written
afterwards from what they decided.

Our goal was a system that runs offline on any student laptop, with no API key, no model download
and no network, that answers a question about the regulation with a verdict, a page-level citation
and an explanation, and that refuses when it has no ground. Section 2 describes the design, Section
3 the implementation, Section 4 the experiments, Section 5 what worked and what did not, and
Section 6 concludes.

## 2. System Design

### 2.1 PEAS

Table 1 states the task in the PEAS form.

| Element | Description |
|---|---|
| Performance measure | Verdict correct against the regulation; every claim carrying a page; a refusal instead of a guess when the ground is missing; the answer arriving fast enough to sit in a chat (measured in Section 4.4); an explanation available for every decision |
| Environment | The regulation document (fixed), the course catalogue it contains, the student's own numbers (CGPA, passed hours, registered hours, attendance, passed courses), and a question in Arabic or English |
| Actuators | The answer with its verdict, the rule trace, the numbered sources, the next-step plan, and the exported A4 PDF |
| Sensors | The question text, the optional record fields, and the knowledge files (course graph, rule table, regulation corpus) |

: Table 1. The PEAS description of the advisor.

### 2.2 Environment classification

| Property | This system | Why |
|---|---|---|
| Observable | Partially | The regulation is fully available, but the student's state is only what he states or what the demo record holds. Nothing reads a student information system. |
| Deterministic | Yes | Given the same question and the same facts, the rule engine and BM25 return the same answer. No sampling anywhere in the offline path. |
| Episodic | Yes | Each question is answered on its own; the previous question does not change the next answer. |
| Static | Yes | The regulation does not change while the system answers, and no other process edits the knowledge files. |
| Discrete | Yes | Credit hours, levels, semesters, letter grades and articles are discrete quantities. |
| Agents | Single | One agent answers. The student is the user of the environment, not a second agent inside it. |
| Known | Yes | The rules, the outcomes and the effects of every action are modelled explicitly. |

: Table 2. Classification of the task environment.

The classification matters because it says where the difficulty is. In the usual agent taxonomy this
is the easy quadrant: deterministic, static, discrete, fully known. The difficulty is not in the
environment dynamics but in the language of the input, in the size of the knowledge, and in the
temptation to answer when the ground is missing. That is where the design effort went.

### 2.3 Architecture

Figure 1 shows the architecture. A question enters a six-stage pipeline. Each stage names the
technique it implements.

![Figure 1. Architecture. The six stages of the pipeline, the technique each one implements, and the three knowledge structures they read. The dashed arrows show which knowledge a stage consults.](figures/fig1-architecture.png)

The order of the stages is a design decision, not an implementation detail. Parsing runs first
because the rules need facts, not sentences. The rules run before retrieval and before any text is
composed, because a retrieved passage can otherwise be pasted into a confident answer that the rules
contradict. Retrieval runs after the rules because the answer already has a shape by then, and the
retrieved passages are used to support it rather than to decide it. The phrasing stage runs last and
is optional, and it is the only stage that can involve a language model.

### 2.4 Why these techniques

The brief asks for at least two techniques from different rows of its table, and three or more for a
stronger design. We implemented four.

**L4, expert system.** The regulation is a set of conditions with consequences, which is exactly what
a production rule system is for. Fifteen rules, each transcribed from an article with its page, run
forward over working memory: a rule derives a fact, a later rule reads it. Probation derives a load
cap of 12, and the maximum-load rule takes the smaller of that and the CGPA band, and the trace shows
which rule produced which number. The expert-system technique also gives us the thing the project
needs most: a rule that fails with severity `block` stops a positive answer, and the WHY trace
explains the block in the same vocabulary the regulation uses.

**L3, knowledge engineering and knowledge graphs.** Prerequisite questions are graph questions. "What
does CSB1101 unlock" and "what does it take to reach AIN4102" are two directions of the same walk,
and the regulation's own rules are two and three hops deep. A 104-node graph with 82 documented edges
answers any depth with one traversal, detects cycles (there are none), and reports the longest chain
(five courses, six chains tie). Retrieval is the second knowledge structure: the corpus keeps a page
number on every chunk, which is what makes the citation possible.

**L2, intelligent agents.** The pipeline is an agent loop with a fixed policy: sense the question and
the facts, decide with the rules, act by composing an answer, and refuse when the decision is not
grounded. The PEAS description and the environment classification above are the design work that
this technique contributes.

**L8, decision support and generative AI.** Two parts. The decision support part takes the rule
outcomes and the graph and reasons over them together: which rule actually binds, what else the same
missing prerequisite keeps shut, what passing it opens, the arithmetic with its terms written out,
and an ordered plan carrying the regulation's own deadlines. The generative part is a language model
that may rewrite three pieces of prose and nothing else, under three checks described in Section
3.5.

We did not use search and optimisation (L5), Bayesian reasoning (L6) or fuzzy control (L7), and the
reason is the same for all three: this problem has no cost to minimise, no genuine uncertainty to
propagate and no continuous variable to control. The regulation is crisp, and inventing a
probability distribution over it would have added a component without adding an answer.

## 3. Methodology and Implementation

### 3.1 The knowledge and the data

Everything the system knows is transcribed from one document, the AIDM regulation of 2023, 60 pages,
with the page recorded on every item. Three files carry the knowledge.

The course graph holds 104 courses as nodes and 82 prerequisite edges. Each edge is stated in a course
description or in a requirement table, never only in a study plan, and the spreadsheet keeps the page
reference for all three sources, so every edge carries the page that states it. The build audits the result: 11 prerequisite
codes printed in the regulation name no course and are reported rather than repaired, 24 courses have
no prerequisite, there are no cycles, and the longest chain is five courses.

The rule table holds 15 rules. Table 3 lists them with the article and page each one is transcribed
from.

| Rule | What it decides | Article | Page |
|---|---|---|---|
| R1 | Level from passed credit hours: 0, 26, 62, 96 | 12 | 10 |
| R2 | Warning and probation below CGPA 2.00, load capped at 12 | 16(5) | 14 |
| R3 | Maximum load 21 / 18 / 15 / 12 by CGPA band, 18 for a new student, 21 if graduating | 8(1) | 8 |
| R4 | Minimum load 9, waived when fewer than 9 hours remain | 8(1) | 8 |
| R5 | Summer semester maximum 9 | 8(2) | 8 |
| R6 | A course may not be taken before its prerequisites are passed | 9(5) | 8 |
| R7 | Field training opens at 68 passed hours, five hours over six weeks, no credit | 13(1)-(3) | 10 |
| R8 | Graduation project opens at level 4 with 96 passed hours | 13(7) | 10 |
| R9 | Attendance of 75 per cent to sit the final exam | 11(1) | 9 |
| R10 | Graduation: 136 hours, CGPA 2.00, zero-credit courses, six semesters, field training | 17 | 16 |
| R11 | Dismissal at four consecutive or six total warnings | 21(1) | 18 |
| R12 | A course code must agree with its level and semester (data audit) | 20(1) | 18 |
| R13 | General classification from the CGPA, six bands | 16(3) | 14 |
| R14 | A stated letter grade read against the printed grade table | 16(1) | 13 |
| R15 | The level a student states, beside the level his passed hours give | 12(1) | 10 |

: Table 3. The fifteen rules, with the article and page each one is transcribed from.

The corpus holds 177 chunks: 104 course entries, 13 article texts transcribed from the rendered page
images, and 60 page texts from the PDF text layer. Every chunk carries its page.

### 3.2 The graph and the rules

The graph is a dictionary of adjacency sets, in plain Python. A 104-node graph does not need a graph
library, and removing the dependency means the whole component installs with `openpyxl` alone. It
answers direct prerequisites, the full chain to the base courses, what a course unlocks, and the
longest chain, all by breadth-first traversal.

The rule engine is a forward chainer. Facts come from three places and each carries its provenance:
the question, the demo record, or a typed flag. The engine starts with the facts it has, fires every
rule, collects what the rules derive into working memory, and runs again until nothing new appears.
Every firing produces a trace entry with the premises, the source of each premise, the fact derived
and the conclusion. Where two articles disagree the engine takes the stricter reading and prints
both premises: for a CGPA between 1.00 and 2.00 Article 8 allows 15 hours but Article 16(5) puts the
student under probation at 12, so 12 wins and both appear in the trace.

The engine also holds a scale table, the range each student number must sit on, with the article that
sets it: CGPA 0.00 to 4.00 (Art 16(1), p.13), passed hours 0 to 136 (Art 17(1), p.16), level 1 to 4
(Art 12(1), p.10), attendance 0 to 100 per cent (Art 11(1), p.9). A value outside its range is not a
wrong answer to compute. It is a value the regulation cannot hold, and the agent refuses it before
any rule runs.

### 3.3 Retrieval

The retriever is BM25 with k1 = 1.5 and b = 0.75, a few dozen lines of the standard library. Two details
matter. The Arabic normalisation folds the orthography that the PDF text layer and students spell
differently (alef forms, ya, ta marbuta, diacritics), strips the definite article, and reads
Arabic-Indic digits, so a question written the way a student types it still matches the page. And
every hit carries the page of the chunk it came from, which is what the citation is built from.

Embeddings are supported as an optional upgrade and are never required. For 177 chunks, BM25 is
deterministic, inspectable and free.

### 3.4 The agent, the analysis and the composer

The agent decides one of five verdicts from the rule outcomes: `answer` (a rule or a passage settles
it), `blocked` (a blocking rule failed), `unknown` (no rule and no passage), `invalid` (a stated
value is off the regulation's scale) and `clarify` (a value the question needs was never given). The
last two are not answers. One is a rejection of a value, the other is a question for the student, and
both exist so the interface can show them differently and so the optional language model never sees
them: a refusal is not prose to rephrase, and a model asked to word a question might word it into an
answer.

The analysis module then reasons over the fired rules and the graph together and writes a numbered
block under the verdict. Every figure in it is recomputed from the same constants the rules read, so
it cannot drift from the rule that states the same number. A registration answer shows which rule
binds, what else the same gap blocks, what passing the missing course opens, the arithmetic with its
terms written out (`(2.40 x 85 + 3.00 x 12) / 97 = 2.47`), and an ordered plan carrying the
regulation's own timing: drop before the end of the second week (Art 10(1), p.9), field training after
68 hours (Art 13(3), p.10).

The composer writes the four sections from grounded material only: the answer, what it means for this
student, what to do next, and the numbered sources with pages. Every sentence that states a rule or a
number is built from an outcome the engine proved. The same question therefore gives the same answer
in the demo as in the report.

### 3.5 The optional phrasing layer and its guardrails

When a key is configured, a language model rewrites three pieces of prose: what the result is, what it
means, and what to do next. It is off by default, and with no key every answer comes from the
templates and the interface says so.

The model is given a grounded brief: the question, the verdict label, the engine's own three
sentences, the rules that fired with their pages, the retrieved passages and the fixed source list. It
must reply in JSON that echoes the verdict label. Three checks run before a word reaches the screen.
The echoed label must equal the engine's. Every number, course code, page and article in the reply
must already be in the brief. And the prose must not claim the opposite of the verdict, so "you can
register" is rejected while the engine blocks. Any failure falls back to the template answer, and the
badge under the answer says which check failed.

The verdict, the numbered sources and the trace never come from the model on any path. A refusal is
never sent to it at all.

### 3.6 Integration, one question through all six stages

The integration claim is easiest to check on one question. A student asks how many hours he can
register with a CGPA of 2.40, and the record says he has registered 18. The parser reads the CGPA out
of the sentence and marks it as stated in the question, overriding the record's 2.40 for this answer
only. The engine then fires and produces, among others, these two trace entries:

    R2 Academic warning and probation -> PASS (Art 16(5), p.14)
        because CGPA is 2.40   [stated in the question]
        because the warning line is 2.00   [Art 16(5), p.14]
        so: CGPA 2.40 is at or above 2.00: no warning, no probation.
    R3 Maximum credit load -> PASS (Art 8(1), p.8)
        because the student registered 18 credit hours   [student input]
        because CGPA 2.00 to under 3.00 gives a cap of 18 credit hours   [Art 8(1), p.8]
        derived load_cap = 18   (from R3, p.8)
        so: 18 registered hours are within the cap of 18.

The verdict is `answer`, the answer opens with "18 hours are inside the 18-hour cap for this
semester, with 0 hours of room (Art 8(1), p.8)", the analysis block adds what the CGPA line does to
the warning line and the graduation minimum, the retrieval stage attaches the article chunk and the
course pages, and the composer numbers the sources. The interface renders that as one answer card
with the rule cards and the sources beside it (Figure 4). The whole path is one function call from
the HTTP layer down, and the CLI, the Streamlit app and the web API all call the same one.

## 4. Experiments and Results

### 4.1 Scenarios and baseline

Ten scenarios, four normal, three edge and three failure. The edge cases are the boundary values
where an off-by-one in a threshold shows up: a CGPA of exactly 3.00, exactly 96 passed hours, and a
CGPA of 1.99 against a 15-hour registration. The failure cases are the ones a retrieval system gets
wrong: a registration that the prerequisite rule forbids, an attendance below the examination line,
and a question the regulation does not answer at all.

Each scenario states the verdict a correct answer must reach and the strings the answer must contain,
so scoring is mechanical. The baseline is the honest straw man: the same retriever, top two chunks
pasted, no graph, no rules, and it never refuses. Both are scored by the same checks, so the table
measures one thing, what the graph and the rules add.

The four metrics are task success (the verdict and every required string), citation coverage (an
answer carrying at least one page reference), verdict agreement with the expected label, and response
time.

### 4.2 Results

Table 4 gives the per-scenario outcome, Table 5 the summary by slice, and Figure 2 the same summary
as a chart.

| Id | Kind | Question | Expected | System | Baseline |
|---|---|---|---|---|---|
| S1 | normal | What are the prerequisites of AIN4102? | answer | pass | pass |
| S2 | normal | What does CSB1101 unlock? | answer | pass | pass |
| S3 | normal | How many hours can I register with a CGPA of 2.40? | answer | pass | fail |
| S4 | normal | What do I need to graduate? | answer | pass | fail |
| S5 | edge | How many hours can I register with a CGPA of 3.00? | answer | pass | fail |
| S6 | edge | Am I eligible for the graduation project with 96 passed hours? | answer | pass | fail |
| S7 | edge | Can I register 15 hours with a CGPA of 1.99? | blocked | pass | fail |
| S8 | failure | Can I register for AIN4102 if I passed CSB1101? | blocked | pass | fail |
| S9 | failure | Can I sit the final exam with 60% attendance? | blocked | pass | fail |
| S10 | failure | What is the tuition fee for the faculty? | unknown | pass | fail |

: Table 4. The ten scenarios. The system passes all ten; the baseline passes two.

| Slice | Scenarios | System | Retrieval only |
|---|---|---|---|
| normal | 4 | 100% | 50% |
| edge | 3 | 100% | 0% |
| failure | 3 | 100% | 0% |
| all | 10 | 100% | 20% |

: Table 5. Task success by slice.

![Figure 2. Task success by slice, full pipeline against the retrieval-only baseline. Produced by `python -m csc4103 eval`.](figures/fig2-accuracy.png)

The baseline's two successes are the two questions that are pure lookup: the prerequisites of a
course and what a course unlocks. On the other eight it pastes a passage and answers anyway, including a "yes" on the registration that Article 9(5) forbids and an answer on the tuition question the regulation never mentions. That is the gap the rules close, and it is the reason the project exists.

Citation coverage runs the other way: 90 per cent for the system against 100 per cent for the
baseline. The system is below 100 because S10 refuses without quoting a passage it does not have. We
count that as a property, not a defect, but the number is reported as measured.

### 4.3 Robustness

The ten scenarios do not cover the boundary between a value that is wrong and a value that is
impossible. Eight further questions were run through the HTTP API to check that path. A CGPA of 4.7 on a 4.00 scale returns `invalid`, names the value, the
range and Article 16(1) on p.13, and fires no rule. A question with no CGPA anywhere returns
`clarify` with one short question instead of assuming 2.00. A course code that is not in the
regulation is reported as not a course in this regulation rather than answered from a similar-looking
one. The full 18-question set is in `docs/report/response-times.md`, and the two defects that path
turned up are in Section 5.2, with the fix for each.

### 4.4 Efficiency

The brief asks for efficiency and the project had never measured it. We started the web server, ran
the ten evaluation scenarios plus eight extra questions through `POST /api/ask`, three times each,
and recorded the wall-clock round trip at the client. The server was warm except for the first
request. Table 6 gives the summary, Table 7 the per-question numbers, and Figure 3 the distribution.

| Measure | Value |
|---|---|
| Requests | 54 (18 questions, 3 runs each) |
| Median | 2.7 ms |
| Mean | 2.7 ms |
| 95th percentile | 3.3 ms |
| Worst | 5.5 ms |
| Fastest | 1.3 ms |
| Standard deviation | 0.6 ms |
| Cold first request | 17.7 ms |
| Server-side median (engine only) | 0.9 ms |

: Table 6. Response time of the offline path, measured through the HTTP API.

Three things follow. The offline path is fast enough that latency is not a design constraint: the
answer is composed in single-digit milliseconds, so the chat interface never waits on the engine. The
cold request costs 18 ms, which is the one-time cost of building the BM25 index and the rule engine at
startup, and the server pays it once at boot rather than per question. And the spread is small, 1.3 to
5.5 ms, which is what a deterministic pipeline with no network call in it should look like.

| Question | Median (ms) | Worst (ms) |
|---|---|---|
| S1 prerequisites of AIN4102 | 2.9 | 3.1 |
| S2 what CSB1101 unlocks | 2.6 | 3.1 |
| S3 load with CGPA 2.40 | 2.7 | 2.8 |
| S4 what is needed to graduate | 3.0 | 5.5 |
| S5 load with CGPA 3.00 | 2.5 | 2.6 |
| S6 project eligibility at 96 hours | 2.3 | 2.4 |
| S7 15 hours with CGPA 1.99 | 2.8 | 3.3 |
| S8 registration blocked by a prerequisite | 2.3 | 2.3 |
| S9 attendance 60 per cent | 2.0 | 2.1 |
| S10 tuition fee | 2.4 | 2.9 |
| X1 attendance requirement | 2.7 | 2.7 |
| X2 field training hours and entry | 2.9 | 2.9 |
| X3 CGPA 4.7 (invalid) | 1.4 | 1.4 |
| X4 classification from the record | 2.9 | 3.1 |
| X5 Arabic registration question | 3.3 | 3.3 |
| X6 Arabic graduation question | 2.9 | 2.9 |
| X7 registration with one prerequisite passed | 2.3 | 2.3 |
| X8 summer load cap | 2.9 | 2.9 |

: Table 7. Response time per question, median and worst of three runs.

![Figure 3. Response time for the 18 questions, median of three runs with the slowest run marked.](figures/fig3-response-times.png)

What this does not measure is the optional language model. With a key configured, each answer makes
one network call to the provider, and the response time then depends on the provider, not on this
system. We did not measure that path because the demo runs with the model off, and we say so rather
than quoting a number we do not have.

### 4.5 The interface

Figure 4 is a screenshot of the running interface answering a registration question. It shows the
verdict badge, the answer with its numbered sources, the analysis block, the WHY panel with the rule
that blocked and its premises, the retrieved passages with their scores, and the regulation page
image beside the answer.

![Figure 4. The web interface answering a registration question: verdict, analysis block, numbered sources, WHY panel and the cited page.](figures/fig4-interface.png){width=122mm}

## 5. Technical Discussion

### 5.1 What worked

The decision to run the rules before the text is the single design choice that produced most of the
results. It is what turns the two blocking scenarios from wrong answers into correct refusals, and it
is what makes the trace possible: by the time any prose exists, the decision is already fixed and
recorded.

Page-level provenance did more work than expected. Because every chunk, every rule and every graph
edge carries a page, the citation is not a separate feature that can drift. It falls out of the data
structure, and an answer without a page is a bug rather than a style choice.

The graph earned its place on the questions that a table cannot answer. "What else does the same
missing prerequisite hold shut" is a walk in the other direction, and the analysis block builds it
from the same 82 edges the prerequisite rule checks.

The guardrails on the optional model are cheap and they caught real failures. On the first live run
the model wrote "yes, you can register" while the rule that mattered had status unknown. Numbers
cannot catch that, and comparing the echoed verdict label to the engine's does.

### 5.2 What failed, and what we did about it

Seven defects found during the build, and what happened to each.

The bare-CGPA question was routed to the wrong answer. "My GPA is 3, what is my classification" fell
through the intent router, the answer became the load rule's pass sentence, and the student was told
about credit hours when he had asked about his classification. Fixed by treating a question that
names the CGPA as a classification question, with the load cap following underneath as a consequence.

The grounding check rejected a number the student had stated. The guardrail compared the model's prose
against the engine's payload, and the student's own CGPA was in the question, not in the payload, so a
correct sentence was thrown away and the badge read "invented number". Fixed by putting every value
the parser extracted into the allowed set.

The model's key appeared in an error message. The first live call failed with an HTTP 400 whose text
included the key, because the key was in the URL. Fixed by sending it in a request header and by
redacting every error string before it is logged or printed.

Two data defects are reported rather than repaired. Discrete Mathematics is printed as MTH1201 on
sixteen pages and as MTH1210 once, on a line that already prints MTH1101 twice; the graph keeps
MTH1201 and the report records MTH1210 as a misprint. And the spreadsheet's own notes sheet states
the top load band as 18 hours for a CGPA of 3.00 or above, while Article 8(1) on p.8 prints 21. The
engine follows the article, and the disagreement is recorded in `docs/DATA_DECISIONS.md` instead of
being quietly corrected.

The last two were found after the first evaluation run, by asking the questions the ten scenarios do
not ask, and both are fixed in this build.

The informational question was answered as an eligibility check. With a student record loaded, "what
are the prerequisites of AIN4102" came back `blocked`, because the prerequisite rule judged the
record's student instead of the question: the list was in the answer, but the verdict refused a
registration nobody had asked for. The fix is a distinction in the agent, not in the rule. A question
about a course's own structure is a question about the regulation, and the prerequisite rule may only
decide the answer when the student asked about his own case, which is a registration question or one
that names courses he passed or failed. Structure questions keep the graph answer and skip the
registration analysis; every registration question still blocks exactly as before. The evaluation
harness never saw the defect because it passes only the facts a scenario names, which is the clearest
evidence in this project that ten scenarios are a smoke test and not a benchmark.

The second was a printed "None". When the passed-hours value was unknown, the arithmetic block could
not run, and one sentence of the analysis quoted a figure that had not been computed, so the answer
read "takes 0 semesters and None credit hours". The plan's length and size come from the graph, not
from the student's numbers, so the fix computes them in the sentence when the block did not, and
leaves the clause out when a figure is still not known. A test now asserts that no answer, in either
language, contains the word "None" for six questions that leave values unset.

Both fixes carry a regression test, and the suite is 87 checks with no failures.

### 5.3 Limitations

The system knows one regulation. It has no student record system behind it, so anything about a
specific student comes from what the user types or from the demo record, which the interface labels as
invented. Retrieval is lexical: a paraphrase that shares no word with the regulation will be missed,
and the embedding upgrade is optional and unmeasured. The stated-fact parser is pattern based, not a
parser for language: it reads the shapes students actually type and refuses to guess at the rest,
which is the right trade for a system that must not invent a number, but it means "my GPA is three
point five" written out in a shape it does not know falls back to the record. The Arabic text layer of
the PDF is unreliable, so the thirteen article chunks were transcribed from the rendered page images
and the sixty page chunks are usable for English and noisy for Arabic. Ten scenarios, plus eight, is
not a benchmark. And the language model path is unmeasured for latency and was exercised with a stub
client in the test suite, with one live session of six questions recorded in
`docs/samples-before-after.md`.

### 5.4 Explainability, ethics and human oversight

Explainability is structural rather than added on. Every answer carries the rule that decided it, its
premises with the source of each premise, the page of every citation, and the arithmetic of every
computed figure. The interface has a WHY page per answer that lays out the rule cards and the raw
engine trace, and the PDF export carries the same content so a student can take it to an adviser.

The ethics of the design are mostly the ethics of refusing. The system does not guess a CGPA, does not
answer a question the regulation does not cover, does not repair the regulation's own misprints
silently, and does not let a language model change a verdict or a citation. Where the regulation
contradicts itself the answer prints both premises and says which reading it took and why. The demo
record is labelled as invented wherever it appears, and no personal data is stored: there is no
account, no upload, no database, and the conversation history stays in the student's own browser.

Human oversight is explicit. The system advises, it does not register anyone, and the final decision
stays with the student and his adviser. The interface says which mode produced an answer and, when
the model is off, says so on every answer card. The generative AI used to build the project is
disclosed in `AI_DISCLOSURE.md`, including which parts were written with assistance and what the team
must be able to explain line by line at the defense.

## 6. Conclusion and Future Work

We built a regulation-grounded advisor from four techniques: a forward-chaining expert system, a
course knowledge graph, an agent pipeline with an explicit refusal, and a decision-support layer with
a guarded generative phrasing stage. The rules run before the text, which is what lets the system
refuse and block, and page-level provenance is carried by the data structures, which is what makes
every answer citable. On ten scenarios the pipeline passes all ten against two for a retrieval-only
baseline, and it answers in a median of 2.7 ms with a worst case of 5.5 ms.

The honest summary is that the reasoning works and the coverage is thin. Ten scenarios test the
thresholds we chose to test, and both defects found after the first run were found by asking
questions outside that set. Future work, in the order we would do it: extend the scenario set to
every rule and every boundary, measure the language model path for latency and for grounding failures
at scale, add the embedding retriever and measure what it buys, and connect a real student record so
the system stops depending on what the student types.

## References

1. Faculty of Artificial Intelligence and Data Management, Badr University in Assiut. *Undergraduate
   credit-hour programmes regulation*, 2023, 60 pages. Source document for every rule, page reference
   and course entry in this project (`data/BUA-AIDM-regulation-2023.pdf`).
2. S. Robertson and H. Zaragoza. The probabilistic relevance framework: BM25 and beyond. *Foundations
   and Trends in Information Retrieval*, 3(4):333-389, 2009.
3. CSC4103 Intelligent Systems, course project assignment brief, School of AI and Data Management,
   BUA, Fall 2026.
4. Python Software Foundation. Python 3 standard library (`json`, `re`, `math`, `csv`,
   `dataclasses`, `unittest`), version 3.9 and later.
5. `openpyxl`, for reading the course spreadsheet. `PyMuPDF`, for the regulation page images.
   `FastAPI` and `uvicorn`, for the HTTP API. `matplotlib`, for the figures. `Streamlit`, for the
   secondary interface. All open source, all cited with the version pinned in `requirements.txt` and
   `web/requirements.txt`.
6. The project repository, including the code, the data files with their page references, the
   evaluation harness and the test suite: <https://github.com/Aboelyazed21/RAG_System>.
