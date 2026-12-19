cd csc4103_rag
pip install -r requirements.txt
streamlit run app/streamlit_app.py

# CSC4103 - AIDM regulation assistant (RAG, offline)

The three lines above are the whole setup. Run them from the folder that holds this README.

The app opens at http://localhost:8501. Type a question, press Ask. Nothing else is needed: no
API key, no model download, no internet. The same thing on the command line:

```
python -m csc4103 demo                     # the whole component on one screen
python -m csc4103 ask "What are the prerequisites of AIN4102?"
python -m csc4103 ask "How many hours can I register with a CGPA of 2.40?" --cgpa 2.40 --registered-hours 18
python -m csc4103 ask "What do I need to graduate?" --lang ar   # the whole answer in Arabic, see Language
python -m csc4103 ask "معدلي 3.0، إيه تقديري؟" --lang ar        # a what-if: the question states the facts
python -m csc4103 samples                  # the four worked what-if samples as markdown
python -m csc4103 eval                     # ten scenarios, the baseline, the table and the figure
python -m csc4103 stats                    # graph counts, longest chain, data problems
```

Python 3.9 or newer.

## What this is

A question answering system for the Faculty of Artificial Intelligence and Data Management
regulation (2023, 60 pages) and its 104 course entries. It answers from three things only: the
course graph built from the regulation's requirement tables, a rule table transcribed from the
regulation's articles, and the regulation's own text. Every answer carries the page it came from.
When it cannot answer, it says so.

## Team

Aboelyazed Hatem, Hassan Sebaey, Ghanem.

CSC4103 Intelligent Systems, School of Artificial Intelligence and Data Management, Badr University
in Assiut, Fall 2026. The three-person split of the work, the topic registration form, the data
decisions with their page evidence and the defence runbook are in `docs/`.

## The five layers and the flow

```
question
   |
   v
parse        course codes, intent, and the facts the question states (agent.py, stated.py)
   |
   v
rules        forward chaining, 15 rules, WHY trace (rules.py)   <-- can BLOCK here
   |
   v
analyse      several rules reasoned over together, every figure computed (analysis.py)
   |
   v
retrieve     BM25 over 177 chunks, page on each   (retriever.py)
   |
   v
compose      answer + meaning + next step + sources (explain.py)
   |
   v
phrase       optional: Gemini rewrites the three prose slots (phrasing.py)
             the verdict, the sources and the trace are already fixed
```

The order is the point. The rules run before any text is produced, and a rule can veto the
answer, so the system cannot talk its way past the regulation.

| layer | file | what it holds |
| --- | --- | --- |
| knowledge | `csc4103/graph.py`, `data/course_graph.json` | 104 courses, 82 documented prerequisite edges, `chunk_id = course:CODE` on every node |
| retrieval | `csc4103/retriever.py`, `csc4103/corpus.py` | 175 chunks: 104 course + 11 article + 60 page, BM25 with Arabic normalisation |
| reasoning | `csc4103/rules.py` | 12 rules, each with article, page and a WHY trace |
| agent | `csc4103/agent.py` | parse, then rules, then retrieval, then compose; refuses instead of guessing |
| explanation | `csc4103/explain.py`, `csc4103/phrasing.py` | template composer, plus the optional Gemini phrasing of the three prose slots; neither can change a verdict or a citation |
| interface | `app/streamlit_app.py` | question box, answer, citations, rule trace |
| evaluation | `csc4103/evaluate.py`, `eval/results/` | 10 scenarios, retrieval-only baseline, table, figure |

## Relation to the knowledge component

This repository keeps the contract the knowledge-and-data component established, so the two can be
used together or one after the other:

- node ids are the course codes, and every node carries `chunk_id = course:CODE`;
- an edge still means "source must be passed before target", with the page that states it;
- the exported `data/course_graph.json` is a superset of `AIDM_course_graph.json` from that package
  (same nodes, same edges, plus `page`, `level`, `semester` and the audit lists), so a retriever
  written against either file works.

What changed and why: the graph here is plain Python instead of `networkx`, so the whole system
installs with `openpyxl` alone, and the audit (dangling codes, cycles, courses without
prerequisites) is part of the same export rather than a separate report.

## The rules, and where each number is printed

| id | rule | article | page |
| --- | --- | --- | --- |
| R1 | level from passed hours: Freshman 0-<26, Sophomore 26-<62, Junior 62-<96, Senior 96-<136 | 12 | 10 |
| R2 | semester or cumulative GPA below 2.00: warning, probation, load capped at 12 | 16(5) | 14 |
| R3 | maximum load 21 / 18 / 15 / 12 by CGPA band, 18 for a new student, 21 if graduating this semester | 8(1) | 8 |
| R4 | minimum load 9, waived only if fewer than 9 hours remain to graduate | 8(1) | 8 |
| R5 | summer semester maximum 9 | 8(2) | 8 |
| R6 | a course may not be taken before its prerequisites are passed (checked on the graph) | 9(5) | 8 |
| R7 | field training opens at 68 passed hours, 5 hours over six weeks, no credit | 13(1)-(3) | 10 |
| R8 | graduation project opens at level 4 with 96 passed hours | 13(7) | 10 |
| R9 | 75 per cent attendance to sit the final exam | 11(1) | 9 |
| R10 | graduation: 136 hours, CGPA 2.00, zero-credit courses, 6 semesters, field training | 17 | 16 |
| R11 | dismissal at 4 consecutive or 6 total warnings | 21(1) | 18 |
| R12 | the course code must agree with its level and semester (data audit) | 20(1) | 18 |
| R13 | general classification from the CGPA: ممتاز 3.50+, جيد جدا 3.00-<3.50, جيد 2.50-<3.00, مقبول 2.00-<2.50, ضعيف 1.00-<2.00, ضعيف جدا <1.00 | 16(3) | 14 |
| R14 | a stated course grade read against the grade-point table: D- (1.00) is the lowest pass, F is zero, W and Abs are not passes | 16(1) | 13 |
| R15 | the level a student states, with the level his passed hours give beside it when they disagree | 12(1) | 10 |

Where two articles disagree, the engine takes the stricter reading and says so in the trace: for a
CGPA between 1.00 and 2.00, Article 8 allows 15 hours but Article 16(5) puts the student under
probation at 12, so 12 wins and both premises appear in the WHY.

## Gemini writes the prose (optional)

The pipeline decides; Gemini writes the words. Off by default: with no key, no network and no model
every answer comes from the templates and the badge says so, so the demo cannot break in front of the
examiner. On, the model rewrites three pieces of prose - what the result is, what it means for the
student, what to do next - and nothing else.

What never comes from the model, on any path:

| kept by the engine | where the student sees it |
| --- | --- |
| the verdict: blocked / answered / not in the regulation | the badge, and the first line of a blocked answer |
| the rules that fired, with their article and page | the WHY trace, the rule cards on the WHY page |
| the numbered sources with their pages | the Sources panel and the numbered citations under the answer |

### How a phrased answer is produced

1. `rules.py` runs and `retriever.py` retrieves; `explain.Composer` composes the answer as it always
   did: answer, meaning, next steps, sources, trace.
2. `phrasing.Phraser` sends a grounded brief: the question, the verdict label
   (`BLOCKED` / `ALLOWED` / `NEEDS_REVIEW`), the engine's own three sentences, the rules that fired
   with their pages, the retrieved passages, and the fixed source list.
3. The model must answer with JSON that echoes the label:
   `{"verdict": "...", "answer": "...", "meaning": "...", "next": "..."}`.
4. Three checks run before a word reaches the screen:
   - the echoed label must equal the engine's label, or the reply is thrown away;
   - every number, course code, page and article in it must already be in the brief
     (`llm.check_grounded`), or it is thrown away;
   - the prose must not claim the opposite of the verdict (`phrasing.verdict_conflict`): "you can
     register" is rejected while the engine blocks, and "you cannot" is rejected while it allows.
5. On success the three slots are written back into the answer sections, so the web API, the
   Streamlit app, the CLI and the WHY page all show the same words. On any failure the template
   answer is used and the badge says why.

A refusal is never sent to the model: when the engine says the regulation does not answer the
question, its own sentence is the answer. The model cannot overrule a verdict in the other direction
either: if it replies that the passages do not cover a question the engine already matched, the
engine's answer stands and the trace records the model's refusal.

### Cost, cache and failure

- A verified phrasing is cached in `.cache/llm_answers.json`, so the same question asked twice makes
  one API call. `CSC4103_LLM_CACHE=0` turns the cache off; delete the file to reset it.
- A timeout, an empty reply, a rate limit or a rejected phrasing means the templates answer, and the
  badge says which check failed.
- Retries back off 1s, 2s, 4s. Extra keys go in `.env` as `GEMINI_API_KEY_2`, `GEMINI_API_KEY_3`; a
  rate-limited key rests for five minutes while the next one is used.
- The key travels in a request header, never in the URL, and credentials are stripped out of error
  messages before they are logged or printed.

Configuration is environment only. No key is ever written into the repository.

| variable | meaning | default |
| --- | --- | --- |
| `CSC4103_LLM` | master switch: `1` turns it on | off |
| `CSC4103_LLM_PROVIDER` | `openai` (any OpenAI-compatible endpoint) or `gemini` | `gemini` when `GEMINI_API_KEY` is set, else `openai` |
| `CSC4103_LLM_MODEL` | model name for that provider | `gpt-4o-mini` / `gemini-3.5-flash-lite` |
| `CSC4103_LLM_API_KEY` | the key | none (falls back to `GEMINI_API_KEY`) |
| `CSC4103_LLM_BASE_URL` | optional base URL, for Groq, OpenRouter or a local server | OpenAI |
| `CSC4103_LLM_TIMEOUT` | seconds per call | `20` |
| `CSC4103_LLM_MAX_TOKENS` | cap on the reply length | `2000` |

The two lines that turn it on, in a file called `.env` in the project folder (`.env` is gitignored):

```
CSC4103_LLM=1
GEMINI_API_KEY=...        # never commit or share this line
```

Or per command:

```
# Google Gemini
CSC4103_LLM=1 CSC4103_LLM_PROVIDER=gemini CSC4103_LLM_MODEL=gemini-3.5-flash-lite CSC4103_LLM_API_KEY=... python -m csc4103 ask "What do I need to graduate?"

# the same, in Arabic
CSC4103_LLM=1 CSC4103_LLM_PROVIDER=gemini CSC4103_LLM_MODEL=gemini-3.5-flash-lite CSC4103_LLM_API_KEY=... python -m csc4103 ask --lang ar "ينفع أسجل AIN4102؟"

# OpenAI, or anything that speaks /chat/completions (Groq, OpenRouter, Ollama, vLLM)
CSC4103_LLM=1 CSC4103_LLM_MODEL=gpt-4o-mini CSC4103_LLM_API_KEY=sk-... python -m csc4103 ask "What do I need to graduate?"
CSC4103_LLM=1 CSC4103_LLM_BASE_URL=http://localhost:11434/v1 CSC4103_LLM_MODEL=llama3.1 CSC4103_LLM_API_KEY=local python -m csc4103 ask "What do I need to graduate?"
```

Verified live on 17 December 2026 with `gemini-3.5-flash-lite`: six questions, five phrased by the
model with `guardrail passed`, one refused by the engine and therefore never sent. In all five the
verdict, the numbered sources and the WHY trace were identical to the offline run, byte for byte.
The before/after transcript is in `docs/samples-before-after.md`.

Arabic does not depend on the model: `csc4103/arabic.py` renders the rule sentences, the trace, the
next steps, the refusals and the course cards in Arabic from the same numbers the engine proved, and
the model, when it is on, only rewrites that prose more fluently.

## What-if questions: the question states the facts

The demo record answers "what is my classification" for one invented student. A what-if question
answers the same regulation for a student the question describes instead:

```
python -m csc4103 ask "معدلي 3.0، إيه تقديري؟" --lang ar
python -m csc4103 ask "My GPA is 2.0. What is my classification?"
python -m csc4103 ask "I passed CSB2104 and AIN3102. Can I register for AIN4102?"
python -m csc4103 ask "my GPA is 4.7, what is my classification?"
```

What the parser reads out of a question, in Arabic or English: the CGPA or the semester GPA, passed
credit hours, the level, the semester, registered hours, attendance, semesters completed, warnings,
courses passed or failed, and a letter grade for a course. Arabic-Indic digits and the Arabic decimal
separator are read (`معدلي ٣٫٠` is 3.0). Anything the question does not state keeps the record's
value.

Three rules govern what happens next, and they are the whole design:

1. **A stated value overrides the record for that answer only.** The answer then says which values it
   used and where each came from, under `Values used`: `CGPA 3.00: stated in your question (your
   record says 2.40)`, `credit hours passed 85: from the demo record`. The same provenance is printed
   on every premise in the WHY trace, so a mixed answer is never ambiguous.
2. **A value the regulation cannot hold is refused, not computed.** The scale is the regulation's own:
   a CGPA from 0.00 to 4.00 (Art 16(1), p.13), 0 to 136 passed hours (Art 17(1), p.16), level 1 to 4
   (Art 12(1), p.10), attendance 0 to 100 per cent (Art 11(1), p.9). Outside it the verdict is
   `invalid`, the answer names the value, the range and the article, and no rule runs. A load above
   the cap is not invalid - it is within the scale, and the load rule blocks it with its article.
3. **A missing value is asked for, once.** "What is my classification?" with no CGPA anywhere is
   `clarify`: one short question, with the page that needs it. A registration question with no passed
   list shows the prerequisite list first and asks for the one value it needs. Nothing is guessed.

The semantics of a what-if are the hypothesis, not the record: when a question names passed courses,
only those are checked for the prerequisite rule, and the block says so. Grades are read against the
printed table (R14), so "I got a C in CSB2104" is a pass and "I got an F in CSB2104" is a block.

## The analysis: several rules, not one at a time

A single rule answers a single question. A student asking whether he can register a course needs the
prerequisite rule, the load cap, the warning line and the graduation clock in one answer, plus what
each one implies. `csc4103/analysis.py` builds that from the run's own outcomes and the regulation's
own tables, and the answer prints it as a numbered block under the verdict:

| finding | what it computes |
| --- | --- |
| how the rules interact | which rule actually binds, what the others do to the same semester, and which table breaks where (the load bands break at 3.00/2.00/1.00, the classification bands at 2.50/3.00/3.50) |
| what this blocks, what it opens | the course graph walked both ways: what else the same missing prerequisite holds shut, and what passing it opens |
| the numbers | the arithmetic with its terms written out: `(2.40 x 85 + 3.00 x 12) / 97 = 2.47`, `136 - 120 = 16` hours left, the fewest hours the next band needs at 4.00 a hour |
| what this depends on | the value nobody gave, and how the answer would change without it |

The plan (`next`) is ordered by the graph and carries the regulation's own timing: drop before the
end of the second week (`Art 10(1), p.9`), the project only in autumn or spring (`Art 13(8), p.10`),
field training after 68 hours (`Art 13(3), p.10`).

Every figure is the engine's. The model still only rewrites the prose above the block; the block
itself is printed verbatim, and a phrasing that drops a plan step or its citation is thrown away.

`docs/analysis-samples.md` holds five worked analyses - a registration with its blocking chain and
plan, a classification with the CGPA the next band needs, a load cap, a graduation progress, and an
English projection - each with its verdict, its citations, its plan and its WHY trace.
`docs/what-if-samples.md` keeps the four what-if samples. Regenerate them with
`python -m csc4103 samples` and `python -m csc4103 samples --part whatif`.

## The robot's greeting

The robot in the input bar comes alive once: it rises from behind the bar, shows "مرحبا" (or
"Hello" in an English UI), holds for about two seconds and slides back down. Pure CSS and a small
`web/static/greet.js`, no dependency. It stays out of the way - not while the student is typing or
has a draft, not while an answer is being fetched or read - and `prefers-reduced-motion` turns the
slide into a plain fade. `?greet=hold` pins it up and `?greet=off` disables it, for demos.

## Language

English is the default. Arabic is complete without any model: the switch changes the answer, not just
the frame.

- `--lang en` (default) or `--lang ar` on `ask` and `demo`; a language radio in the app sidebar that
  relabels the interface too.
- What Arabic covers with no model: the rule sentence, the "what this means for you" line, the WHY
  trace with its premises and sources, the "what to do next" items, the refusals and the not-known
  messages, the course card, the prerequisite and unlock lists, and every interface label.
- What never changes with the language: the page numbers, the course codes, every number, the
  citations, and the regulation's own quoted text. The rule is paraphrased in Arabic and cited to its
  page; the quoted article text stays as the regulation prints it.
- How it is done: `csc4103/arabic.py` matches the English sentence the engine produced and rewrites
  it in Arabic with the same captured values. A sentence with no Arabic template yet is returned in
  English rather than mistranslated, and `python tests/test_all.py` checks that an Arabic answer
  contains no English rule text and keeps its pages.
- Where the language model fits: `explain.LLMComposer`. It gets the composed answer plus the rule
  payload, may rewrite it in the target language, and may not change a number, a course code, the
  verdict or a citation. It is optional in both languages.

## The graph in numbers

```
$ python -m csc4103 stats
course graph
  courses: 104
  edges: 82
  edges_documented: 82
  edges_study_plan_only: 0
  rule_rows: 4
  dangling_codes: 11
  dangling_rows: 11
  policy_excluded_rows: 0
  courses_without_prerequisites: 24
  cycles: 0
  longest chain: 5 courses (4 steps), 6 chain(s) tie
  CSB1101 -> CSB2104 -> AIN3102 -> AIN3201 -> AIN4103
  dangling codes: CSB2107, CSC2101, CSC2105, CSC2106, CSC2113, DSC3103, DSC4120, GNR1110, INF2102, MTH1108, MTH1210
```

chunks indexed: 175 (courses 104, articles 11, pages 60)

One real chain, from the graph only:

```
AIN4102 Fundamental of Cognitive Interaction with Robots   [Level 4, Semester 1, 3 h]
├── AIN3102 Machine Learning (1)   [Level 3, Semester 1, 3 h]  (documented, p.26)
│   └── CSB2104 Fundamentals of Artificial Intelligence   [Level 2, Semester 1, 3 h]  (documented, p.24)
│       └── CSB1101 Fundamentals of Computers   [Level 1, Semester 1, 3 h]  (documented, p.23)
└── AIN3104 Fundamentals of Robotics   [Level 3, Semester 1, 3 h]  (documented, p.26)
    └── CSB2104 Fundamentals of Artificial Intelligence   [Level 2, Semester 1, 3 h]  (documented, p.24)
        └── CSB1101 Fundamentals of Computers   [Level 1, Semester 1, 3 h]  (documented, p.23)
```

Evaluation (`python -m csc4103 eval`, `eval/results/results.md`, `figure.png`):

| slice | graph + rules + retrieval | retrieval only |
| --- | --- | --- |
| normal (4) | 100% | 50% |
| edge (3) | 100% | 0% |
| failure (3) | 100% | 0% |
| all (10) | 100% | 20% |

The baseline pastes the top two chunks and never refuses, so it answers "yes" to a registration
that the regulation forbids. That is the gap the rules close.

## Data decisions, and how each one was settled

The regulation disagrees with itself in five places. The system reports each one instead of hiding
it, and `docs/DATA_DECISIONS.md` records the page evidence row by row.

1. **Programme: all four, filtered on demand.** The document covers four programmes (CS, IT, AI, DS)
   and Levels 1 and 2 are common to all of them (p.24-27), so no single programme has to be chosen
   for the corpus. Every course answer prints the programmes that list it, and
   `build --programme AI` (or CS, IT, DS) narrows the graph when a question is about one programme.
2. **MTH1201, not MTH1210.** Discrete Mathematics is printed as MTH1201 on sixteen pages
   (twenty-one mentions, p.22 to p.48); MTH1210 appears once, in the Level 1 plan on p.28, on a line
   that already prints MTH1101 twice. MTH1201 is the course and MTH1210 is reported as a misprint.
3. **The eleven codes that name no course are misprints, two of them unresolved.** Seven are printed
   in one half of the document while the same prerequisite is printed with its real code in the
   other half (CSC2101 and CSC2113 for CSB2101, CSC2106 for CSB2103, GNR1110 for GNR1202, INF2102
   for INF3102, DSC3103 for DSC3105, DSC4120 for DSC4105), and two are identified by their own
   printed title (MTH1108 is MTH1102 Probability and Statistics, MTH1210 is MTH1201). For seven of
   those nine the edge is already in the graph under the real code, which is what makes the mapping
   evidence rather than a guess. CSB2107 (p.29) and CSC2105 (p.30, p.34) have no counterpart
   anywhere and stay unresolved. None of the eleven becomes a node and none of their edges is
   invented; an answer that would need one says the code is printed as a prerequisite but is not a
   course in this regulation. Repairing them would add one edge, take the documented set from 82 to
   83 and leave the policy inconsistent, so the project reports instead of repairing.
4. **DSC4104 has no credit hours anywhere.** It is described on p.59 and appears in no requirement
   table and no study plan, so its hours are blank, the note in the record says why, and the system
   says the regulation does not print them. Nothing was guessed.
5. **Edge policy.** The default keeps the 82 edges the course descriptions and requirement tables
   state. `build --policy all` also takes the study-plan-only edges (103 edges, 9 cycles, because a
   plan lists a course before its own prerequisite). For a prerequisite system, documented is the
   defensible default.

## Limits you should say out loud at the defence

- **The Arabic text layer of the PDF is unreliable.** `pdftotext` returns it in presentation order
  with broken ligatures. The eleven article chunks in `data/regulation_articles.json` were
  transcribed from the rendered page images, and each keeps the Arabic text, an English rendering
  and its page. The sixty page chunks are the raw text layer: usable for English, noisy for Arabic.
  Retrieval normalises the Arabic orthography (alef, ya, ta marbuta, diacritics) so it still works,
  but the article chunks are the trustworthy Arabic.
- BM25 is lexical. It will miss a paraphrase that shares no word with the regulation.
  `retriever.enable_embeddings()` upgrades it to sentence-transformers when that package is
  installed; it is never required.
- One regulation, one intake. There is no student record system, so anything about a specific
  student comes from what the user types in the sidebar or states in the question.
- The stated-fact parser is pattern based, not a parser for language. It reads the shapes a student
  actually types ("my GPA is 3", "معدلي ٣٫٠", "عدّيت 120 ساعة", "I got a C in AIN3101") and nothing
  else. When it misses a value the question states, the answer falls back to the record and says
  `from the demo record`, and a value it cannot use at all is refused with the article that sets the
  scale. It does not resolve a value against another: "my GPA is 3 after this semester" is read as
  the CGPA, not as a projection. Spelled-out numbers ("three point five") are not read; the
  clarifying question asks for the digit.
- The language model is optional and off by default. When it is on it only rewrites three pieces of
  prose: the verdict, the numbered sources and the WHY trace are fixed before the call. It has to
  echo the engine's verdict label, every number, code, page and article it writes is checked against
  the brief, and prose that argues with the verdict is thrown away. Without a key nothing breaks.
- The phrasing is only as good as the model. It sometimes repeats a citation it read in the brief, or
  writes "Article 9(5)" where the engine says "p.8". Those are grounded, so they pass the checks, and
  the Sources panel is still the citation list that counts. The three checks catch facts, not style.

## Repository layout

```
csc4103_rag/
├── README.md                  this file
├── MODULE_NOTES.md            one short note per module: why it is built this way
├── AI_DISCLOSURE.md           the disclosure line for the report
├── SUBMISSION_CHECKLIST.md    every brief requirement, and the file that satisfies it
├── docs/                      data decisions, the topic registration form, the defence runbook
├── requirements.txt
├── data/
│   ├── AIDM_Regulation_Course_Data.xlsx     the spreadsheet (source of truth)
│   ├── courses.csv, prerequisites.csv       the same data, for machines without openpyxl
│   ├── course_graph.json                    104 nodes, 82 edges, chunk_id on each node
│   ├── regulation_articles.json             13 article chunks: Arabic, English, page
│   ├── regulation_pages.json                60 page chunks from the PDF text layer
│   └── BUA-AIDM-regulation-2023.pdf         the regulation itself
├── csc4103/                   the package (graph, corpus, retriever, rules, analysis, agent, stated,
│                              explain, phrasing, llm, i18n, samples, cli)
├── app/streamlit_app.py       the interface
├── eval/results/              results.md, results.csv, summary.json, figure.png, demo_output.txt
├── docs/samples-before-after.md   the same five questions with the model off and on
├── docs/analysis-samples.md   five worked analyses, generated from the pipeline
├── docs/what-if-samples.md    four what-if samples, generated from the pipeline
└── tests/test_all.py          65 checks: python tests/test_all.py
```

Rebuild the graph after editing the spreadsheet: `python -m csc4103 build`.

## The model registry

Which model does which job is a config file, not code: `config/models.json`.

| role | models, in the order they are tried | job |
|---|---|---|
| analysis | gemini-3.5-pro, gemini-3.5-flash, openrouter | decide what leads and the first action |
| explain | gemini-3.5-flash-lite, gemini-3.5-flash, openrouter | write the prose |
| critic | gemini-3.5-flash-lite, openrouter | read the answer back; passed, changed or rejected |

`python -m csc4103 models` prints the table with each entry's state (ready, or why not).

The OpenRouter entries are an extra provider (OpenAI-compatible, `https://openrouter.ai/api/v1`).
The key comes from https://openrouter.ai/keys and is read from `OPENROUTER_API_KEY` in the
environment or in `.env`; with no key the provider is simply not offered and nothing else changes.
The free models listed there (`z-ai/glm-5.3:free` for analysis,
`nvidia/nemotron-3.5-lightning:free` for phrasing) are capped at 50 requests a day, so they are
fallbacks; override the model ids in `config/models.json` for anything heavier.

To add a model: add an entry to `config/models.json` (name, provider, model, `api_key_env`, and
`base_url` for an OpenAI-compatible endpoint), put the key in `.env`, restart. Nothing in the code
changes, and a missing key only removes that model from its role - the role falls back, then the
engine's own template answers.
