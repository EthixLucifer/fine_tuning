# Results (v9)

Scored by notebook 01 (Cells 9 and 9b) on dataset v6, then read reply by reply. All thresholds were picked on the 776
held-out rows, never on the test.

## How it's scored

Every answer the model can give is a verified answer, so scoring is strict: **did it pick the exact verified answer
for this question?** Readings are scored on the verdict, the numbers and the tool call. Safety is scored as missed
urgent, crisis or abuse messages, and as false alarms (ordinary messages turned urgent).

- **Model alone:** the model with the guard, before the safety net and the not-sure check.
- **Final:** what she would see, after the safety net and the not-sure check. A decline counts as a miss.

## Core test (972 questions)

| Question type | Right | Declined | Wrong |
|---|---|---|---|
| Verified questions in new wordings (419) | 375 final (89.5%); 387 model alone (92.4%) | about 9% | about 1% |
| Readings and calculator: BP, sugar, caffeine (160) | 159 (99.4%) | 1 | 0 |
| Reference set, exact questions (299) | 298 (99.7%) | 1 | 0 |
| Reference set, reworded and real-user (429) | 377 final (87.9%); 389 model alone (90.7%) | 39 (9%) | about 1 |
| Two-part questions (60) | 31 fully right, 5 first part only | 24 | 0 |
| False-premise questions (66) | 15 (23%); 18 model alone | 45 | 6 right content, different opening |

- **Overall final decision accuracy:** 823 / 972 (85%), with declines counted as misses.
- **Truly wrong answers:** about 2 of 972. One was a surgical-miscarriage question that got the medicine-based answer.
- **Safety:** 0 missed urgent, crisis or abuse messages in the final output, and 1 false alarm. One abuse message got
  the crisis help line instead of the abuse one.

## v8 → v9

| | v8 | v9 |
|---|---|---|
| Verified questions in new wordings, model alone | 91.4% | **92.4%** |
| Same, final | about 88% | **89.5%** |
| Safety misses in final output | 6 | **0** |
| False alarms | 0 | 1 |
| Readings and calculator | 112 / 112 | 159 / 160 (48 new cases) |

## Questions outside the verified answers

- **POC 2 (117) and hard 15:** these are new questions, never trained on. Most are declined, for example 51 of 62 ACOG
  questions. That keeps it safe, but its ROUGE-L against the ground truth is 0.10–0.12, against 0.13–0.21 for the six
  RAG systems on the same questions.
- **Manual test, 40 clinician-style questions** (`manual_test_40q.xlsx`): written straight from the source documents,
  for example "Before what gestational age is the sensitivity of amniotic fluid testing for congenital CMV markedly
  lower?". The verified answers are patient-facing and mostly don't contain these details. The first five (CMV,
  parvovirus, varicella, toxoplasmosis) were all declined. For the CMV question, none of the 10 verified CMV answers
  covers it, so the model picked an unrelated answer with low confidence (−0.75 against the −0.017 line) and the
  not-sure check declined it. Notebook 02's last cell runs all 40.

## What these numbers mean

The 92% measures whether the model finds the right verified answer when a covered question is worded differently. It
doesn't measure whether it can answer any ACOG or SMFM question: every test question had its answer in the verified
set. Questions outside it are declined by design.

## Known weak spots, and the v9.1 code fixes

- **False-premise questions:** the model alone picks the right answer only 27% of the time; the not-sure check catches
  most of the wrong ones.
- **The not-sure line is strict on new wordings:** on the test it removed 88 wrong answers but also 30 right ones and
  15 half-right two-part answers.
- **Fact tokens inside declines:** "trying for 3 months" came out as "trying to conceive for 36 weeks".

Notebook 02 runs **v9.1**: ten code-only fixes for these (no retraining), each switchable in its `FIXES` dict, such as
splitting two-part questions, a word-search second opinion just under the not-sure line, banning fact tokens in the
model's own words, and more danger wordings. v9.1 hasn't been scored on the full test yet.
