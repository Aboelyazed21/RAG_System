# Generative AI disclosure

The brief's rule is short: "Generative-AI tools may help you, but you must state how you used them and
explain every line you submit." This file is that statement. It has two parts, because generative AI
appears twice in this project: inside the product, as an optional phrasing layer, and in the making of
the product itself.

## 1. The statement, in one paragraph

Generative AI was used to help write the code, the data transcription and the documents in this
repository, and it is also a component of the system itself, where it may rewrite three pieces of
prose and nothing else. No answer the system gives, and no number in this project, depends on the
model being right: the verdict, the citations and the trace are computed by the engine before the
model is called, and the model is optional and off by default. Every file is in the repository and
runs end to end offline, and the checks in section 4 can be re-run by the examiner in about a minute.

## 2. Generative AI inside the product

This part is visible in the code and in the interface, and it can be demonstrated live.

**What it does.** When a key is configured, the model rewrites three pieces of prose per answer: what
the result is, what it means for this student, and what to do next. Nothing else. The model is
`csc4103/phrasing.py` and `csc4103/llm.py`; the only caller is `explain.LLMComposer`.

**What it may not do, on any path.**

- It may not decide the verdict. The verdict is computed by the rule engine before the call.
- It may not change a citation. The numbered sources are rendered from the engine's own list.
- It may not change the trace. The WHY trace is printed by the engine.
- It may not see a refusal. When the engine says the regulation does not answer the question, the
  model is not called at all.
- It may not survive a check. Three checks run before a word reaches the screen: the echoed verdict
  label must equal the engine's, every number, course code, page and article in the reply must
  already be in the grounded brief, and the prose must not claim the opposite of the verdict. Any
  failure falls back to the template answer, and the badge under the answer says which check failed.

**It is off by default.** With no key, no network and no model, every answer comes from the templates
and the answer card says so. The defence demo can therefore run entirely without a model, and the
offline path is the one the evaluation and the timing in the report measure.

**What was not generated.** The regulation text, the page numbers and the course data are the
document's, not the model's. The model never writes a citation, never writes a rule and never writes
a figure.

## 3. Generative AI in building the project

**Extent.** An AI assistant was used throughout: to draft and revise the code in `csc4103/`, `web/`
and `app/`, to transcribe and audit the course data, and to draft the documents in this repository,
including the report. We do not claim that any file here was typed without assistance.

**What that means for the defense.** The brief requires each member to explain every line he submits,
so the work that matters is the checking, not the typing. Every part of the system is small enough to
be read and explained: the rule engine is 15 functions, the graph is an adjacency dictionary, the
retriever is BM25 in a few dozen lines, and the pipeline is one function. `MODULE_NOTES.md` gives the
two-sentence explanation and the follow-up answer for each module, written for exactly this defense.

**What the model cannot vouch for, and what can.** A generated line is not evidence that the line is
right. What makes this submission checkable is that the claims are tied to the document: every rule
carries its article and page, every chunk carries its page, every edge carries its page, and the
`Notes` sheet of the spreadsheet records each uncertainty. Section 4 lists the checks that turn those
ties into something the examiner can verify in a minute.

## 4. What was checked, and how to re-check it

These are runnable, and none of them needs a key or a network.

| Check | Command | What it proves |
|---|---|---|
| The test suite | `python tests/test_all.py` | 87 checks, 0 failures: the rules, the parser, the analysis, the guardrails with a stub client, the Arabic path, the refusal path |
| The evaluation | `python -m csc4103 eval` | 10 scenarios, 100 per cent for the pipeline against 20 per cent for the retrieval-only baseline, and it regenerates `eval/results/` |
| The data audit | `python -m csc4103 stats` | 104 courses, 82 edges, 0 cycles, longest chain 5, 11 dangling codes, 24 courses without prerequisites |
| A rule against its page | open `data/BUA-AIDM-regulation-2023.pdf` at the page in `docs/DATA_DECISIONS.md` section 3 | the number the code uses is the number the article prints |
| An answer against its citation | ask a question in the interface, open the WHY page, open the cited page | the citation names the page that contains the rule the answer used |
| The offline claim | run any of the above with no network | nothing in the offline path calls out |

Three counts in the repository were stale when this file was written, and all three are now
corrected: the README and MODULE_NOTES quoted 175 chunks where the index has 177, 12 rules where the
engine has 15, and 65 tests where the suite now has 87. The two newest tests are regression tests for
the two defects described in section 5.2 of the report.

## 5. What each member must be able to explain

The defense is individual, and every member is asked about the whole system. The five questions below
are the ones a reader of this file should be able to answer without notes; `MODULE_NOTES.md` has the
answer to each, module by module.

1. **Why the rules run before the retrieval and before the text.** Because a retrieved passage can
   otherwise be pasted into a confident answer the rules contradict, and because the trace has to
   exist before the prose does.
2. **How a rule can stop an answer.** A rule that fails with severity `block` sets the verdict to
   `blocked`, and the composer is not allowed to write a positive answer. That is the difference
   between this system and the baseline on scenarios S7 to S9.
3. **Where a citation comes from.** From the chunk, the rule or the edge that carries the page. No
   citation is typed into a template.
4. **What the language model is allowed to do, and what happens when it misbehaves.** Three pieces of
   prose; three checks; a fallback to the template; the badge says which check failed.
5. **What the system does when it does not know.** It says so, with the page that would have
   answered, or it asks for the one value it is missing. It does not assume a CGPA.

## 6. Declaration

By submitting, each member states that he has read this file, that it describes how the work was
produced, and that he can explain the parts of the system listed in section 5. The four items below
are the ones only the team can confirm, because they are about what a person did rather than about
what the repository contains. They are to be ticked by the team before submission.

- [ ] We have read this disclosure and it is accurate for the whole team.
- [ ] We have each re-run the three commands in section 4 on our own machine.
- [ ] We have each read the module notes for the part we are asked about, and can answer the five
      questions in section 5 without notes.
- [ ] No other generative tool was used in a way this file does not describe.

| Member | Signature | Date |
|---|---|---|
| Aboelyazed Hatem Aboelyazed | | |
| Ghanem Mohamed | | |
| Hassan Sebaey | | |
