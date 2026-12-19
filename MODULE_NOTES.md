# Why each module is built this way

One page per module. The defence is individual, so each of you should be able to explain his own
part in two sentences and survive the follow-up question.

---

## 1. Knowledge layer - `csc4103/graph.py`, `data/course_graph.json`

**What it does.** Reads the Courses and Prerequisites sheets, builds a directed graph where an edge
`a -> b` means "a must be passed before b", and answers prerequisite questions by walking that
graph: direct prerequisites, the full chain to the base courses, what a course unlocks, and the
longest chain.

**Why a graph and not a lookup table.** A table answers "what is the prerequisite of X" for one
hop. The regulation's own rules are two and three hops deep: to say whether AIN4102 can be taken
you need AIN3102, and to know when AIN3102 is possible you need CSB2104 and CSB1101. A table would
need one row per pair; the graph answers any depth with the same walk, and it detects the cycles
that a table would hide.

**Why plain Python instead of networkx.** The whole component installs with `openpyxl` alone. The
graph is 104 nodes and 82 edges: a dictionary of adjacency sets is enough, and it removes the risk
of a library version failing on the lab machine. `networkx` would be fine; it is not needed.

**If asked "what is the hardest part".** The direction of the edges and the data audit. The sheet
mixes three sources of evidence (course description, requirement table, study plan) and one of them
contradicts the others in nine places. The graph keeps the two authoritative sources and reports
the rest instead of averaging them.

**What it does not do.** It does not decide which programme you are in, and it does not repair the
eleven prerequisite codes that name no course.

---

## 2. Retrieval layer - `csc4103/retriever.py`, `csc4103/corpus.py`

**What it does.** Cuts the sources into 175 chunks (104 course entries, 11 regulation articles, 60
regulation pages), gives each chunk its page, and ranks them with BM25. A retrieved course chunk
carries `chunk_id = course:CODE`, which is exactly the node id in the graph, so a chunk can be
joined to its node without a lookup table.

**Why BM25 and not embeddings.** The brief says it must run offline with no API key. BM25 is forty
lines of standard library, it is deterministic, and every score can be explained: term frequency,
document length, inverse document frequency. An embedding model would add a 90 MB download and a
black box to explain at the defence, for a corpus of 175 chunks.

**Why the Arabic normalisation.** The regulation is Arabic and the PDF text layer writes the same
word three ways (أ إ ا, ة ه, ى ي). Without folding those and stripping the definite article, a
student's question misses the passage. `normalize()` does the folding; it is ten lines and it is
the difference between finding Article 8 and not finding it.

**What it does not do.** It is lexical. If the student paraphrases with no shared word, it misses.
`sentence-transformers` can be switched on and is never required.

---

## 3. Reasoning layer - `csc4103/rules.py`

**What it does.** Fifteen rules, each transcribed from an article with its page. The engine runs
forward: it starts from the facts it was given, fires every rule, collects the facts the rules
derive, and runs again until nothing new appears. Each firing produces a WHY trace: the premises,
the source of each premise, the fact derived, and the conclusion.

**Why forward chaining and not a pile of ifs.** Because rules feed each other, and the trace has to
show it. Probation derives `load_cap = 12`; the maximum-load rule reads that fact and takes the
smaller of it and the CGPA band. In the trace you can see "R2 already capped the load at 12 hours,
derived by R2, p.14". With a pile of ifs the same answer appears with no explanation of which rule
produced which number.

**Why the numbers are constants at the top of the file.** Every one has the article and page beside
it. If the regulation changes, one line changes, and the trace still points at the right page.

**Why a rule can block.** The regulation forbids things, it does not only describe them. A rule
that fails with severity `block` stops the agent from composing a positive answer. That is what
makes the system safe on the failure scenarios: retrieval alone answers "yes" to a registration
that Article 9(5) forbids.

**The conflict you will be asked about.** Article 8 gives 15 hours to a CGPA between 1.00 and 2.00;
Article 16(5) puts that same student under probation at 12. The engine takes 12 and prints both
premises. Say it plainly: the stricter article wins, and the trace shows why.

**What it does not do.** It does not invent a rule for anything the regulation does not state. If a
question needs a number that is not in an article, no rule fires and the system says it does not know.

**The three rules a what-if reaches.** R13 reads the general classification off the table on p.14 and
states what the same CGPA line does to the warning line, the load cap and the graduation minimum, so
"what is my classification" is answered as an eligibility question too. R14 turns a letter grade the
student names into points with the table on p.13 and decides whether it counts as a pass; the passes
feed the prerequisite rule through working memory, exactly like the probation rule feeds the load
cap. R15 takes a level the student states, derives it for the project rule, and says so when the
passed hours give a different level.

**Where the scale lives.** `SCALE` at the top of the file holds the range each student number has to
sit on, with the article that sets it. It is data, not a check inside a rule, because a value outside
it is not a wrong answer to compute: it is a value the regulation cannot hold, and the agent refuses
it before a rule runs. The values themselves are the regulation's: 4.00 for A+ (Art 16(1), p.13),
136 hours (Art 17(1), p.16), four levels (Art 12(1), p.10), a percentage of teaching hours for
attendance (Art 11(1), p.9).

**Where provenance lives.** `Facts.sources` records whether a value came from the question, the demo
record or a typed-in flag, and `Facts.source_of()` turns that into the words the WHY trace prints
(`[stated in the question]`, `[the demo record]`). The rules print it on every premise, so an answer
built from two different sources is never ambiguous.

---

## 4. Agent layer - `csc4103/agent.py`

**What it does.** One pipeline: parse the question (course codes, numbers, intent), run the rules,
retrieve the supporting passages, compose the answer. Three outcomes are possible: `answer`,
`blocked` (a blocking rule failed), `unknown` (no rule and no passage).

**Why the rules run before retrieval and before composing.** If the text were composed first, a
retrieved paragraph could be pasted into a confident answer that the rules contradict. Running the
rules first means the answer is shaped by the verdict, not patched afterwards.

**Why it refuses.** An answer that is plausible and wrong is worse than no answer for a student
planning a semester. The refusal is explicit: "I do not know. Nothing in the regulation text I have,
and no rule I can apply, answers this." A question about tuition fees gets that, and so does a
course code that is not in the regulation.

**Why "not told" is different from "no".** If the student asks about his load and gives no CGPA, the
system says the cap depends on the CGPA and prints the bands. It does not assume 2.00.

**Why the stated facts are parsed before the rules, in their own module.** `csc4103/stated.py` has one
job: read what the question says about the student, keep the words it came from, and report the values
the regulation cannot hold. It is not inside `agent.py` because it is the one part of the pipeline
that reads language rather than data, and because the tests have to be able to check it on its own
(`parse_stated("معدلي ٣٫٠")` is 3.0). It is not inside `rules.py` because the rules must stay a
transcription of the articles: a rule that also guessed at a sentence would stop being auditable.

**Why a stated value overrides the record instead of filling a gap.** The record is a demo, and the
question is the student's own hypothesis. Filling only the empty fields would answer "my GPA is 3"
with the record's 2.40 whenever the record had a CGPA, which is exactly the failure the feature
exists to fix. The override is per answer (the facts are copied first), and the answer prints the
record's value beside the stated one, so nothing is hidden.

**Why the two new verdicts.** `invalid` and `clarify` are not answers: one is a rejection of a value
the regulation cannot hold, the other is a question for the student. They exist so the interface can
show them differently and so the model path can skip them: a rejection is not prose to rephrase, and
a model asked to word a question might word it into an answer.

---

## 4b. Analysis layer - `csc4103/analysis.py`

**What it does.** Takes the facts, the rule outcomes and the course graph, and reasons over them
together: which rule actually binds, what else the same gap blocks, what passing the missing course
opens, what the arithmetic is, what the plan is, and which value nobody gave. It writes nothing
that a rule or the regulation's tables do not already contain.

**Why it is a separate module from the rules.** A rule answers one question and must stay that way:
R3 answers "is the load within the cap", and it is checked once, on the numbers it was given. The
analysis answers the student's question, which is a different shape - it needs the same figures in
relation to each other, and it needs the graph walked in both directions. Keeping it out of the rule
table is also what keeps the verdict safe: `agent.py` still decides blocked / answer / unknown from
the rule outcomes, and the analysis can never add a blocker or clear one. A registration answer is
not a refusal because the student is 51 hours short of a degree he is not applying for today.

**Why every figure is recomputed from the regulation's constants.** The analysis reads
`rules.TOTAL_CREDITS`, `rules.CLASSIFICATION`, `rules.GRADE_POINTS` and `rules.LOAD_BANDS`, the same
objects the rules read. A figure in the analysis therefore cannot drift from the rule that states
the same figure; a test asserts the two agree.

**Why the projections are shown with their terms.** "Your CGPA becomes 2.47" is not checkable by a
student; `(2.40 x 85 + 3.00 x 12) / 97 = 2.47` is. The weight is stated as an assumption (the passed
hours stand in for the graded hours), because the regulation's CGPA is averaged over graded hours and
the record does not carry the failed ones.

**Why the model may not rewrite the analysis block.** The block is printed under the answer verbatim.
The model is shown it in the brief so it can repeat a figure in its own prose, and the grounding
check makes those figures legal; but the order of the plan, the citations and the arithmetic stay
the engine's. A phrasing that drops a plan step or a citation is thrown away, and the template
answers - the same rule the rest of the model path already follows.

**What it does not do.** It does not decide the verdict, it does not invent a deadline (the
regulation sets conditions, not calendar dates; the only dates it quotes are the regulation's own
two-week and ten-week marks in Article 10), and it does not fill a value nobody gave: it names it.

---

## 5. Explanation layer - `csc4103/explain.py`, `csc4103/phrasing.py`

**What it does.** Builds four sections from grounded material only: the answer, what it means for
this student, what to do next, and the sources with pages. Then the full WHY trace.

**Why templates and not a language model.** Every sentence that states a rule or a number is built
from an outcome the engine proved, so the text cannot drift from the facts. It is also reproducible:
the same question gives the same answer at the defence and in the report.

**Where the model goes, and what it is allowed to do.** `phrasing.py` holds the whole model path;
`LLMComposer` in `explain.py` is the only caller. The model is asked for three pieces of prose and
nothing else: `answer` (what the result is), `meaning` (what it means for this student) and `next`
(what to do next). It is given a grounded brief: the question, the verdict label, the engine's own
three sentences, the rules that fired with their pages, the retrieved passages, and the fixed source
list. It must reply with JSON that echoes the verdict label:

    {"verdict": "BLOCKED", "answer": "...", "meaning": "...", "next": "..."}

The label is the engine's decision in one word - `BLOCKED`, `ALLOWED`, `NEEDS_REVIEW` - computed in
`phrasing.verdict_label()` from the rule outcomes, not from the prose. Echoing it is a cheap way to
make the model state the decision it is writing about, and comparing it back is the first check.

The provider lives in `llm.py` and is chosen by environment variable: `openai` for any
OpenAI-compatible endpoint (OpenAI, Groq, OpenRouter, Ollama, vLLM) or `gemini` for Google's REST
API. The body of the call is the only thing that differs between them. Both are asked for JSON mode
(`responseMimeType` on Gemini, `response_format` on the OpenAI shape), so a reply that is not JSON is
the provider misbehaving, not the model chatting.

Three details in `llm.py` exist because a live call went wrong once:

- The Gemini key is sent in the `x-goog-api-key` header, not as `?key=` in the URL. A URL ends up in
  logs, error messages and screenshots; a header does not.
- Every error string and every log line passes through `_redact()`, which replaces any `key=`,
  `api_key=`, `token=` value before the text leaves the function. The first live attempt printed the
  key inside an HTTP 400 message; that cannot happen now.
- A candidate whose `finishReason` (Gemini) or `finish_reason` (OpenAI) is not a clean stop is raised
  as an `LLMError`, so a half sentence never reaches the student.

The system prompt is passed per call, not swapped in a module global: the web server answers several
questions at once, and a global would leak one request's prompt into another's call.

**Three checks, and why each one exists.** The first live run of the model path is the reason there
are three.

1. *The label must match.* The model once wrote "yes, you can register AIN4102" while the rule that
   mattered had status `UNKNOWN`. Numbers cannot catch that, so the echoed label is compared to the
   engine's.
2. *The grounding check.* Every number, course code, page and article in the three slots must already
   be in the brief (`llm.check_grounded`), or the reply is thrown away. This is the check that
   catches "you need 150 credit hours" and "take CSC9999 first". Course codes are compared after
   normalising spacing and case, because the model writes "AIN 3104" as often as "AIN3104", and
   before that fix a real code read as an invented number.
3. *The verdict must not be contradicted.* `phrasing.verdict_conflict()` looks for a permission claim
   ("you can register", "ينفع تسجل", "مسموحلك") when the engine blocked or could not decide, and for
   a refusal claim ("لا يمكنك", "you cannot") when it allowed. A negation in front of the claim
   cancels it, and the window is the clause, not two words, because Egyptian puts the future marker
   between them ("مش هتقدر تسجل" is a refusal, not a promise).

**Where the phrased text goes.** `LLMComposer.render` writes the three slots back into the answer
sections, so the web API, the Streamlit app, the CLI and the WHY page print the same words. The
frame around them - the section headers, the WHY trace, the next-step list, the source list - is
rendered by `Composer.render` from the engine's own data, so switching the model on cannot drop or
reword a citation. The badge line carries the guardrail result as well as the provider, which is
what makes the check visible in a demo.

**A refusal is never sent.** When the engine's verdict is `unknown` the model is not called at all:
a refusal is not prose to rephrase, and a model asked to word it might word it into an answer. The
same rule blocks the other direction, in retrieval mode: a model that replies "not in the
regulation" about a question the engine already matched does not overwrite the engine's answer; the
trace records the refusal and the engine's answer stands.

**Why it can never break the demo.** No key, a bad key, a timeout, an HTTP error, a reply that is not
JSON, a mismatched label, a rejected phrasing: each one falls back to the template answer with the
reason logged and shown in the badge. Retries back off 1s, 2s, 4s, then it stops. A phrasing that
passed every check is cached, so a repeated question makes no API call.

**The defence answer.** "The model is a writer, not a decider. It never sees anything we did not
retrieve or prove, it has to echo our verdict, it cannot contradict it, and its text is checked
against the brief before we show it. If it invents a course code or argues with the verdict, we throw
its answer away and show the template." The tests prove each of those cases with a stub client, so
you can run them live.

**Language.** English is the default and the templates write it in full. `i18n.py` holds an Arabic
catalogue for the frame only: the section headers, the refusals, "I do not know", the blocked
wording. `--lang ar` and the sidebar radio use it, and print a note that the rule text is still
English until the LLM composer is configured. The switch never touches the evidence: the Arabic
article text, its English rendering, the page numbers and the trace are identical in both
languages, and the test suite checks exactly that. The composer is copied per request, so one
Arabic answer cannot change the language of the next one.

---

## 6. Interface - `app/streamlit_app.py`

**What it does.** A question box, the optional record inputs in the sidebar, the answer coloured by
verdict, the citations, an expander with the rule trace and another with the retrieved passages.

**Why Streamlit.** It is one file, it installs with pip, and it shows the trace without extra work.
The defence demo is: type a question, read the answer, open the trace, point at the page.

**Why the sidebar inputs are optional.** The system must not invent a CGPA. Empty inputs stay
unknown and the answer says which fact was missing.

---

## 7. Evaluation - `csc4103/evaluate.py`, `eval/results/`

**What it does.** Ten scenarios: four normal, three edge, three failure. Each states the verdict it
expects and the facts the answer must contain. The full pipeline and a retrieval-only baseline are
scored by the same checks, and the results go to a table, a CSV and a figure.

**Why a baseline.** Without it "100%" means nothing. The baseline is the honest straw man: top two
chunks, no graph, no rules, never refuses. It scores 50% on the normal questions, 0% on edge and
failure, and 20% overall.

**Why the edge cases are the boundary values.** 3.00 CGPA, 96 passed hours, 1.99 CGPA: the places
where an off-by-one in a threshold shows up. Those are the questions a student actually asks.

**What it does not measure.** Fluency, or questions outside the regulation. Ten scenarios is a smoke
test, not a benchmark; say so before the examiner does.
