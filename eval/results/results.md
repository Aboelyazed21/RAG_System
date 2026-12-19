# Evaluation: ten scenarios against a retrieval-only baseline

| id | kind | question | expected | system | baseline |
| --- | --- | --- | --- | --- | --- |
| S1 | normal | What are the prerequisites of AIN4102? | answer | pass (answer) | pass (answer) |
| S2 | normal | What does CSB1101 unlock? | answer | pass (answer) | pass (answer) |
| S3 | normal | How many hours can I register with a CGPA of 2.40? | answer | pass (answer) | fail (answer) |
| S4 | normal | What do I need to graduate? | answer | pass (answer) | fail (answer) |
| S5 | edge | How many hours can I register with a CGPA of 3.00? | answer | pass (answer) | fail (answer) |
| S6 | edge | Am I eligible for the graduation project with 96 passed hours? | answer | pass (answer) | fail (answer) |
| S7 | edge | Can I register 15 hours with a CGPA of 1.99? | blocked | pass (blocked) | fail (answer) |
| S8 | failure | Can I register for AIN4102 if I passed CSB1101? | blocked | pass (blocked) | fail (answer) |
| S9 | failure | Can I sit the final exam with 60% attendance? | blocked | pass (blocked) | fail (answer) |
| S10 | failure | What is the tuition fee for the faculty? | unknown | pass (unknown) | fail (answer) |

| slice | system | baseline |
| --- | --- | --- |
| normal (4) | 100% | 50% |
| edge (3) | 100% | 0% |
| failure (3) | 100% | 0% |
| all (10) | 100% | 20% |

The baseline is retrieval only: it pastes the top two chunks and never refuses, so it cannot pass a scenario that needs a rule verdict or a refusal.

Answers carrying a citation: system 90%, baseline 100%. The system is below 100% because the unknown case (S10) cites nothing on purpose: it refuses rather than quoting a passage it does not have.
