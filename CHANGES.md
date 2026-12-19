# Changes: the advisor reasons over several rules, and the robot says hello

Two additions. The engine now analyses a question across several rules instead of answering one at
a time, and the chat UI's robot greets the student once. The previous changes (stated facts, and
Gemini writing the prose) are below, unchanged.

## 0. What is not in this build: the multi-model registry

The next version splits the model work across roles (one model analyses, a second writes the
wording, a third reviews the answer, each with a fallback) and puts the models in
`config/models.json` so adding one is a config change. That code exists in this zip as staged,
unwired modules - `csc4103/models.py` and `config/models.json` - and the app deliberately does not
call it: `csc4103/agent.py` builds one composer, exactly as before. Nothing in the running app
depends on it, so a missing key, a bad base URL or a half-written registry cannot stop the advisor
from answering. It ships unwired rather than half-connected, and it is the next version's work.


## 0. This build: the model registry, numbers in words, history, PDF, and a light theme

### The model registry, wired

Three roles, each with its own models and its own fallback, in `config/models.json`:

| role | first | then | last | what it does |
|---|---|---|---|---|
| analysis | gemini-3.5-pro | gemini-3.5-flash | openrouter (asleep without a key) | reads the engine's findings, decides which one leads, the order to read them in, the first action |
| explain | gemini-3.5-flash-lite | gemini-3.5-flash | openrouter | writes the three prose slots |
| critic | gemini-3.5-flash-lite | openrouter | - | reads the answer back against the facts; passed / changed / rejected |

Adding a model is an edit in `config/models.json` plus its key in `.env`: the code never changes.
The OpenRouter entries are present for all three roles with `provider: "openai"` and
`base_url: https://openrouter.ai/api/v1`, and they stay asleep until `OPENROUTER_API_KEY` is set -
the key is read from the environment, never written in a file.

Cost and latency guards: the analysis role is skipped when the engine found nothing to analyse; the
explain role is skipped when there is nothing to explain; the critic runs only when the verdict is
`blocked` or the answer is longer than 700 characters; every call is cached by role + system +
prompt (the prompt already carries the question and a hash of the facts), so an identical question
costs nothing the second time. Any failure in any role falls back inside the role, then to the
engine's own template - never an error page. The badge under each answer names the model that
analysed, the one that wrote, and what the critic did.

**The worked disagreement.** `tests/test_all.py::test_the_critic_runs_on_a_blocked_answer_and_can_correct_it`
is the case in miniature: the analysis model says the missing prerequisite is what holds the course
out, the explain model opens on the load cap instead ("you are inside the 18-hour cap, so the load is
fine" - true, and not the answer), and the critic returns `fix` with a corrected paragraph that
passes the guardrails, so the badge reads `changed` and the answer carries the corrected text with
the engine's verdict, numbers and citations untouched.

### Numbers written in words

`csc4103/words.py` rewrites a spoken number into digits before `stated.py` parses, and refuses to
guess. Read now: "معدلي ثلاثة ونص" (3.5), "اتنين فاصلة خمسة" (2.5), "my gpa is three point five"
(3.5), "my gpa is two and a half" (2.5), "عديت مية وعشرين ساعة" (120 hours). Still asks: a bare
"تلاتة" - a number was spoken but nothing said what it is - so the answer returns the clarifying
question ("كام الـCGPA بتاعك؟") instead of picking a meaning.

### The guardrail bug: a stated number is never an invented number

The badge said `rejected, invented number(s): 3.5` on a question that stated the CGPA in words. The
guardrail compared the prose against the engine's payload only, and the student's own number was in
the question, not in the payload. `llm.stated_numbers_text()` now puts every value the parser
extracted - as digits and as the student typed it - into the payload and into the allowed set, so the
prose is kept and the badge reads `guardrail passed`. Regression:
`test_a_number_the_student_stated_is_never_invented`.

### Chat history, and the PDF export

The sidebar keeps conversations in the browser (`localStorage`, no account, no upload), each row
with a title, a count and a delete action; clicking one reopens it, and it survives a reload. The
answer card has a PDF button: the server renders the question, the verdict, the analysis block, the
sources with their pages and the WHY trace summary on A4, Arabic right to left, and the browser saves
`csc4103-<answer id>.pdf` to the student's downloads - no print dialog. The same button is on the WHY
page. `POST /api/export` is the endpoint; `csc4103/pdfexport.py` is the renderer.

### The light theme

Grey and white base, dark text, and a 1px gold hairline on the header, the cards, the composer, the
source panel and the sidebar - a metallic edge, never a fill, so text stays dark on light. The same
gold edge is drawn on the PDF cards. No purple in the new surfaces.

### General mode, and the honest split

Advisor mode is the default and is unchanged for anything about the regulation, courses, CGPA,
registration, warnings or graduation: the engine computes, the citations and the WHY trace stay.
General mode answers everything else conversationally, with no citations and a badge that says it is
a general answer, not from the regulation, and not authoritative for an academic decision. The split
is one-sided on purpose: a question that could touch the student's academic situation goes to the
advisor (an academic intent, a stated value, an article or page reference, a named course, or a
strong regulation hit), and general mode refuses and hands over when a regulation question slips
through - the model is told to reply `NOT_ADVISOR`, and any answer that cites an article, a page or a
course code is thrown away. A small toggle in the composer switches mode by hand.

### What is not in this build, honestly

- **Nothing ran against a live model.** There is no Gemini key in this environment and no route to
  Google, and the OpenRouter key had not arrived when this was built. Every model path above was
  exercised with the stub client the tests already ship (`StubClient`, `RoleRouter(clients=...)`),
  and the OpenRouter entries are configured but have never been called.
- **The ChatGPT-style layout is partial.** The sidebar (new chat, list with delete, collapses on
  narrow screens), the pinned composer that grows as you type, Enter to send, Shift+Enter for a new
  line, the copy and regenerate buttons on the last answer, the model badge under each answer, and
  suggestion chips in the empty state only are all in. The conversation is not yet a strict
  alternating message column, and the answer is revealed with a short fade rather than true
  token-by-token streaming.
- Two inner blocks of the answer card (the values used, and the next step) still render on the old
  dark fill; the rest of the interface is light. Cosmetic, and next.

## 1. The analysis: several rules reasoned over together

The student's priority was analysis quality. The engine answered one rule at a time: a list of rule
verdicts, no relation between them, no arithmetic, no plan. Now `csc4103/analysis.py` computes a real
analysis from the same facts, the same rule outcomes and the same regulation tables, and the answer
prints it as a numbered block under the verdict.

**What the block contains, and where each number comes from**

- **How the rules interact.** Which rule binds, and what the others do to the same semester. A
  registration answer now reads the prerequisite rule, the load cap, the warning line and the
  graduation clock together, and says which one holds the course out (`Art 9(5), p.8`) and which
  ones only shape the semester around it (`Art 8(1), p.8`, `Art 16(5), p.14`, `Art 17(1), p.16`). It
  also says where the tables break differently: the load bands break at 3.00 / 2.00 / 1.00 and the
  classification bands at 2.50 / 3.00 / 3.50, so a CGPA can change the band without changing the cap.
- **What this blocks, and what it opens.** The course graph walked both ways: the missing
  prerequisite, whether that prerequisite is itself open, every course it gates (so "leaving
  AIN3104 unpassed keeps AIN3205 shut as well"), and what the target course opens in turn.
- **The numbers.** The arithmetic with its terms written out: `(2.40 x 85 + 3.00 x 12) / 97 = 2.47`,
  `136 - 120 = 16` hours left and how many semesters that is at the cap, the credit hours the plan
  adds and which threshold they cross (68 for field training, 96 for the project).
- **What the next classification needs.** Solved from the printed table, not estimated: the fewest
  hours that reach the next band even at 4.00 a hour, and the average a given number of hours needs
  (`(2.50 x 97 - 2.40 x 85) / 12 = 3.21`). When the scale cannot reach it, the answer says so and
  gives the minimum hours instead.
- **What this depends on.** The value nobody gave, named instead of guessed: the graded hours behind
  the CGPA, the semesters completed, whether the field training is done. Where a conclusion has two
  branches ("pass AIN3104 this semester and you can take AIN4102 next; if not, the semester after"),
  both are stated.

**The plan is ordered and dated by the regulation.** `next` is now the analysis's plan, ordered by
the graph and carrying the article behind every step. The timing comes from the regulation itself:
dropping a course before the end of the second week with the adviser's approval (`Art 10(1), p.9`),
what is left after that week (`Art 10(2), p.9`), the project only in autumn or spring
(`Art 13(8), p.10`), field training after 68 hours (`Art 13(3), p.10`). No calendar date is invented.

**Two new parses feed it.** `stated.py` now reads the hypothetical a question puts - "if I take 12
more hours and get a B average" (`hours_more`, `average_grade`), the band it aims at ("to reach جيد
جدا"), and a completed field training ("والتدريب خلص"). All of them appear in the `Values used` block
with their source.

**The verdicts did not move.** `agent.py` still decides blocked / answer / unknown / invalid /
clarify from the rule outcomes, and the analysis can neither add a blocker nor clear one: a
registration question does not become a refusal because the student is 51 hours short of a degree he
is not applying for today. `invalid` and `clarify` answers get no analysis at all.

**Bug fixed: "معدلي 3" answered with the load cap.** The intent router sent a bare CGPA statement to
no intent, the answer fell back to every rule the record fired, and the load rule's pass sentence
became the answer. A question that names the CGPA - "معدلي 3", "معدلي 2.5", "my GPA is 3.2",
"إيه تقديري؟" - is now a classification question: the band from the table on p.14 leads, and the load
cap follows as a consequence underneath it. A stated load still wins over that when the question
really is about hours ("can I register 15 hours with a CGPA of 1.99" is still a load question).

**The model still only phrases.** The analysis block is printed verbatim. The model is shown it in
the brief (so it may repeat a figure) and may rewrite only the prose above it. Two guardrails were
extended: a phrasing that drops a plan step or the article behind it is thrown away, and a projected
figure ("your CGPA becomes 2.47") is allowed beside the word CGPA only when the analysis case is a
projection - the student's own number still cannot be swapped.

## 2. The robot's greeting in the chat UI

`web/static/greet.js` and a block in `app.css`. The robot that sits in the input bar rises from
behind it, shows a short bubble - "مرحبا" in the Arabic UI, "Hello" in an English one - holds for
about two seconds and slides back down.

- **Pure CSS and vanilla JS**, no dependency and no build step. The movement is a transform on an
  absolutely positioned layer clipped by its own box, so nothing reflows: measured, the input row is
  pixel-identical with the greeting up and with it disabled.
- **It never interrupts.** Not while the student is typing or has a draft, not while an answer is
  being fetched, and not for 12 seconds after an answer lands, when it is being read. It runs once
  on load and at most once every 45 seconds; leaving the tab and coming back is the other moment it
  is allowed to run.
- **`prefers-reduced-motion`** turns the slide off and leaves a plain fade in and out.
- **Both directions.** Everything is logical-property based: in RTL the robot is at the right of the
  input and the bubble points right at it; in LTR it mirrors. Both were rendered and checked.
- **Nothing is left behind.** The layer is `pointer-events:none` and takes no layout space; after it
  goes, the composer area is pixel-identical to a page that never greeted.
- Two URL flags exist for demos and the screenshots below: `?greet=hold` pins it up, `?greet=off`
  disables it.

## Verified

- `python tests/test_all.py`: **65 checks, offline, no key needed**. The 49 that existed still pass
  unchanged; 16 are new: the bare-CGPA routing (the bug above), the multi-rule synthesis on a
  registration question, the blocking chain naming both gated courses, the ordered and cited plan,
  the projection arithmetic (`2.4742` from `(2.40 x 85 + 3.00 x 12) / 97`), the CGPA the next band
  needs (2.50, six hours at 4.00, 3.21 over twelve), a target the scale cannot reach, the load-cap
  excess and the Article 10 deadline, graduation progress (16 hours, one semester, every Article 17
  condition), the named unknown, no analysis on a refusal or a clarifying question, the Arabic
  analysis, the model rewriting the prose but not the block, the plan guardrail, and that the
  analysis changes no verdict.
- `python -m csc4103 eval`: still 100 per cent on the ten scenarios against a 20 per cent
  retrieval-only baseline.
- `python -m csc4103 samples > docs/analysis-samples.md`: five worked analyses generated from the
  real pipeline - a registration with its blocking chain and plan (Arabic), a classification with
  the CGPA the next band needs (Arabic), a load cap with its drop deadline (Arabic), a graduation
  progress with 16 hours left (Arabic), and an English projection. `--part whatif` regenerates the
  four earlier samples.
- The web server was started and the answer card rendered in Chrome at 1400 px: the analysis block,
  the values-used strip, the plan and the source chips all appear inside the answer card. The
  greeting was captured mid-greeting and after it had gone, in RTL, and separately in an LTR
  harness.

## Tested against the live Gemini API, and tested with a stub - honestly

- **Nothing in this change was tested against the live Gemini API.** There was no key in the
  workspace and no network route to Google's endpoint, so every model-path check in this change used
  the stub client the tests already ship (`StubClient`), which replies with the JSON shape the
  phraser asks for.
- **Everything else was run for real**: the rule engine, the analysis arithmetic, the graph walks,
  the composer in both languages, the HTTP API, the rendered UI and the screenshots.
- With the stub, the model path shows: the phrased lead replacing the engine's lead while the
  analysis block survives verbatim; the plan guardrail rejecting a reply that keeps one action line
  out of four (`the plan lost steps (1 of 4 action lines kept)`); and a projected CGPA (2.47)
  accepted beside the word CGPA only because the case is a projection.
- With a key, `CSC4103_LLM=1` phrases the same answers through `gemini-3.5-flash-lite`; the
  guardrails are unchanged and the templates still answer when a call fails or a reply is rejected.

## How to run it

```
pip install -r requirements.txt
python tests/test_all.py                      # 65 checks, offline
python -m csc4103 samples > docs/analysis-samples.md
python -m csc4103 ask "معدلي 3" --lang ar
python main.py                                # http://127.0.0.1:8000
```

## Files touched

```
csc4103/analysis.py     new: the analysis layer (interactions, chain, arithmetic, plan, unknowns)
csc4103/rules.py        LOAD_BANDS + load_cap_for (R3 reads the table now), the hypothetical fields
csc4103/stated.py       hours_more, average_grade, target_band, field_training_done
csc4103/agent.py        the classification intent for a bare CGPA, CASE_RULES/CASE_HEADLINE,
                        HEADLINE (which rule's sentence opens the answer), stated failing grades
                        remove the record's pass, the analysis is wired in, analysis keys on refusals
csc4103/explain.py      the analysis in compose/render, the plan as `next`, citation dedupe
csc4103/phrasing.py     the plan guardrail, the projection allowance in record_conflict, prompt
csc4103/llm.py          the analysis block in the phrasing brief
csc4103/i18n.py         labels for the new values
csc4103/samples.py      five worked analyses + the four what-if samples, two pages
csc4103/cli.py          samples --part
web/server.py           the analysis in the API, two new suggested questions
web/static/greet.js     new: the robot's greeting
web/static/app.css      the greeting's layer, the bubble, reduced motion, the hold flag
web/static/chat.js      the greeting markup, lastAnswerAt, the greet call on the chat view
web/static/index.html   loads greet.js
tests/test_all.py       16 new checks
docs/analysis-samples.md   generated: five worked analyses
docs/what-if-samples.md    regenerated
README.md, RUN.md, MODULE_NOTES.md   the analysis section, the new module note, the counts
```

---

# Previous: the question's own numbers, decided by the same engine

One new capability, plus the checks that keep it honest. The previous change (Gemini writes the
prose, the engine keeps the decision) is below it, unchanged.

## What changed

- **A question can state the student's facts, and they win over the demo record.** "معدلي 3، إيه
  تقديري؟", "my GPA is 3.0, does that qualify", "عدّيت 120 ساعة، ينفع أدخل التدريب الميداني؟",
  "I passed CSB2104 and AIN3102, can I register AIN4102", "I got a C in CSB2104". The new module
  `csc4103/stated.py` reads them out of the question in Arabic and English, and the agent applies
  them to a per-answer copy of the facts, so nothing leaks into the next question.
- **The answer says which numbers it used and where each came from.** A `Values used` block under
  every answer lists the values the rules that answered actually read: `stated in your question`,
  `from the demo record`, or `given with the question`. When a stated value replaced a record value,
  the record's value is printed beside it: `CGPA 3.00: stated in your question (your record says
  2.40)`. The WHY trace carries the same provenance on every premise.
- **New rule R13: the general classification (التقدير العام).** The band table on p.14 - ممتاز
  3.50+, جيد جدا 3.00-<3.50, جيد 2.50-<3.00, مقبول 2.00-<2.50, ضعيف 1.00-<2.00, ضعيف جدا <1.00 -
  read as data from Article 16(3), p.14. The same rule states what that CGPA line does to the
  warning line (Art 16(5), p.14), the load cap (Art 8(1), p.8) and the graduation minimum
  (Art 17(1), p.16), so a classification answer is also an eligibility answer.
- **New rule R14: a stated course grade against the pass line.** The grade-point table on p.13
  (Article 16(1)) turns a letter the student names into points: C = 2.40 and counts as passed,
  F = 0.00 and does not, W and Abs are not passes, I and Con are not final grades. The passes feed
  the prerequisite rule, so "I got a C in CSB2104, can I register AIN3102?" is answered, and
  "I got an F in CSB2104" is blocked on the same article.
- **New rule R15: a level the student states.** It derives the level the project rule reads, and
  when the passed hours give a different level it says so instead of quietly picking one.
- **Values outside the regulation's scale are refused, not computed.** A GPA above 4.00, passed
  hours above 136, a level outside 1-4, attendance over 100 per cent: the answer is `invalid`, it
  names the value, the scale, the range and the article that sets it, and no rule runs. The scale
  table (`rules.SCALE`) is the regulation's own numbers, each with its page.
- **A missing value is asked for, once.** "What is my classification?" with no CGPA anywhere is
  `clarify`: one short question, with the article that needs it. For a registration question with
  no passed list, the prerequisite list and its page are shown first and the one missing value is
  asked for after it. The engine never guesses the value.
- **The what-if semantics are the hypothesis, not the record.** When a question names passed
  courses, only those are checked, and the block says so (`passed 2 courses: stated in your
  question (your record says 3 courses)`). Mixing is allowed and always labelled: sample 1 uses the
  question's CGPA with the record's passed hours, and says which is which.
- **Two new verdicts, `invalid` and `clarify`.** They are rendered by the engine and never sent to
  the model: a rejection and a question are not prose to rephrase. `phrasing.verdict_label` returns
  `NEEDS_REVIEW` for them, and the model path is skipped entirely.
- **The guardrail covers stated numbers too.** The phrasing brief now carries a
  `VALUES THE STUDENT STATED IN THIS QUESTION` block, and the existing checks apply unchanged: a
  reply that swaps the student's 3.00 for the record's 2.40 is thrown away as an invented number,
  and the template answer stands.
- **Two data additions.** `data/regulation_articles.json` gains Article 16(1) (the grade-point
  table, p.13) and Article 16(3) (the classification table, p.14), transcribed from the printed
  page like the other eleven, so both new rules cite an article chunk the source panel can open.
  The corpus is now 177 chunks (13 articles), the engine 15 rules.

## What did not change

- The verdict values `answer` / `blocked` / `unknown` and how the engine reaches them. The two new
  values are additions for input that no rule can run on.
- Every number is still the engine's: the model is only ever asked to reword three prose slots.
- The numbered sources, the source panel, the WHY trace, the rule cards and the WHY page.
- The offline template path, and the guarantee that a failed call falls back to it.
- The HTTP API fields, the CLI flags, the data files, the graph and the ten evaluation scenarios
  (still 100 per cent system, 20 per cent retrieval-only baseline).

## Verified

- `python tests/test_all.py`: 49 checks, offline, no key needed. The 35 that existed still pass
  unchanged; 14 are new and cover the stated-fact parsing in both languages, the band table, the
  override and its provenance, the two rejections, the clarifying question, the grade rule, the
  summer cap from a stated load, and the two guardrail cases (a swapped number, and a rejected
  value never reaching the model).
- `python -m csc4103 samples > docs/what-if-samples.md`: the four worked samples, generated from
  the real pipeline - GPA 3 classification in Arabic, GPA 2.0 in English, the what-if registration
  blocked on AIN3104, and the 4.7 rejection. Each carries its verdict, its citations and its WHY
  trace.
- The web server was started (`python -m web.server`) and the three sample questions asked over
  HTTP: `answer` / `invalid` / `blocked` came back with their `facts_used`, `fact_lines` and
  sources, and the answer card was rendered in Chrome to check the new block visually. Two bugs
  that only the live server showed were fixed: an `invalid` answer crashed `/api/ask` because it
  has no rule outcomes, and the rejection sentence was English inside an Arabic answer.
- **The model path was exercised with a stub, not with a live key.** The workspace had network but
  no `GEMINI_API_KEY`, so no live call was made and every sample above is the template answer.
  With a key, `CSC4103_LLM=1` phrases the same answers; the stub run shows a stated-CGPA answer
  being phrased (`guardrail passed`), a swapped number being rejected (`invented number(s): 2.4`),
  and the `invalid`/`clarify` paths making zero calls.

## How to run it

```
pip install -r requirements.txt
python tests/test_all.py                      # 49 checks, offline
python -m csc4103 samples > /tmp/samples.md   # the four worked samples
python -m csc4103 ask "معدلي 3.0، إيه تقديري؟" --lang ar
python main.py                                # http://127.0.0.1:8000
```

## Files touched

```
csc4103/stated.py       new: the facts a question states, in Arabic and English, validated
csc4103/rules.py        SCALE, GRADE_POINTS, CLASSIFICATION, RULE_FIELDS; new rules R13, R14, R15;
                        provenance on every premise; R6 reads stated grades; level in Facts
csc4103/agent.py        applies the stated facts, the invalid and clarify paths, the facts block,
                        the classification intent, the target-course fix
csc4103/explain.py      the values-used block, cite_source, fact formatting, the new verdicts
csc4103/arabic.py       Arabic for R13/R14/R15, the band wording, provenance sources
csc4103/i18n.py         the new frame strings, fact labels, scale_sentence, the two badges
csc4103/llm.py          the stated-values block in the brief
csc4103/phrasing.py     the new verdicts are never phrased
csc4103/samples.py      new: the four worked samples as markdown
csc4103/cli.py          the `samples` command
data/regulation_articles.json   + Article 16(1) p.13 and Article 16(3) p.14
web/server.py           provenance on the record facts, facts_used/fact_lines in the API, a
                        suggested what-if question, and the no-outcomes fix for invalid/clarify
web/static/core.js      the two verdict badges and the classification intent
web/static/chat.js      the values-used strip in the answer card
web/static/views.js     the values-used section on the WHY page
web/static/app.css      the strip's style
app/streamlit_app.py    the two badges and the values-used block
tests/test_all.py       14 new checks
docs/what-if-samples.md generated: the four samples with verdicts, citations and WHY traces
README.md, RUN.md, MODULE_NOTES.md   the new rule table rows, the what-if section, the module note
```

---

# Previous: Gemini writes the answer, the engine keeps the decision

One change of behaviour, plus the checks that make it safe to show in a defence.

## What changed

- **The model's prose now reaches the screen.** Before this version the model wrote an explanation,
  but it only went into the rendered text: the web API, the Streamlit app and the WHY page all read
  `sections["answer"]`, which stayed the template. The badge said "written by the model" over
  template words. `LLMComposer.render` now writes the phrased slots back into the answer sections, so
  every interface shows the same words.
- **New module `csc4103/phrasing.py`.** It holds the whole model path: the grounded brief, the JSON
  contract, the four checks, and the cache. `explain.LLMComposer` is the only caller, so `explain.py`
  keeps its job (compose and render) and the new file keeps one job (phrase).
- **The model answers in JSON.** It is asked for three slots - `answer`, `meaning`, `next` - and for
  the verdict label it was given: `{"verdict": "BLOCKED", "answer": "...", ...}`. Both providers are
  asked for JSON mode (`responseMimeType` on Gemini, `response_format` on the OpenAI shape).
- **Four checks before a word is shown.** The echoed label must equal the engine's label; every
  number, course code, page and article must already be in the brief; the prose must not contradict
  the verdict ("you can register" while the engine blocked); and a student number must stay the
  student's own number (the first live run wrote "your attendance is 75%" when the record says 92%
  and 75% is the requirement). Any failure means the template answers, and the badge says why.
- **A refusal is never sent to the model.** When the engine's verdict is `unknown` its own sentence
  is the answer. The model also cannot overrule a verdict the other way: a reply of "not in the
  regulation" about a question the engine already matched no longer replaces the engine's answer.
- **The verdict label is computed from the rule outcomes**, in `phrasing.verdict_label()`, as
  `BLOCKED` / `ALLOWED` / `NEEDS_REVIEW`. It is used for the prompt and the check; the verdict the
  student sees is still `sections["verdict"]`, unchanged.
- **Phrasings are cached**, so a repeated question makes no API call. The cache key includes a prompt
  version, so changing the prompt invalidates old entries instead of serving them.
- **The system prompt is passed per call** instead of being swapped in a module global. The web
  server answers several questions at once, and the global could leak one request's prompt into
  another's call.
- **Course codes and pages are compared properly.** `AIN 3104` and `وAIN3104` are the same code as
  `AIN3104`, and `ص.8` is the same page as `p.8`; before the fix a real code read as an invented
  number and honest prose was thrown away.

## What did not change

- The verdict values (`blocked` / `answer` / `unknown`) and how the engine reaches them.
- The numbered sources, the source panel and the page numbers.
- The WHY trace, the rule cards and the WHY page.
- The offline template path: with no key, no network or a failed call, the templates answer exactly
  as before, and the badge says so.
- The cache file and its format (`.cache/llm_answers.json`), and `CSC4103_LLM_CACHE=0`.
- The HTTP API fields, the UI, the CLI flags, the data and the rule table.

## How to run it

```
pip install -r requirements.txt
python tests/test_all.py          # 35 checks, offline, no key needed
python main.py                    # http://127.0.0.1:8000
```

`.env` is not in this zip, on purpose: it holds your Gemini key, and a zip gets shared. Copy
`.env.example` to `.env` and paste the key there (or keep the `.env` you already have in your working
folder). With `CSC4103_LLM=1` the answers are phrased by Gemini; with `CSC4103_LLM=0`, or with no
key, they come from the templates.

## Verified live

17 December 2026, `gemini-3.5-flash-lite`, six questions, five phrased with `guardrail passed` and
one refused by the engine and therefore never sent. In all five the verdict, the numbered sources and
the WHY trace were identical to the offline run. The transcript is in
`docs/samples-before-after.md`. During the same session a 503 from the provider was retried and
answered on the next attempt, and two model replies were rejected by the checks (a swapped
attendance number, and a "yes" while the engine blocked); both fell back to the templates.

## Files touched

```
csc4103/phrasing.py     new: the brief, the JSON contract, the four checks, the cache
csc4103/explain.py      LLMComposer renders through the phraser and writes the slots back
csc4103/llm.py          per-call system prompt and JSON mode, record facts in the brief,
                        spaced/Arabic-glued codes and "ص." pages in the grounding check, cache helpers
csc4103/agent.py        a refusal is never sent; the model cannot overwrite the engine's verdict
tests/test_all.py       the stub speaks the JSON contract; 10 new checks on the guardrails
README.md               the phrasing section rewritten; layout and limits updated
RUN.md                  what the model does, when it falls back, and a troubleshooting table
MODULE_NOTES.md         the explanation-layer note rewritten for the new module
docs/samples-before-after.md   the same six questions with the model off and on
.env.example            the two lines to copy into .env
```
