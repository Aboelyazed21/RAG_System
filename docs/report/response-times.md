# Response time, measured

The brief asks for efficiency and the project had never measured it. This is the measurement behind
section 4.4 of the report. The numbers below are the ones quoted there, from the run of
19 December 2026 on the build that ships with this file, and the raw rows are in
`eval/results/response_times.csv`.

## How it was measured

- The web server was started with `python -m web.server` and the questions went through
  `POST /api/ask`, the same endpoint the interface uses.
- Eighteen questions: the ten evaluation scenarios with the record values each one needs, plus eight
  extra questions covering the refusal paths (an impossible CGPA, a missing value) and the Arabic
  path.
- Three runs per question, 54 requests in total. The wall-clock round trip was measured at the client;
  the engine's own timing, which the API returns in `ms`, is recorded beside it.
- The language model was off (`CSC4103_LLM` unset), which is the default and the demo configuration.
  The offline path is what these numbers describe.
- The server was warm for every request except the first one, which is reported separately.

Reproduce it with:

```
python -m web.server &
python eval/measure_latency.py          # --runs 5 for more samples, --url for another port
```

## Summary

| Measure | Value |
|---|---|
| Requests | 54 |
| Median | 2.7 ms |
| Mean | 2.7 ms |
| 95th percentile | 3.3 ms |
| Worst | 5.5 ms |
| Fastest | 1.3 ms |
| Standard deviation | 0.6 ms |
| Cold first request | 17.7 ms |
| Engine-only median (server-side `ms`) | 0.9 ms |

## Per question

| Id | Kind | Question | Median (ms) | Worst (ms) |
|---|---|---|---|---|
| S1 | normal | What are the prerequisites of AIN4102? | 2.9 | 3.1 |
| S2 | normal | What does CSB1101 unlock? | 2.6 | 3.1 |
| S3 | normal | How many hours can I register with a CGPA of 2.40? | 2.7 | 2.8 |
| S4 | normal | What do I need to graduate? | 3.0 | 5.5 |
| S5 | edge | How many hours can I register with a CGPA of 3.00? | 2.5 | 2.6 |
| S6 | edge | Am I eligible for the graduation project with 96 passed hours? | 2.3 | 2.4 |
| S7 | edge | Can I register 15 hours with a CGPA of 1.99? | 2.8 | 3.3 |
| S8 | failure | Can I register for AIN4102 if I passed CSB1101? | 2.3 | 2.3 |
| S9 | failure | Can I sit the final exam with 60% attendance? | 2.0 | 2.1 |
| S10 | failure | What is the tuition fee for the faculty? | 2.4 | 2.9 |
| X1 | extra | What is the attendance requirement? | 2.7 | 2.7 |
| X2 | extra | How many hours is field training and when does it open? | 2.9 | 2.9 |
| X3 | extra | My GPA is 4.7, what is my classification? (invalid) | 1.4 | 1.4 |
| X4 | extra | What is my classification? | 2.9 | 3.1 |
| X5 | extra | ينفع أسجل AIN4102؟ | 3.3 | 3.3 |
| X6 | extra | إيه شروط التخرج؟ | 2.9 | 2.9 |
| X7 | extra | Can I register for AIN4102 if I passed CSB1101 and AIN3102? | 2.3 | 2.3 |
| X8 | extra | What is the maximum load in the summer semester? | 2.9 | 2.9 |

## Two things this file also shows

**The cold start is 17.7 ms.** That is the one-time cost of building the BM25 index (177 chunks) and
the rule engine at startup. The server pays it once at boot, not per question.

**The verdict follows the question, and one row still shows a record-driven verdict.** S1, the
prerequisite list, comes back `answer` here, which is the fixed behaviour: a question about a course's
own structure is answered from the graph, and the student's record does not turn it into a refusal.
S4, "what do I need to graduate?", comes back `blocked` with the demo record, and that is the engine's
reading of a graduation question: the record's student has not met the 136 hours, the CGPA line or the
field training, so the answer lists every condition that is still open. The evaluation harness scores
the same question `answer` because it passes only the facts the scenario names. Both behaviours are
the rule table working as designed; the verdict is a statement about the student, not about whether the
question was understood.

**What is not measured.** The optional language model path. With a key configured each answer makes
one network call, and the response time then belongs to the provider. The demo runs offline, so the
number we report is the offline number.
