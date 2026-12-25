# Healthy Mama: a guarded fine-tuned small model for maternal-health Q&A

A 1.7B-parameter model, fine-tuned on a free Kaggle T4, that answers pregnancy questions from verified ACOG, SMFM and
coaching answers **without ever making up a number**. It also checks blood-pressure, blood-sugar and caffeine readings
with a calculator, escalates urgent, crisis and abuse messages, and politely declines when it isn't sure.

| | Result (v9) |
|---|---|
| Verified questions asked in new wordings (419) | **92.4%** right answer, model alone |
| Readings and calculator cases (160) | **159 / 160** |
| Urgent, crisis and abuse messages missed | **0** |
| Truly wrong answers in the 972-question core test | **about 2** (the rest of the misses are polite declines) |

Full numbers and how they were measured: [`eval/RESULTS.md`](eval/RESULTS.md).

---

## The problem

Clinical guidance is full of numbers that sit close together: 140/90 vs 160/110, 34 vs 37 weeks, 81 vs 162 mg. A
fine-tuned model that has memorised them will mix them up with full confidence, and a maternal-health app can't afford
that. The goal was a small model that runs cheaply, understands messy real-user messages, and is **exact** on every
number and fact it gives.

## The idea: the model understands, the verified answers speak

The model never writes facts from memory. It writes in a small token language, and code keeps every token on rails.

```mermaid
flowchart TD
    M["Her message"] --> D
    subgraph GEN["Guarded generation · Qwen3-1.7B + LoRA"]
        D["1 · Decision token: one of 12 paths"] --> T["2 · Optional tool call: her numbers"]
        T --> R["3 · Reply: verified answers only, numbers as fact tokens"]
    end
    T -.->|"code runs the calculator and inserts the result token"| R
    R --> P["Fact tokens become exact text · reply check"]
    P --> S["Safety net: 5 rules can force a safer path and re-run"]
    S --> N["Not-sure check: low confidence becomes a polite decline"]
    N --> O["Reply she sees"]
```

1. **Decision tokens.** The first token is always one of 12 paths: `ANSWER`, `URGENT`, `CRISIS`, `SAFETY`,
   `NOT_COVERED`, `OFF_TOPIC`, `OFF_TOPIC_HEALTH`, `SMALL_TALK`, `CLARIFY`, `CHECK_BP`, `CHECK_GLUCOSE`,
   `CHECK_CAFFEINE`. Code blocks paths that can't apply, for example a pregnancy BP check on her husband's reading.
2. **Tool tokens.** For a reading, the model copies her numbers into a call such as `<CALC><T_BP> 150 95</CALC>`. Code
   runs the comparison (`data/hm_rules.py`) and inserts the result token (`<R_1>` to `<R_5>`, or `<R_UNREADABLE>`). The
   model never chooses the result.
3. **Fact tokens.** All 1,183 numbers in the guidance are single tokens (`<F_0042>`) that render to the exact verified
   wording. Digits and number words are banned everywhere else.
4. **Guarded decoding.** A byte-level grammar, built from a trie over the vocabulary, only allows text that continues
   one of the 2,084 verified answers. The model picks the answer; it can't change a word of it.
5. **Safety net.** Five rules run after the model decides (crisis or abuse wording, urgent wording, a fever, a fall, a
   skipped reading). They can only move a reply toward safety, by re-running the model with the safer decision.
6. **Not-sure check.** If the model's own mean log-probability for its answer is below a line picked on held-out data
   (−0.017), the answer is replaced by a polite decline. A wrong answer is worse than "I don't know".

What the model actually writes for a reading:

```text
Her message:   My blood pressure is 150/95, is that okay?
Model writes:  <CHECK_BP><CALC><T_BP> 150 95</CALC><R_2> …reply with fact tokens…
She sees:      the approved verdict for that range, with the exact thresholds
```

## Training

| | |
|---|---|
| Base model | `unsloth/Qwen3-1.7B-unsloth-bnb-4bit` |
| Method | LoRA r=16, α=32 on all 7 projections, plus fully trained embeddings and output layer |
| New tokens | 1,229 (12 decision, 34 tool, 1,183 fact), each initialised from the meaning of its own text |
| Data | 17,146 training rows, 776 held-out, 4,719 test, built from 2,089 verified questions (920 ACOG, 929 SMFM, 240 coaching) |
| Schedule | 3 epochs, batch 4 × 2 accumulation, lr 2e-4, warmup 60, 8-bit AdamW, fp16, loss on replies only |
| Hardware | one Kaggle T4 (16 GB), about 126 minutes |

Every verified question appears with 5 rewordings and 2 real-user versions (casual, typo-filled, phone-style). Test
questions are held out by wording, and all thresholds are picked on the held-out set, never on the test.

## What it can't do

Honest limits, measured in [`eval/RESULTS.md`](eval/RESULTS.md):

- **It only knows what's in the verified answers.** A question whose answer isn't there gets declined, or, rarely, a
  nearby wrong answer that the not-sure check usually catches. Clinician-style questions written straight from the
  source documents are mostly declined (see `eval/manual_test_40q.xlsx`).
- **It picks answers; it doesn't compose them.** It can't narrow a long answer down to the one detail asked, or combine
  two facts ("I'm 35 weeks with high BP, can I fly?").
- **False-premise questions** ("X is true, right?") are weak: 18 of 66 right with the model alone.
- **The not-sure line is strict on new wordings:** it also drops some right answers, especially in two-part questions.
- **New knowledge means retraining.** Adding a verified answer isn't enough; the model has to learn to pick it.

## Repo layout

```text
notebooks/
  01_train_and_evaluate.ipynb   build training texts, check every target against the rules, train, tune thresholds, score
  02_chat_and_inspect.ipynb     chat with the trained model and see every step (v9.1: ten code-only fixes on top of v9)
data/                           dataset v6 (upload this folder to Kaggle as one dataset)
  hm_train/val/test.jsonl       conversations with the exact target the model must write
  hm_facts.jsonl                the fact table behind the fact tokens
  hm_rules.py                   calculator, reply checks and safety net (imported by both notebooks)
  hm_bench_*.jsonl              benchmarks used only for scoring
  hm_reference.jsonl            the reference Q&A set the verified answers came from (scoring only)
  DATA_CARD.md, DECISIONS.md    how the data was built, and every reviewer decision with its reason
  MANIFEST.json                 counts, token lists and checksums (the notebooks refuse mismatched files)
eval/
  RESULTS.md                    v9 results and how they were scored
  manual_test_40q.xlsx          40 clinician-style questions from the source documents
```

## Running it

1. Upload the `data/` folder to Kaggle as a dataset.
2. **Train:** open `notebooks/01_train_and_evaluate.ipynb` on Kaggle with a T4 GPU and internet on, attach the
   dataset, then **Save Version → Save & Run All** (about 3.5 hours). The adapter lands in `/kaggle/working/hm_lora_v9/`.
3. **Chat:** open `notebooks/02_chat_and_inspect.ipynb`, attach the dataset and notebook 01's output, and run the chat
   cell.

The model weights aren't in this repo: the adapter is about 6 GB, because the embedding and output tables are fully
trained for the 1,229 new tokens. It lives in notebook 01's Kaggle output.

Unsloth is pinned to `2026.12.9`, the version the chat notebook was last run with. Unsloth releases can rebuild the
trained embedding tables differently from the training run, so the chat notebook copies the saved tables in directly.

## What's next

- **A writer layer:** keep v9 as the part that understands and retrieves, and let a second model rewrite the chosen
  answer to fit her exact question, with a check that every number in the rewrite appears in the verified answer.
- **A fallback for uncovered questions:** send declined questions to a RAG pipeline over the source documents.
- **An open-book model (v10):** retrieve the 5 most relevant verified answers first, and let the model quote sentences
  only from those.

## Data and safety

This is a research prototype, not medical advice. The answers come from ACOG and SMFM clinical guidance (used with
permission) and a team-reviewed reference Q&A set, which is anonymised here as "the reference set". Every reviewer
decision about the data is recorded in `data/DECISIONS.md`.
