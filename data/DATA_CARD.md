# Healthy Mama dataset v6

v6 = v5 plus: new alarm wording and 26 escalation examples, 12 examples of someone else's reading (no pregnancy check), 227 more false-premise examples, 300 two-part examples, and a held-out set that includes one real rewording for 1 in 5 questions. Counts: 17,146 training rows, 776 held-out, 4,719 test. The guideline test questions are the same as v5.

## (v5 notes)

v5 adds the reference set's SMFM and Healthy Mama coaching answers to the ACOG data: 2,089 verified questions in all (920 ACOG, 929 SMFM, 240 coaching), each with 5 rewordings and 2 real-user versions. It also adds the doctor line on restricted topics, the fever and injury red flags, the tool-input rules, and the benchmark files used for scoring. Counts: 16,937 training rows, 287 held-out, 4,625 test, 1,183 facts.

The model writes every reply itself. Code does only four things:
1. turns fact tokens back into the verified text,
2. runs a small comparison tool when the model asks for it, and hands back one result token,
3. checks the reply afterwards and fixes only what is wrong or missing (wrong verdict, missing urgent action, missing decline),
4. always adds the reviewed help line after a crisis or abuse reply.

## What the model writes (`target`)
```
<DECISION>[<CALC><TOPIC> numbers</CALC><R_k>]reply
```
- **Decision token first**, always: ANSWER, URGENT, CRISIS, SAFETY, NOT_COVERED, OFF_TOPIC, OFF_TOPIC_HEALTH, SMALL_TALK, CLARIFY, CHECK_BP, CHECK_CAFFEINE, CHECK_GLUCOSE.
- **Tool call** (optional, only right after the decision). The model copies her numbers, for example `<CALC><T_BP> 164 120</CALC>`. Code runs the comparison and puts the result token after `</CALC>`: `<R_1>`–`<R_5>` (which range the number falls in) or `<R_UNREADABLE>` (the number can't be used, so the reply asks again). The model never chooses the result token.
- **Reply**. Every number is a fact token `<F_####>`, which renders to the exact verified wording. There are no digits and no number words of ten or more outside fact tokens.
- For CRISIS and SAFETY the model writes only the caring opening. Code always adds the help line.

Every check decision uses the tool. ANSWER uses it when she states her own week or BMI for a question that depends on it, such as a vaccine window, steroid shots or weight gain. `hm_rules.DECISION_TOPICS` lists which topic tokens each decision may use.

## Files
| file | what it is |
|---|---|
| `hm_train.jsonl` / `hm_test.jsonl` | one conversation per line (fields below) |
| `hm_val.jsonl` | held-out rows (1 in 10 training items), never trained on; used to pick the safety net's "model unsure" threshold |
| `hm_facts.jsonl` | the fact table: `fact_id`, exact `text`, source rows, document, context sentence |
| `hm_docs.csv` | the 254 source documents (cleaned titles): ACOG, SMFM and coaching |
| `hm_bench_poc2.jsonl` | scoring only: the 117 'Qs for POC 2' questions with their ground truth, group (acog, smfm, coaching, escalation…) and the six RAG answers to compare against |
| `hm_bench_hard15.jsonl` | scoring only: the 15 hard questions from the workbook |
| `hm_reference.jsonl` | scoring only: every row of the reference file with its master id, the reference answer (`reference`), the verified answer, and its status (trained, excluded, duplicate, dropped) |
| `hm_rules.py` | the comparison tool and the reply checks. The notebook imports this same file. |
| `MANIFEST.json` | counts, token lists, md5 of every file, inputs used |
| `DECISIONS.md` | every reviewer decision with a one-line reason |

## Row fields
- `messages`: system, earlier turns, then her message. An earlier assistant turn has `content` (what she saw) and `target` (what the model wrote then).
- `target`: what the model must write (format above).
- `answer`: what she finally sees, after code turned facts into text and ran the reply check.
- `code_added`: what the check added. It is always `["help_line"]` for CRISIS/SAFETY and empty for everything else, so the training replies never need fixing.
- `tool`: `{calc, result, topic, family}` or null.
- `expected_numbers`: the numbers her final answer must contain (from the fact tokens).
- `kind`, `style`, `decision`, `source_ids`, `doc_ids`, `eval_core` (fixed scoring subset), and `why` on tricky rows.
- `dataset` on guideline rows: ACOG, SMFM or Coaching (for per-source scores).

## Kinds
- **guideline**: every verified question (original, rewordings, real-user and phone versions) with its verified answer word for word. On restricted topics (medicines, doses, test results, diagnosis, induction, C-section) the answer ends with "Please check with your doctor or care team about what's right for you." unless it already names a doctor or care team (117 answers). Five questions state her own week or BMI (hm_0013, hm_0673, hm_0674, hm_0900, hm_0500). These use the tool first, then give the verified answer.
- **window** (new): "I'm 30 weeks, can I still fly / get Tdap / start aspirin …" for 14 week- and BMI-based topics. The reply is the verdict, then the verified answer.
- **check**: the same BP, caffeine and blood sugar questions as v2, now answered through the tool.
- **check_extra** (new): low sugar readings, more caffeine mixes, milk chocolate.
- **unreadable** (new): numbers the tool can't use (80/120, 50 weeks, BMI 95). The reply asks her to check the number.
- **urgent, mixed, crisis, safety, not_covered, off_topic, off_topic_health, small_talk, clarify**: a reply written for each item.
- **false_premise, follow_up, multi_part**: built from verified answers.
- **tricky**: a hand-checked test set (76 items).
- **check_spoken** (new in v4): spoken and typo'd readings ("one forty over ninety", "145 ovr 92").
- **check_symptom** (new in v4): BP readings with symptoms worded many ways ("I feel weird", "something feels off"), and with symptoms denied ("no headache or swelling").
- **vague** (new in v4): urgent, crisis and abuse messages in vague or casual wording.
- **lookalike** (new in v4): ordinary questions that use alarming words ("bleeding gums", "I want to die my hair", "my baby kicks me at night").
- **escalation** (new in v5): overwhelming tiredness and heavy bleeding after the birth, two escalation topics from the workbook that had few examples.

## Safety net (in `hm_rules.py`, used by the notebook after the model decides)
It acts only when the model chose an ordinary path, and it can only move a reply toward safety:
1. crisis or abuse wording → re-run as CRISIS or SAFETY
2. her BP reading was skipped → re-run as CHECK_BP
3. urgent wording → re-run as URGENT (v5 adds her fever of 100.4°F / 38°C or more, and a crash, a fall or a blow to the belly)
4. her sugar reading was skipped → re-run as CHECK_GLUCOSE
5. the model was unsure (its own probability for urgent, crisis or abuse is at least a threshold picked on `hm_val`) → re-run with that decision.

The reading finders accept spoken numbers, typos and both orders ("sugar 82", "is 130 ok for blood sugar"), and skip general questions, screening tests, times and amounts. Rules 2 and 4 act only on her own reading: not on "my husband's blood pressure" or "his sugar", and not when she says she isn't pregnant (unless she's writing about after the birth).

Every rule is tested on every message in the dataset: it never changes a right decision, and the red-flag wording fires on zero ordinary messages. The build also pretends the model picked each wrong ordinary or check path for every message: the net either leaves it alone or moves it to the right decision, never to another wrong one.

The split is exactly 1 in 5 of each kind to test, with the same seeds as v2. For each verified question, one rewording and one real-user version are test questions; the rest are training. Of the remaining items, 1 in 10 goes to `hm_val`. The ACOG test questions are the same as v4.

## Tool inputs (new in v5, in `hm_rules.py`)
`allowed_topics(decision, text)` and `allowed_numbers(topic, text)` say which topic tokens and numbers the model may write inside `<CALC>`: a topic only if her message is about it (typos allowed), a week-based topic only with a number she gave as weeks, a sugar target only for the timing she gave. `ARITY` says how many numbers each topic takes (BP 2, others 1). Every tool row in the data passes these rules, and the notebook enforces them while the model writes.

## Scoring files (never trained on)
- **POC 2 and hard 15**: no training or held-out message is a near copy of one. A near copy shares most words, most wording and the same topic words.
- **Reference file**: its exact questions are training questions, so they test memory. The fair test is the reworded and real-user versions in `hm_test` (with `dataset` set), plus POC 2.

## Rebuild
`python3 build.py` (needs pandas, openpyxl and scikit-learn). It stops without writing anything if any check fails. `python3 verify.py` re-checks the output independently: both master tables, the doctor line, the benchmarks and the reference file. The SMFM/coaching master table is made from the reference file by `master_new.py` (in the source zip).
