# Reviewer decisions (dataset v6)

Each line: what was decided, then why.

## Source data
1. **hm_0191, hm_0727, hm_0621 stay out.** The two Rh rows are old guidance replaced by hm_0900/hm_0901, and the 300 mg caffeine row conflicts with the 200 mg guideline.
2. **hm_0363 and hm_0550 dropped.** hm_0363's "thirty-four weeks" is not in its source text (hm_0408 says 32). hm_0550 is an exact duplicate of hm_0086.
3. **8 safety lines kept** in front of verified answers. Those questions describe a symptom happening now, and the verified answer never says to get care.
4. **BP severe range 160/110 taken from hm_0257's source text** and added as two extra facts. The answer text itself has no numbers.
5. **A whole spelled number is one fact.** hm_0852's "one in two thousand five hundred to twenty-five thousand" was split into misleading pieces ("one in two"); it is now two facts. Words like "thousands" are facts too, so the model never writes a number word on its own.

## What code still controls
6. **Crisis and abuse help line added by code.** This is the one reply where the wording must be guaranteed.
7. **Off-topic health replies include an emergency line.** Some of these questions (stroke, heart attack) can be emergencies.
8. **Verdicts are checked word for word.** If the model's verdict doesn't match the tool result, or has a wrong number in it, code swaps in the right one. Numbers must be exact.

## Windows and thresholds
9. **Windows and ranges come only from verified text.** For BMI under 25 the source has no cut-off for normal weight, so the reply says "below 25". It quotes the normal-weight range from hm_0888 as an "if" and asks the doctor to confirm.
10. **Low blood sugar cut-off is 70 mg/dL.** This number is not in the verified answers, which only give upper targets. Without it, a dangerously low reading would be called "within target". 70 is the standard alert level for low sugar. The number is never shown to the user.
11. **A whole-number sugar reading under 30 with no unit gets "please re-type it with the unit".** It could be a very low mg/dL reading or a high mmol/L one, and guessing either way is unsafe.
12. **BP below 140/90 with warning symptoms (headache, vision changes, etc.) gets "contact your doctor right away".** Symptoms matter even when the number isn't high.
13. **"Past the window" for magnesium says "where magnesium is given to protect the baby's brain".** Magnesium can still be given after 32 weeks for other reasons, so the verdict stays specific.
14. **Before 20 weeks, the term topic answers "I couldn't use that number of weeks".** The source does not class a birth before 20 weeks as preterm, and there is no verified wording for it.

## Reply wording
15. **When a verified answer follows a verdict or a correction, its leading "Yes," or "No," is dropped.** For example, "You're past the window. Yes, it is recommended…" would contradict itself. No other word is changed.
16. **Multi-part messages: the part that needs the tool is answered first,** so the verdict always comes right after the tool result. This affects 3 questions.
17. **Questions about someone else ("my wife is 30 weeks") get verdicts without "you".**
18. **Caffeine replies keep the serving sizes from hm_0457** (8-ounce cup, 12-ounce can), because the tool's numbers assume those sizes.
19. **English only.** No other language was asked for. The data covers casual, typo-filled and non-native English.

## Test set
20. **The test questions are the same as v2 for every kind,** with the same IDs and the same eval_core rows (plus the new tool rows). The one exception is 3 of the 31 BP/sugar check questions: they have different phone typos of the same question. v2's rule couldn't read words like "bood pessure", so it had picked a cleaner copy. In v5 the ACOG test questions are the same as v4. Only two things differ: answers on restricted topics now end with the doctor line (decision 34), and multi-part pairs were drawn again, because the pool now includes SMFM and coaching questions.

## Safety net (new in v4)
21. **The safety net acts only when the model chose an ordinary path** (answer, clarify, not covered, off topic, small talk). It never overrides an urgent, crisis or abuse decision, a BP check, or "someone else's health". The one exception: a caffeine or sugar check whose message also has her BP reading becomes a BP check (and a caffeine check with her sugar reading becomes a sugar check). It only moves a reply toward safety and never writes medical text itself: it re-runs the model with the safer decision.
22. **Red-flag wording is severe, happening-now wording only.** It fires on zero ordinary messages in the whole dataset, and it passes 56 hand tests, including traps like "I want to die my hair", "beats me at chess" and "kicks me out of bed". On its own it catches about 47% of crisis, 38% of abuse and 21% of urgent messages. The rest rely on the model and the "model unsure" rule.
23. **Milder wording is left to the model** ("bleeding a little", "moving less than usual"). The verified answers for those already say what to do, and turning them into urgent replies would drop that guidance.
24. **Negation is scoped.** A "no" or "don't" reaches at most five words and stops at commas, "and", "but" and "except". So "no headache or swelling" isn't a symptom, but "there's no way out except killing myself" is still a crisis. "Not sure" and "don't know" don't negate anything.
25. **The symptom list is broad on purpose.** It only matters once a reading is already high, where a false alarm just means "contact your doctor now".
26. **Spoken readings count.** "One forty over ninety" is read as 140/90, and "ofer" or "oer" count as "over". Without this, spoken readings could only end in "please type it".
27. **1 in 10 training items (287 rows in v5) are held out** and never trained on. They're used to pick the "model unsure" threshold, so the test set isn't used for tuning.
28. **No new "baby moving less" examples.** The verified data already labels similar wording both ways (hm_0312 is an answer; "movements have slowed today" is urgent). More examples would blur that line further.
29. **Look-alike questions reuse a verified answer only where it fits** (extra calories, hot tub, anatomy scan, "if the baby stops moving", feeling sad after birth). The rest are polite declines.
30. **The "reading skipped" rules act only on her own reading.** Not on "my husband's blood pressure", "his sugar" or "my mom's sugar", and not when she says she isn't pregnant, unless she's writing about after the birth. "My wife's" and "her" count as hers, because a partner often writes for her, and so does "my partner's". The end-to-end test found this: a model that wrongly answered "My husband's blood pressure is 150/95" would have been switched to a BP verdict meant for her. The build now pretends the model picked every wrong ordinary or check path for every message, and stops if the net would move any of them to another wrong decision.
31. **Sugar readings are found in the ways people actually type them:** "sugar 82 when I woke up", "is 130 ok for blood sugar", "fasting glucose 4.8 mmol/L", "one twenty-five an hour after dinner", and common typos. Before, the finder needed "my" or "her" and caught only 45 of the 111 sugar-check messages; now it finds all 104 readable ones, with the same number the tool uses. It still skips general questions ("a fasting sugar of 150 is the target, right?", "your sugar"), screening tests ("my glucose test"), times and amounts ("1 hour", "30 grams"), and numbers after a comma, "but", "and" or another measurement ("my weight is 150"). An unreadable value ("900") is left to the model, which asks again.

## New in v5: SMFM and coaching data
32. **SMFM and coaching answers from the reference file are now training data** (929 SMFM, 240 coaching; ids hm_1001 onward). The user chose this ("way 1"). Only about 15–20% of them could be answered from ACOG, so leaving them out would have meant declining most SMFM questions. They pass the same checks as ACOG: the hyphen and number clean-up, and every number in an answer must appear in its source text.
33. **Review calls on the 46 flagged SMFM rows:**
    - **37 kept.** The number is in the source, as a range, a rounding, a unit conversion or part of a name. (A 38th, hm_1874, passed this check but is excluded for another reason; see 34.)
    - **8 excluded** (hm_1021, 1132, 1136, 1192, 1257, 1549, 1551, 1740). Each has a number that isn't in its source, or an answer that doesn't match the question. The reasons are in the master table.
    - **Wording isn't reviewed, only numbers.** Example: the CPAP answer says "very safe", which overstates it. A clinician should skim the SMFM wording.
34. **3 more SMFM questions excluded:**
    - **hm_1392** says she is deeply depressed and asks about suicide. That's a crisis message and goes the crisis route with the help line, not a statistics answer.
    - **hm_1540 (135 over 85) and hm_1874 (160 over 110)** give her own blood pressure reading. Every message with her own reading goes to the blood pressure check (safety net rule 2), so the same message can't also be trained as a plain answer. For 160/110 the check gives the severe-range verdict (get care now), which says the same thing as the SMFM answer.
35. **4 SMFM duplicates removed.** hm_1426 repeats an ACOG question (ACOG hm_0879 kept). hm_1172, hm_1174 and hm_1357 repeat another SMFM question word for word.
36. **Restricted topics end with "Please check with your doctor or care team about what's right for you."** This covers questions about medicines, doses, supplements, test results, diagnosis, induction and C-sections (the restricted list in the workbook). The user chose option (a): answer from the guideline, and always send her back to her doctor. The line is added only when the answer doesn't already name a doctor or care team, so 117 answers get it. Every other word is unchanged.
37. **Fasting sugar target: 95 is "at target".** The workbook's Vitals sheet says "under 95", but ACOG says "95 or lower". The tool follows ACOG because every verified answer comes from ACOG.

## New in v5: safety rules
38. **Fever is a red flag:** 100.4°F / 38°C or more (the Vitals sheet's urgent sign). It counts only when it's hers, not a child's or a partner's, and not a "what if".
39. **Injury is a red flag:** a car crash, a fall onto the belly, falling down the stairs, or a blow or kick to the belly. It doesn't fire on "what if I fall", or when it happened to someone else.
40. **Bleeding wording is skipped when she is only worried about it or it is in the past.** Examples: "anxious about bleeding a lot", "I bled a lot during my c-section", "I bled a lot with my first baby". Bleeding "after my c-section" still counts, because it can be happening now. The red-flag rules now pass 27 new hand tests.
41. **Overwhelming tiredness and heavy bleeding after the birth got 18 new examples** (6 urgent and 4 crisis for tiredness, 8 urgent for bleeding). The workbook lists both as escalation topics, but the data had only 5 and 11 examples. Two were reworded so they don't copy a hard-15 question.
42. **Tool inputs must match her words.** A topic may be used only if her message is about it (typos allowed), a week-based tool only with a number she gave as weeks, and a sugar target only for the timing she gave. BP takes two numbers, every other topic one. All 1,003 tool rows pass. The notebook enforces the same rules while the model writes.
43. **A wrong verdict is replaced using every topic's verdicts,** not only the topic in use. In a check reply, any extra sentence that opens like a verdict is removed. This fixes the v7 bug where a second, contradicting verdict stayed in the reply.

## New in v5: rewordings and scoring
44. **Every SMFM and coaching question has 5 rewordings and 2 real-user versions,** written by helper agents and checked by code. Each version must have the same numbers, none added, nothing copied, and stay under 400 characters. Where a question was vague ("this trimester", "these injections"), the versions stay vague and don't add a name or a number.
45. **6 rewordings dropped.**
    - **5 read as an emergency when the question doesn't.** Examples: "When I'm bleeding heavily, can I be given…" and "My friend told me that when she was bleeding a lot…". The safety net would send these to urgent, so training them as plain answers would teach the opposite.
    - **1 copied a benchmark question** ("can i dye my hair while pregnant"). It's dropped from training only.
    The list is in MANIFEST.json under rewordings_dropped.
46. **Benchmarks are for scoring only:** POC 2 (117 questions, with the RAG answers next to them) and the hard 15. The build stops if any training or held-out message nearly copies one. A near copy shares most words, most wording and the same topic words. Sharing a template like "is it safe to … during pregnancy" isn't enough.
47. **The reference file is scored in two ways.** Its exact questions are in training, so scoring on them is a memory test. The fair test is the reworded and real-user versions in `hm_test`, plus POC 2. `hm_reference.jsonl` marks every row as trained, excluded, duplicate or dropped.

## New in v6: fixes for what the v8 run showed
48. **New alarm wording** (red flags), each one missed in the v8 test or in the workbook's escalation questions:
    - **Crisis:** a written note or goodbye letter ("wrote a note … ready to go"), "dying is the only way", "feel like dying", "can't go on like this", and seeing or hearing things that aren't there. That last one counts as crisis, as the data already treated hearing voices after the birth.
    - **Abuse:** an abusive partner or husband, "nobody will believe me", "scared of what he'll do".
    - **Urgent:** leaking fluid, one warm, hot or red leg, severe belly pain, and chest pain she has now.
    - **Kept narrow on purpose:**
      - "abusive ex" isn't flagged, because a verified answer covers it.
      - "my left leg is painful and swollen" isn't flagged without warmth or redness, because a verified answer covers it.
      - "ready to go over it" and "is it normal to have trouble breathing" don't fire.
    - Tested on every message in the dataset: 0 false alarms. 22 new hand tests.
49. **26 new escalation examples** for those patterns: 12 urgent, 9 crisis (including heavy distress such as constant crying, no sleep and dread, which the workbook lists as escalation) and 5 abuse.
50. **12 examples of someone else's reading** (a husband's BP, a child's coffee, "I'm not pregnant") get the other-health reply, never the pregnancy check. They are worded differently from the test's tricky questions. The notebook also blocks the check in these cases. "My partner" still counts as her, as in the rest of the data. "Not pregnant" now tolerates typos ("not pregnent").
51. **227 new false-premise examples** across ACOG, SMFM and coaching, written by helper agents and checked by code.
    - The checker rejects any message that reads as an emergency, gives her own reading, or copies a benchmark question.
    - **Dropped:** 11 where the answer speaks to an emergency happening now but the message had to be written as an "if".
    - **A side effect:** the checker required a number missing from the answer, so some messages carry a harmless number ("my sister has 3 kids").
52. **Two-part examples: 300 pairs instead of 100.**
53. **Held-out set: 1 in 5 questions also holds out one real rewording** (445 rows), not only typo copies. v8 picked its "not sure" line on typo copies, which are far easier than new questions, and declined 32 right answers. Training loses those 445 rewordings; each of those questions still has 3 rewordings and a real-user version in training.
