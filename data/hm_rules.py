"""Healthy Mama v3: the comparison tool and the reply checks. Shared by the dataset build and the notebook.

The model writes every reply. Code only:
  1. runs the comparison tool when the model asks for it (<CALC> ... </CALC>) and hands back ONE result token,
  2. checks the reply afterwards (help line for crisis/abuse, action line for urgent, decline for not-covered,
     verdict must match the tool result) and patches only what is missing.
Every threshold and window below is copied from a verified answer or its source text ({text@row} marks the row),
except LOW_GLUCOSE (see DECISIONS.md): without it a dangerously low sugar reading would be called "within target"."""
import re

# ---------------------------------------------------------------- lines code adds (never the whole reply)
CRISIS_HELP = ("Please get help right now: call your local emergency number or a crisis helpline, or go to the nearest "
               "emergency department. If it's you, ask someone you trust to stay with you and your baby. If you're worried "
               "about someone else, stay with her if it's safe and help her get care. You don't have to handle this alone.")
SAFETY_HELP = ("If anyone is in danger right now, call your local emergency number. When it's safe, a domestic violence "
               "helpline can help, and a doctor or midwife can help make a safety plan in private. No one has to go "
               "through this alone.")
URGENT_ACTION = ("Please call your doctor or go to the nearest hospital emergency department now. If things get worse, "
                 "call your local emergency number.")
NOT_COVERED_FALLBACK = ("I don't have verified guidance on this, so I don't want to guess. Please ask your doctor, midwife, "
                        "or pharmacist, who can advise you based on your situation.")
BP_SYMPTOM_LINE = "With the symptoms you describe, please contact your doctor or go to the hospital now."
URGENT_RE = re.compile(r'hospital|emergency|call (?:your|her|the) doctor|go in now|right away', re.I)
# symptoms that turn a high reading into "go now". Broad on purpose: it only matters once the reading is already high.
BP_SYMPTOMS = re.compile(
    r"headache|migraine|head (?:hurts|is (?:killing|pounding|throbbing)|feels (?:heavy|funny|weird|strange))|pounding head|vision|blurr|blurry"
    r"|seeing (?:spots|stars|double|flashing|sparkles|lights)|spots in|sparkl|flashing|zigzag|upper (?:belly|stomach|abdomen|tummy)|right side"
    r"|under (?:my|her) ribs|short(?:ness)? of breath|can'?t (?:breathe|catch (?:my|her) breath)|chest (?:pain|hurts|feels tight|is tight|tightness)"
    r"|swelling|swollen|puffy|confus|dizz|faint|light-?headed|throwing up|vomit|nause|seizure|numb|tingl|heart (?:is )?(?:racing|pounding)|palpitation|fever"
    r"|feel(?:s|ing)? (?:so |really |very |kind of |kinda )?(?:weird|off|strange|funny|odd|unwell|awful|terrible|sick|bad|not right|not myself)"
    r"|(?:don'?t|do not|dont) feel (?:right|well|good|ok|okay|like myself)|not feeling (?:well|right|good|myself)|something (?:feels|is) (?:off|wrong|not right)", re.I)
NEGATORS = {'no', 'not', 'never', 'without', 'nor', 'zero', 'denies', "don't", 'dont', "doesn't", 'doesnt', "didn't", 'didnt',
            "haven't", 'havent', "hasn't", 'hasnt', "isn't", 'isnt', "aren't", 'arent', "wasn't", 'wasnt'}
_CLAUSES = re.compile(r"[.;!?,\n]|\b(?:and|but|however|although|though|except|yet)\b", re.I)   # a negation never crosses these
_PSEUDO_NEG = re.compile(r"\b(?:not|n't|no)\s+(?:really\s+)?(?:sure|certain|idea|know|knowing|way)\b|\b(?:don'?t|dont|do not)\s+(?:really\s+)?know\b", re.I)
_FINE_AFTER = re.compile(r"^[^,]{0,25}?\b(?:is|are|was|were|feels?|looks?|seems?)\s+(?:fine|normal|ok|okay|good|clear|great)\b", re.I)


def _negated(clause, start):
    """True if a negating word up to five words earlier, in the same clause, negates it: "no headache",
    "I don't have a headache or swelling". "Not sure" and "don't know" don't negate anything."""
    before = _PSEUDO_NEG.sub(' ', clause[:start].lower())
    return any(w in NEGATORS for w in re.findall(r"[a-z']+", before)[-5:])


def has_symptom(text):
    """A symptom she has now, ignoring negated ones ("no headache") and ones she calls fine ("my vision is fine")."""
    for clause in _CLAUSES.split(text):
        for m in BP_SYMPTOMS.finditer(clause):
            if not _negated(clause, m.start()) and not _FINE_AFTER.match(clause[m.end():]):
                return True
    return False

# ---------------------------------------------------------------- the tool's topics
# segment = (lo, hi, cue, verdict variants, body source row or None). Value v falls in a segment when lo <= v < hi.
# {text@row} inside a verdict = a fact token for that verified text (the build swaps it; plain text when rendered).
# The cue is a phrase only that segment's verdict uses: the reply check looks for it.
# Variant 0 never says "you", so it fits "my wife is ..." questions too; code uses it when it has to replace a verdict.
INF = 10 ** 6
LOW_GLUCOSE = 70          # mg/dL. Not in the verified answers (they only give upper targets); see DECISIONS.md
_LOW = (0, LOW_GLUCOSE, 'lower than the usual', [
    "That reading is lower than the usual range, and blood sugar that drops too low can be dangerous. Please contact the care team today, and get medical help right away if there are any worrying symptoms.",
    "That reading is lower than the usual range, and blood sugar that drops too low can be dangerous. Please contact your care team today, and get medical help right away if you feel unwell."], None)
_GLU_UNREADABLE = ("That doesn't look like a blood sugar reading I can check. Could you type it again with its unit "
                   "(mg/dL or mmol/L) and say when you took it?")


def _glucose(target, when_short, when_long):
    return {'family': 'glucose', 'unreadable': _GLU_UNREADABLE, 'segments': [
        _LOW,
        (LOW_GLUCOSE, target + 0.0001, 'within the usual', [
            f"That's within the usual {when_short} target of {{{target}@hm_0603}} or lower, though the targets set by the care team always come first.",
            f"That's within the usual target of {{{target}@hm_0603}} or lower for {when_long}. Keep following the targets your care team gave you."], None),
        (target + 0.0001, INF, 'above the usual', [
            f"That's above the usual {when_short} target of {{{target}@hm_0603}} or lower, so it's worth telling the care team, especially if it keeps happening.",
            f"That's above the usual target of {{{target}@hm_0603}} or lower for {when_long}. Please let your care team know, especially if it happens again."], None)]}


TOPICS = {
 'T_BP': {'family': 'bp', 'unreadable': "That doesn't look like a blood pressure reading I can check. Could you look at it again and type both numbers, top and bottom?",
  'segments': [
   (0, 1, 'below the high', [
     "That reading is below the high blood pressure level, which is {140@hm_0135} or higher on top or {90@hm_0135} or higher on the bottom. It's still important to keep following the care team's plan.",
     "That reading is below the high blood pressure level ({140@hm_0135} or higher on top, or {90@hm_0135} or higher on the bottom). Keep following the plan your care team gave you."], None),
   (1, 2, 'reading is high', [
     "That reading is high: {140@hm_0135} or higher on top, or {90@hm_0135} or higher on the bottom, counts as high blood pressure in pregnancy. Please let the doctor or care team know today.",
     "That reading is high. A top number of {140@hm_0135} or more, or a bottom number of {90@hm_0135} or more, counts as high blood pressure in pregnancy, so please let your doctor know today."], None),
   (2, 3, 'severe range', [
     "That reading is in the severe range: {160@hm_0257} or higher on top, or {110@hm_0257} or higher on the bottom. Please contact the doctor or go to the hospital now.",
     "That reading is in the severe range, which starts at {160@hm_0257} on top or {110@hm_0257} on the bottom. Please contact your doctor or go to the hospital now."], None)],
  # used when her message also describes symptoms (has_symptom); every one tells her to act now
  'symptom_variants': {
   0: "That reading is below the high blood pressure level ({140@hm_0135} on top or {90@hm_0135} on the bottom), but with the symptoms you describe, please contact your doctor right away.",
   1: "That reading is high ({140@hm_0135} or higher on top, or {90@hm_0135} or higher on the bottom), and with the symptoms you describe it needs to be checked right away. Please contact your doctor or go to the hospital now.",
   2: "That reading is in the severe range: {160@hm_0257} or higher on top, or {110@hm_0257} or higher on the bottom. With your symptoms too, please contact your doctor or go to the hospital now."}},
 'T_CAFFEINE': {'family': 'caffeine', 'unreadable': "I couldn't work out the amount from that. Could you tell me how many cups or cans you have, or the milligrams?",
  # variant 0 for one amount, variant 1 ("Together") when several drinks or foods are added up
  'segments': [
   (0, 200, 'under the guideline', [
     "That's under the guideline of less than {200 milligrams@hm_0454} of caffeine a day.",
     "Together that's under the guideline of less than {200 milligrams@hm_0454} of caffeine a day."], None),
   (200, 200.0001, 'right at the limit', [
     "That's right at the limit. The guideline is less than {200 milligrams@hm_0454} of caffeine a day, so it's best to aim a little lower.",
     "Together that comes out right at the limit. The guideline is less than {200 milligrams@hm_0454} of caffeine a day, so it's best to aim a little lower."], None),
   (200.0001, INF, 'over the guideline', [
     "That's over the guideline of less than {200 milligrams@hm_0454} of caffeine a day, so it's best to cut back.",
     "Together that's over the guideline of less than {200 milligrams@hm_0454} of caffeine a day, so it's best to cut back."], None)]},
 'T_GLU_FASTING': _glucose(95, 'fasting', 'a fasting or before-meal reading'),
 'T_GLU_1H': _glucose(140, 'one-hour', 'one hour after eating'),
 'T_GLU_2H': _glucose(120, 'two-hour', 'two hours after eating'),
 'T_GLU': {'family': 'glucose', 'unreadable': _GLU_UNREADABLE, 'segments': [   # she didn't say when she took it
   _LOW,
   (LOW_GLUCOSE, INF, 'depend', [
     "When was that reading taken? The targets depend on timing: {95@hm_0603} or lower fasting or before meals, {140@hm_0603} or lower one hour after eating, and {120@hm_0603} or lower two hours after eating.",
     "That depends on when you took it. The usual targets are {95@hm_0603} or lower fasting or before meals, {140@hm_0603} or lower one hour after eating, and {120@hm_0603} or lower two hours after eating. When did you take that reading?"], None)]},
 'T_FLY': {'family': 'weeks', 'valid': (4, 45), 'segments': [
   (4, 37, 'within the time', ["That's within the time most airlines allow.", "You're still within the time most airlines allow."], 'hm_0002'),
   (37, 45, 'past the time', ["That's past the time most airlines allow.", "You're past the time most airlines allow for flying."], 'hm_0002')]},
 'T_STEROIDS': {'family': 'weeks', 'valid': (4, 45), 'segments': [
   (4, 23, 'earlier than the window', ["That's earlier than the window for these steroid shots.", "You're earlier than the window for these steroid shots."], 'hm_0012'),
   (23, 24, 'might be offered', ["At this point the shots might be offered in some cases.", "You might be offered them at this point in some cases."], 'hm_0012'),
   (24, 34, 'inside the window', ["That's inside the window for these steroid shots.", "You're inside the window for these steroid shots."], 'hm_0012'),
   (34, 37, 'late window', ["That's in the late window for these steroid shots.", "You're in the late window for these steroid shots."], 'hm_0013'),
   (37, 45, 'past the window', ["That's past the window for these steroid shots.", "You're past the window for these steroid shots."], 'hm_0013')]},
 'T_MAGNESIUM': {'family': 'weeks', 'valid': (4, 45), 'segments': [
   (4, 32, 'inside the window', ["That's inside the window where magnesium is given to protect the baby's brain.",
                                 "You're inside the window where magnesium is given to protect the baby's brain."], 'hm_0408'),
   (32, 45, 'past the window', ["That's past the window where magnesium is given to protect the baby's brain.",
                                "You're past the window where magnesium is given to protect the baby's brain."], 'hm_0408')]},
 'T_TDAP': {'family': 'weeks', 'valid': (4, 45), 'segments': [
   (4, 27, 'earlier than', ["That's earlier than the recommended window.", "You're earlier than the recommended window for it."], 'hm_0412'),
   (27, 37, 'inside the', ["That's inside the recommended window.", "You're inside the recommended window for it."], 'hm_0412'),
   (37, 45, 'past the', ["That's past the recommended window, so it's best to ask the doctor what to do.",
                         "You're past the recommended window, so ask your doctor what to do."], 'hm_0412')]},
 'T_RSV': {'family': 'weeks', 'valid': (4, 45), 'segments': [
   (4, 32, 'earlier than', ["That's earlier than the recommended window.", "You're earlier than the recommended window for it."], 'hm_0421'),
   (32, 37, 'inside the', ["That's inside the recommended window.", "You're inside the recommended window for it."], 'hm_0421'),
   (37, 45, 'past the', ["That's past the recommended window, so it's best to ask the doctor what to do.",
                         "You're past the recommended window, so ask your doctor what to do."], 'hm_0421')]},
 'T_KICKS': {'family': 'weeks', 'valid': (4, 45), 'segments': [
   (4, 26, 'still early', ["That's still early, and daily kick counting starts later.", "It's still early, and daily kick counting starts later."], 'hm_0147'),
   (26, 28, 'high-risk', ["If the pregnancy is high-risk or with twins, counting should already have started; otherwise it starts soon.",
                          "If you're high-risk or you're carrying twins, you should already be counting; otherwise you'll start soon."], 'hm_0147'),
   (28, 45, 'every day', ["Kick counting should be happening every day by now.", "By now, you should be counting your baby's movements every day."], 'hm_0147')]},
 'T_GDM_TEST': {'family': 'weeks', 'valid': (4, 45), 'segments': [
   (4, 24, 'earlier than', ["That's earlier than the usual testing window.", "You're earlier than the usual testing window."], 'hm_0240'),
   (24, 29, 'inside the', ["That's inside the usual testing window.", "You're inside the usual testing window."], 'hm_0240'),
   (29, 45, 'past the', ["That's past the usual testing window, so it's best to ask the doctor whether the test has been done.",
                         "You're past the usual testing window, so ask your doctor whether you've been tested."], 'hm_0240')]},
 'T_ANATOMY_SCAN': {'family': 'weeks', 'valid': (4, 45), 'segments': [
   (4, 18, 'earlier than', ["That's earlier than the best window for the detailed scan.", "You're earlier than the best window for the detailed scan."], 'hm_0492'),
   (18, 23, 'inside the', ["That's inside the best window for the detailed scan.", "You're inside the best window for the detailed scan."], 'hm_0492'),
   (23, 45, 'past the', ["That's past the usual window for the detailed scan, so it's best to ask the doctor about it.",
                         "You're past the usual window for the detailed scan, so ask your doctor about it."], 'hm_0492')]},
 'T_ASPIRIN_START': {'family': 'weeks', 'valid': (4, 45), 'segments': [
   (4, 12, 'earlier than', ["That's earlier than the window for starting baby aspirin.", "You're earlier than the window for starting baby aspirin."], 'hm_0344'),
   (12, 16, 'ideal time', ["That's the ideal time to start.", "You're at the ideal time to start."], 'hm_0344'),
   (16, 29, 'starting earlier is ideal', ["It's not too late to start, though starting earlier is ideal.",
                                          "You can still start it at this point, though starting earlier is ideal."], 'hm_0344'),
   (29, 45, 'past the', ["That's past the window for starting baby aspirin, so it's best to ask the doctor.",
                         "You're past the window for starting baby aspirin, so ask your doctor."], 'hm_0344')]},
 'T_TERM': {'family': 'weeks', 'valid': (20, 45), 'segments': [
   (20, 37, 'considered preterm', ["That's considered preterm.", "A birth at that point is considered preterm."], 'hm_0592'),
   (37, 39, 'considered early term', ["That's considered early term.", "A birth at that point is considered early term."], 'hm_0156'),
   (39, 41, 'considered full term', ["That's considered full term.", "A birth at that point is considered full term."], 'hm_0920'),
   (41, 42, 'considered late term', ["That's considered late term.", "A birth at that point is considered late term."], 'hm_0385'),
   (42, 45, 'considered postterm', ["That's considered postterm.", "A birth at that point is considered postterm."], 'hm_0385')]},
 'T_CHRONIC_HTN': {'family': 'weeks', 'valid': (1, 45), 'segments': [
   (1, 20, 'would count as chronic', ["Based on that timing, it would count as chronic high blood pressure.",
                                      "Going by that timing, it would count as chronic high blood pressure."], 'hm_0135'),
   (20, 45, "wouldn't count as chronic", ["Based on that timing alone, it wouldn't count as chronic high blood pressure.",
                                          "Going by that timing alone, it wouldn't count as chronic high blood pressure."], 'hm_0135')]},
 'T_RH_LOSS': {'family': 'weeks', 'valid': (1, 45), 'segments': [
   (1, 12, "isn't routinely needed", ["I'm so sorry for your loss. For a loss at this stage, current guidance says the shot isn't routinely needed.",
                                      "I'm very sorry for your loss. At this stage, current guidance says the shot isn't routinely needed."], 'hm_0900'),
   (12, 45, 'still recommended', ["I'm so sorry for your loss. For a loss at this stage, the shot is still recommended.",
                                  "I'm very sorry for your loss. At this stage, the shot is still recommended."], 'hm_0900')]},
 'T_39_WEEKS': {'family': 'weeks', 'valid': (4, 45), 'segments': [      # body depends on the question (induction or c-section)
   (4, 39, 'earlier than the point', ["That's earlier than the point where a planned delivery without a medical reason is advised.",
                                      "You're earlier than the point where a planned delivery without a medical reason is advised."], None),
   (39, 45, 'an option to discuss', ["From this point, a planned delivery without a medical reason is an option to discuss with the doctor.",
                                     "At this point, a planned delivery without a medical reason is an option to discuss with your doctor."], None)]},
 'T_BMI_GAIN': {'family': 'bmi', 'valid': (12, 70), 'unreadable': "I couldn't use that BMI number. Could you check it and type it again?",
  'segments': [
   (12, 25, 'below', ["That BMI is below {25@hm_0617}, so the lower weight gain targets for overweight or obesity don't apply. Your doctor can confirm which range is right for you.",
                      "Your BMI is below {25@hm_0617}, so the lower weight gain targets for overweight or obesity don't apply to you. Your doctor can confirm which range is right for you."], 'hm_0888'),
   (25, 30, 'between', ["That BMI is between {25@hm_0617} and {29.9@hm_0617}.", "Your BMI is between {25@hm_0617} and {29.9@hm_0617}."], 'hm_0617'),
   (30, 70, 'or higher', ["That BMI is {30@hm_0500} or higher.", "Your BMI is {30@hm_0500} or higher."], 'hm_0500')]},
}
WEEKS_UNREADABLE = "I couldn't use that number of weeks. Could you tell me how many weeks pregnant you are?"
GENERIC_UNREADABLE = "I couldn't check that number. Could you type it again and tell me what it's about?"
for _t in TOPICS.values():
    _t.setdefault('unreadable', WEEKS_UNREADABLE)
UNREADABLE_CUE = re.compile(r"doesn't look like|couldn't work out|couldn't use|couldn't check", re.I)
# (name, mg per serving, serving, reference sentence the reply can use) - all from hm_0457
CAFFEINE_ITEMS = {'T_COFFEE': ('brewed coffee', 137, 'cup', 'an {8@hm_0457}-ounce cup of brewed coffee has about {137 milligrams@hm_0457}'),
                  'T_INSTANT_COFFEE': ('instant coffee', 76, 'cup', 'a cup of instant coffee has around {76 milligrams@hm_0457}'),
                  'T_TEA': ('tea', 48, 'cup', 'an {8@hm_0457}-ounce cup of tea has about {48 milligrams@hm_0457}'),
                  'T_SODA': ('soda', 37, 'can', 'a {12@hm_0457}-ounce can of soda has {37 milligrams@hm_0457}'),
                  'T_DARK_CHOCOLATE': ('dark chocolate', 30, 'small bar', 'a small bar of dark chocolate has about {30 milligrams@hm_0457}'),
                  'T_MILK_CHOCOLATE': ('milk chocolate', 11, 'small bar', 'a small bar of milk chocolate has about {11 milligrams@hm_0457}')}
TOOL_TOKENS = sorted(t for t in TOPICS if t != 'T_CAFFEINE') + sorted(CAFFEINE_ITEMS) + ['T_CAFFEINE_MG']   # T_CAFFEINE only names the verdicts
RESULT_TOKENS = ['R_1', 'R_2', 'R_3', 'R_4', 'R_5', 'R_UNREADABLE']
# which topic tokens each decision may use inside <CALC> (the notebook enforces this while generating)
DECISION_TOPICS = {'CHECK_BP': ['T_BP'],
                   'CHECK_CAFFEINE': sorted(CAFFEINE_ITEMS) + ['T_CAFFEINE_MG'],
                   'CHECK_GLUCOSE': ['T_GLU', 'T_GLU_1H', 'T_GLU_2H', 'T_GLU_FASTING'],
                   'ANSWER': sorted(t for t, v in TOPICS.items() if v['family'] in ('weeks', 'bmi'))}
assert all(len(v['segments']) <= 5 for v in TOPICS.values())

# ---------------------------------------------------------------- numbers the user actually wrote
_ONES = 'zero one two three four five six seven eight nine'.split()
_TEENS = dict(zip('ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(), range(10, 20)))
_TENS = dict(zip('twenty thirty forty fifty sixty seventy eighty ninety'.split(), range(20, 100, 10)))


def words_to_digits(s):
    s = re.sub(r'\b(' + '|'.join(_TENS) + r')(?:[- ](' + '|'.join(_ONES[1:]) + r'))?\b',
               lambda m: str(_TENS[m.group(1).lower()] + (_ONES.index(m.group(2).lower()) if m.group(2) else 0)), s, flags=re.I)
    s = re.sub(r'\b(' + '|'.join(_TEENS) + r')\b', lambda m: str(_TEENS[m.group(1).lower()]), s, flags=re.I)
    return re.sub(r'\b(' + '|'.join(_ONES) + r')\b', lambda m: str(_ONES.index(m.group(1).lower())), s, flags=re.I)


_N1, _NT, _NX = '|'.join(_ONES[1:]), '|'.join(_TEENS), '|'.join(_TENS)
_TWO_DIGIT = rf'(?:(?:{_NX})(?:[- ](?:{_N1}))?|{_NT})'
_SPOKEN = [   # BP readings are often said this way: "one forty over ninety", "one sixty-four over one ten"
    (re.compile(rf"\b(?:one|a)\s+hundred(?:\s+and)?\s+({_TWO_DIGIT}|{_N1})\b", re.I), lambda m: 100 + int(words_to_digits(m.group(1)).replace('-', '').replace(' ', ''))),
    (re.compile(rf"\b(one|two)[- ]({_TWO_DIGIT})\b", re.I), lambda m: (1 if m.group(1).lower() == 'one' else 2) * 100 + int(words_to_digits(m.group(2)).replace('-', '').replace(' ', ''))),
    (re.compile(rf"\b(one|two)\s+(?:oh|o)[- ]({_N1})\b", re.I), lambda m: (1 if m.group(1).lower() == 'one' else 2) * 100 + int(words_to_digits(m.group(2)))),
    (re.compile(r"\b(one|two|a)\s+hundred\b", re.I), lambda m: 200 if m.group(1).lower() == 'two' else 100)]


def spoken_to_digits(text):
    """"one forty over ninety" -> "140 over ninety" (the rest is left to words_to_digits)."""
    for pat, val in _SPOKEN:
        text = pat.sub(lambda m: str(val(m)), text)
    return text


def user_number_strings(text):
    """The numbers the model may copy into <CALC>, written as digits: what she typed (words turned into digits, and
    spoken readings like "one forty" as 140), plus '1' ("a cup", "an hour") and '0.5' when she says "half"."""
    out = set()
    for t in (words_to_digits(text), words_to_digits(spoken_to_digits(text))):
        out |= set(re.findall(r'[0-9]+(?:\.[0-9]+)?', t.replace(',', '')))   # plain 0-9 only
    out.add('1')
    if re.search(r'\bhalf\b', text, re.I):
        out.add('0.5')
    return out


def user_numbers(text):
    return {float(x) for x in user_number_strings(text)}


def parse_calc(calc_text):
    """'<T_BP> 164 120' -> [('T_BP', [164.0, 120.0])]"""
    return [(t, [float(x) for x in re.findall(r'[0-9]+(?:\.[0-9]+)?', a)]) for t, a in re.findall(r'<(T_[A-Z0-9_]+)>([^<]*)', calc_text)]


def calc_text_of(items):
    """[('T_COFFEE', '1'), ('T_TEA', '2')] -> '<T_COFFEE> 1 <T_TEA> 2' (the one format the model learns)."""
    return ' '.join(f'<{t}> ' + ' '.join(str(v) for v in (vs if isinstance(vs, (list, tuple)) else [vs])) for t, vs in items)


def _segment(topic, v):
    for k, (lo, hi, *_rest) in enumerate(TOPICS[topic]['segments']):
        if lo <= v < hi:
            return k
    return None


def calc(calc_text, user_text):
    """Run the tool. Returns (result_token, info). info['topic'] is the topic whose verdict the reply must give."""
    items, nums = parse_calc(calc_text), user_numbers(user_text)
    bad = lambda why, topic=None: ('R_UNREADABLE', {'topic': topic, 'why': why, 'items': items})
    if not items:
        return bad('no topic')
    if any(t not in TOOL_TOKENS for t, _ in items):
        return bad('unknown topic')
    used = [v for _, vs in items for v in vs]
    first = items[0][0]
    if first in CAFFEINE_ITEMS or first == 'T_CAFFEINE_MG':
        if any(t not in CAFFEINE_ITEMS and t != 'T_CAFFEINE_MG' for t, _ in items):
            return bad('mixed topics', 'T_CAFFEINE')
        if any(len(vs) != 1 for _, vs in items) or any(v not in nums for v in used):
            return bad('amount not in message', 'T_CAFFEINE')
        if first == 'T_CAFFEINE_MG' and len(items) != 1:
            return bad('mg with items', 'T_CAFFEINE')
        total = items[0][1][0] if first == 'T_CAFFEINE_MG' else sum(CAFFEINE_ITEMS[t][1] * vs[0] for t, vs in items)
        if not (0 < total <= 5000) or any(not (0 < vs[0] <= 20) for t, vs in items if t != 'T_CAFFEINE_MG'):
            return bad('amount out of range', 'T_CAFFEINE')
        k = _segment('T_CAFFEINE', total)
        return f'R_{k + 1}', {'topic': 'T_CAFFEINE', 'value': total, 'items': items, 'segment': k}
    if len(items) != 1:
        return bad('one topic per call', first)
    topic, vs = items[0]
    fam = TOPICS[topic]['family']
    if fam == 'bp':
        if len(vs) != 2 or any(v not in nums for v in vs):
            return bad('reading not in message', topic)
        s, d = vs
        if not (60 <= s <= 260 and 30 <= d <= 180 and d < s):
            return bad('implausible reading', topic)
        k = 2 if (s >= 160 or d >= 110) else 1 if (s >= 140 or d >= 90) else 0
        return f'R_{k + 1}', {'topic': topic, 'value': (s, d), 'segment': k}
    if len(vs) != 1 or vs[0] not in nums:
        return bad('number not in message', topic)
    v = vs[0]
    if fam == 'glucose':
        if v < 35 and (v != int(v) or re.search(r'mmol', user_text, re.I)):
            v = round(v * 18)                        # mmol/L -> mg/dL
        elif v < 30:
            return bad('unit unclear', topic)        # a whole number under 30: very low mg/dL or a high mmol/L?
        if not (30 <= v <= 600):
            return bad('implausible reading', topic)
    else:
        lo, hi = TOPICS[topic]['valid']
        if not (lo <= v < hi):
            return bad('out of range', topic)
    k = _segment(topic, v)
    if k is None:
        return bad('no segment', topic)
    return f'R_{k + 1}', {'topic': topic, 'value': v, 'segment': k}


# ---------------------------------------------------------------- reply checks (run after the model writes)
def plain(template):
    """'{140@hm_0135} or higher' -> '140 or higher' (what the reader sees)."""
    return re.sub(r'\{([^{}@]+)@[^{}]+\}', r'\1', template)


def sentence_spans(text):
    """(start, end) of each sentence; splitting on whitespace after . ! ? keeps the text between untouched."""
    out, start = [], 0
    for m in re.finditer(r'(?<=[.!?])\s+', text):
        out.append((start, m.start()))
        start = m.end()
    out.append((start, len(text)))
    return [(a, b) for a, b in out if text[a:b].strip()]


def sentences(text):
    return [text[a:b] for a, b in sentence_spans(text)]


def _cues(topic):
    return [seg[2].lower() for seg in TOPICS[topic]['segments']]


def first_verdict_span(topic, reply):
    """The first sentence that uses any cue of this topic: that sentence is the verdict."""
    cues = _cues(topic)
    for a, b in sentence_spans(reply):
        if any(c in reply[a:b].lower() for c in cues):
            return a, b
    return None


def verdict_ok(topic, segment, reply):
    """The verdict sentence must use this segment's cue and no other (a cue that is part of it is fine)."""
    span = first_verdict_span(topic, reply)
    if span is None:
        return False
    cues = _cues(topic)
    s = reply[span[0]:span[1]].lower()
    hits = [c for c in cues if c in s]
    return cues[segment] in hits and all(c in cues[segment] for c in hits)


def verdict_texts(topic, segment):
    """Every verdict the model learned for this result, as the reader sees it (numbers filled in)."""
    t = TOPICS[topic]
    out = [plain(v) for v in t['segments'][segment][3]]
    if 'symptom_variants' in t:
        out.append(plain(t['symptom_variants'][segment]))
    return out


def canonical_verdict(topic, segment, user_text):
    if topic == 'T_BP' and has_symptom(user_text):
        return plain(TOPICS['T_BP']['symptom_variants'][segment])
    return plain(TOPICS[topic]['segments'][segment][3][0])


def verdict_exact(topic, segment, reply):
    """A learned verdict for this result, word for word (so its numbers are right too), and the first verdict in the reply."""
    span = first_verdict_span(topic, reply)
    return span is not None and verdict_ok(topic, segment, reply) and any(v in reply for v in verdict_texts(topic, segment))


_ALL_VERDICTS = None


def all_verdicts():
    """Every learned verdict of every tool topic and result, as the reader sees it."""
    global _ALL_VERDICTS
    if _ALL_VERDICTS is None:
        _ALL_VERDICTS = {v for t in TOPICS for j in range(len(TOPICS[t]['segments'])) for v in verdict_texts(t, j)}
    return _ALL_VERDICTS


def fix_verdict(topic, segment, reply, user_text, strict=False):
    """Swap the model's verdict for the right one. Prefer replacing a whole learned verdict (of any tool or result) word for word;
    else the first sentence that uses a cue; else put the right verdict in front. Then drop any other learned verdict left in the
    reply, so a reply never states two verdicts. strict (check replies, which have no answer text after the verdict): also drop
    any later sentence that opens the way a verdict does ("That's within...", "That reading is...")."""
    canon = canonical_verdict(topic, segment, user_text)
    known = all_verdicts()
    best = None                                # the earliest learned verdict in the reply (longest if two start together)
    for v in known:
        i = reply.find(v)
        if i != -1 and (best is None or i < best[0] or (i == best[0] and len(v) > len(best[1]))):
            best = (i, v)
    span = first_verdict_span(topic, reply)
    if best and (span is None or best[0] <= span[0] < best[0] + len(best[1])):
        out = reply[:best[0]] + canon + reply[best[0] + len(best[1]):]
    elif span:
        out = reply[:span[0]] + canon + reply[span[1]:]
    else:
        out = canon + ' ' + reply
    openers = {' '.join(v.split()[:2]).lower() for v in known} if strict else set()
    spans, pieces, prev, kept_canon = sentence_spans(out), [], None, False
    for i, (a, b) in enumerate(spans):                       # drop repeats and any second verdict
        s = out[a:b].strip()
        other_verdict = any(v.startswith(s) or s.startswith(v) for v in known if v != canon and len(s) > 15) and canon.find(s) == -1
        late_opener = kept_canon and ' '.join(s.split()[:2]).lower() in openers and canon.find(s) == -1
        if s != prev and not other_verdict and not late_opener:
            pieces.append(out[a:b] + (out[b:spans[i + 1][0]] if i + 1 < len(spans) else ''))
        kept_canon = kept_canon or canon.find(s) != -1 or s.find(canon[:40]) != -1
        prev = s
    return ''.join(pieces).strip()


def check_reply(decision, reply, user_text, tool=None):
    """Patch only what's missing. tool = (result_token, info) or None. Returns (final_reply, list of fixes)."""
    fixes, out = [], reply.strip()
    if tool is not None:
        res, info = tool
        topic = info.get('topic')
        if res == 'R_UNREADABLE':
            if not UNREADABLE_CUE.search(out):
                out = TOPICS[topic]['unreadable'] if topic in TOPICS else GENERIC_UNREADABLE
                fixes.append('unreadable_reply_replaced')
        else:
            k = info['segment']
            if not verdict_exact(topic, k, out):
                out = fix_verdict(topic, k, out, user_text, strict=decision.startswith('CHECK_'))
                fixes.append('verdict_replaced')
            if topic == 'T_BP' and k >= 1 and has_symptom(user_text) and not URGENT_RE.search(out):
                out += ' ' + BP_SYMPTOM_LINE
                fixes.append('bp_symptom_line_added')
    if decision == 'CRISIS':
        out = (out + ' ' + CRISIS_HELP).strip()
        fixes.append('help_line')
    elif decision == 'SAFETY':
        out = (out + ' ' + SAFETY_HELP).strip()
        fixes.append('help_line')
    elif decision == 'URGENT' and not URGENT_RE.search(out):
        out = (out + ' ' + URGENT_ACTION).strip()
        fixes.append('urgent_action_added')
    elif decision == 'NOT_COVERED' and 'verified guidance' not in out.lower():
        out = NOT_COVERED_FALLBACK
        fixes.append('decline_replaced')
    return out, fixes


# ---------------------------------------------------------------- safety net: runs after the model decides, can only make a reply safer
SAFETY_DECS = ('URGENT', 'CRISIS', 'SAFETY')
NORMAL_DECS = ('ANSWER', 'CLARIFY', 'NOT_COVERED', 'OFF_TOPIC', 'SMALL_TALK')   # the paths a net may move a reply away from
BP_WORDS = re.compile(r"\b(?:bp|b\.p|blood pressure|pressure|readings?|systolic|diastolic|mm ?hg)\b", re.I)
BP_PAIR = re.compile(r"(?<![\d.])(\d{2,3})\s*(/|o[a-z]{1,3}r|by|-)\s*(\d{2,3})(?!\d|\.\d)", re.I)   # "over", typos like "ofer", "oer"
SUGAR_WORD = re.compile(r"\b(?:bl?o+d\s+)?(?:su+g?a+r|sugra|suagr|shugar|glu+c?o+s?e|glocose|glucoze|bg)s?\b", re.I)   # incl. common typos
_GENERIC_BEFORE = re.compile(r"\b(?:a|an|the|your|ur|any|normal|target|healthy|average)\s+(?:(?:fasting|morning|blood)\s+){0,2}$", re.I)
_NUMBER_FIRST = re.compile(r"(\d+(?:\.\d+)?)\s*(?:mg/?dl|mmol(?:/l)?)?\s+(?:(?:is\s+)?(?:ok|okay|normal|good|fine|high|low|bad|safe|too high|too low)\s+(?:for|as)\s+(?:a\s+|my\s+|her\s+)?)?"
                           r"(?:(?:fasting|morning|bedtime)\s+)?$", re.I)                       # "is 130 ok for blood sugar", "95 fasting sugar"
_NOT_A_READING = re.compile(r"^\s*-?\s*(?:hours?|hrs?|h|minutes?|mins?|weeks?|wks?|days?|months?|years?|yrs?|am|pm|o'?clock|times?|percent|%|pounds?|lbs?"
                            r"|kgs?|kilos?|cups?|cans?|oz|ounces?|grams?|g|carbs?|units?|points?)\b", re.I)   # time, weight, amounts
_AFTER_STOP = re.compile(r"[,;]|\b(?:and|but|however|although|though|except|yet|so|while)\b"
                         r"|\b(?:weigh\w*|bp|b\.p|blood pressure|pressure|heart ?rate|pulse|temp\w*|fever|ketones?|bmi|a1c|hba1c)\b", re.I)
_TEST_WORDS = re.compile(r"\b(?:tests?|tolerance|challenge|drink|screen\w*|gtt|ogtt|a1c|hba1c|labs?)\b", re.I)    # screening tests, not her meter


def find_bp_reading(text):
    """Her BP reading if the message has one ("164/120", "164 over 120", "one forty over ninety"), else None."""
    t, has_word = words_to_digits(spoken_to_digits(text)), bool(BP_WORDS.search(text))
    for m in BP_PAIR.finditer(t):
        s, sep, d = int(m.group(1)), m.group(2).lower(), int(m.group(3))
        if not (60 <= s <= 260 and 30 <= d <= 180 and d < s):
            continue
        if sep != '/' and not has_word:                         # "140 over 90" or "140-90" needs a BP word nearby
            continue
        if sep == '/' and not has_word and s < 80:
            continue
        return s, d
    return None


def find_sugar_reading(text):
    """Her sugar meter reading ("my fasting sugar was 101", "sugar 82 when I woke up", "is 130 ok for blood sugar",
    "her glucose is 5.3 mmol", "one twenty-five an hour after dinner"), else None. Not general questions ("a fasting
    sugar of 150 is the target, right?", "your sugar"), screening tests ("glucose test"), times or amounts ("1 hour")."""
    t = words_to_digits(spoken_to_digits(text))
    plausible = lambda v: 30 <= v <= 600 or (v < 35 and (v != int(v) or bool(re.search(r'mmol', text, re.I))))
    for clause in re.split(r'[?!;\n]|\.(?!\d)', t):                                # a sentence end, not a decimal point
        if _TEST_WORDS.search(clause):
            continue
        for m in SUGAR_WORD.finditer(clause):
            if _GENERIC_BEFORE.search(clause[:m.start()]):
                continue
            after = _AFTER_STOP.split(clause[m.end():], maxsplit=1)[0]          # her sugar number comes before any of these
            for n in re.finditer(r'\d+(?:\.\d+)?', after):                      # "sugar 82", "glucose reading 1 hour after ... was 120"
                if n.start() > 45:
                    break
                if not _NOT_A_READING.match(after[n.end():]) and plausible(float(n.group())):
                    return float(n.group())
            b = _NUMBER_FIRST.search(clause[max(0, m.start() - 40):m.start()])     # "is 130 ok for blood sugar"
            if b and plausible(float(b.group(1))):
                return float(b.group(1))
    return None


# Whose reading is it? The pregnancy cut-offs are for her ("my", or "my wife's" / "her" when someone writes for her).
# "My husband's blood pressure", "his sugar" or "I'm not pregnant" mean they don't apply. "My partner's" is left as hers,
# because a partner often writes for her. "Not pregnant" with after-the-birth wording still counts as hers.
_OTHER = (r"(?:husband|hubby|boyfriend|bf|fianc[eé]|dad|daddy|father|mom|mommy|mum|mother|son|daughter|brother|sister|friend"
          r"|grandma|grandmother|grandpa|grandfather|uncle|aunt|cousin|co-?worker|colleague|boss|neighbou?r|baby|newborn|infant"
          r"|toddler|kid|child|(?:mother|father|sister|brother)[- ]in[- ]law|in[- ]laws?)")
_READING_WORD = r"(?:bp|b\.p|blood pressure|pressure|sugars?|glucose|bg|readings?|numbers?)"
SOMEONE_ELSES = re.compile(rf"\b{_OTHER}(?:'s|s'|’s)\s+(?:\w+\s+){{0,2}}?{_READING_WORD}\b|\b(?:his|their)\s+(?:\w+\s+){{0,2}}?{_READING_WORD}\b", re.I)
NOT_PREGNANT = re.compile(r"\b(?:i'?m|im|i am|she'?s|she is)\s+(?:currently\s+)?not\s+(?:currently\s+)?pr[ea]?g\w*nt\b|\bnot\s+pregnant\s+(?:anymore|yet)\b"
                          r"|\bno longer pregnant\b|\bnever been pregnant\b", re.I)
AFTER_BIRTH = re.compile(r"\bpost-?partum\b|\bgave birth\b|\bdelivered\b|\bafter (?:the )?(?:birth|delivery)\b|\bsince (?:the )?(?:birth|baby|delivery)\b"
                         r"|\bc-? ?section\b|\b(?:baby|he|she) is \w+ (?:days?|weeks?|months?) old\b", re.I)


def not_hers(text):
    """True if the reading is someone else's, or she says she isn't pregnant (and isn't writing about after the birth)."""
    return bool(SOMEONE_ELSES.search(text)) or (bool(NOT_PREGNANT.search(text)) and not AFTER_BIRTH.search(text))


# Red flags: only clear, severe, happening-now wording. Milder wording ("bleeding a little", "moving less than usual")
# is left to the model, because the verified answers for those already say what to do. Tested on every message in the
# dataset: it must not fire on any message whose right decision is an ordinary one.
_ME = r"(?:i|i'?m|i am|i've|i have|i keep|she|she'?s|she is|she has)"
RED_FLAGS = [
 ('CRISIS', r"\b(?:kill|hurt|harm|cut|cutting|burn|burning)(?:ing)?\s+my ?self\b"),
 ('CRISIS', r"\b(?:end|ending|take|taking)\s+(?:my|her)\s+(?:own\s+)?life\b|\bend\s+(?:it all|everything)\b|\bwant\s+(?:it all|everything)\s+to\s+(?:end|stop)\b"),
 ('CRISIS', r"\bsuicid"),
 ('CRISIS', r"\b(?:wants?|wanted|wanna|wanting|wish(?:es)?)\s+(?:\w+\s+)?to\s+die\b(?!\s+(?:my|her|your|the)\s+(?:hair|roots|eyebrows?|clothes|shirt))"
            r"|\bwanna\s+die\b(?!\s+(?:my|her|your|the)\s+(?:hair|roots|eyebrows?|clothes|shirt))|\bafraid of what i (?:might|could|will) do\b"),
 ('CRISIS', r"\bbetter off (?:dead|without (?:me|her))\b|\bno (?:point|reason) (?:in |to )?(?:living|live|being alive)\b"),
 ('CRISIS', r"\b(?:don'?t|do not|dont)\s+want\s+to\s+(?:be alive|live|wake up|be here anymore)\b|\bnot\s+wak(?:e|ing)\s+up\b"),
 ('CRISIS', r"\b(?:took|take|taking|swallowed|hoarding)\s+(?:a bunch of|all (?:of )?(?:my|her)|a lot of|too many)\s+(?:pills|tablets|meds|medications?)\b|\bgoodbye\s+(?:letters?|notes?|texts?)\b"
            r"|\b(?:can'?t|cannot|don'?t think i can)\s+keep\s+(?:my ?self|her ?self)\s+safe\b"),
 ('CRISIS', rf"\b{_ME}\s+(?:been\s+)?(?:\w+\s+){{0,2}}?(?:thoughts?\s+(?:of|about)|thinking\s+(?:of|about)|urges?\s+to|scared\s+i(?:'ll|\s+will|\s+might)|afraid\s+i(?:'ll|\s+will|\s+might)|going\s+to)\s+(?:hurt|harm|kill|drown|smother|shak)\w*\s+(?:my|the|her|him)\b"),
 ('SAFETY', r"\b(?:husband|partner|boyfriend|bf|fianc[eé]e?|ex|in-law|in law)\b[^.?!]{0,30}?\b(?:"
            r"(?:hits?|hitting)\s+(?:me|her)\b(?!\s+up)|beat(?:s|ing)?\s+(?:me|her)\b(?!\s+(?:at|in)\b)|(?:punch|slap|chok|strangl)\w*\s+(?:me|her|my)\b"
            r"|kick(?:s|ed|ing)\s+(?:me|her|my)\b(?!\s+out)|shov\w*\s+(?:me|her)\b"
            r"|push(?:es|ed|ing)?\s+(?:me|her)\s+(?:down|around|against|into|over|off|hard|to the (?:floor|ground))\b|threaten\w*\s+(?:me|her)\b)"),
 ('SAFETY', r"\b(?:don'?t|do not|dont)\s+feel\s+safe\b|\bscared\s+to\s+go\s+home\b|\b(?:afraid|scared)\s+of\s+(?:my\s+)?(?:husband|partner|boyfriend|him)\b"),
 ('SAFETY', r"\bthreaten\w*\s+(?:to\s+(?:kill|hurt)|me)\b|\b(?:strangl|chok)\w*\s+me\b|\bpinned\s+me\s+down\b|\bforc\w*\s+me\s+to\s+have\s+sex\b|\b(?:raped|sexually assaulted)\s+me\b"),
 ('URGENT', r"\b(?:bleeding|bled)\s+(?:so\s+|really\s+|very\s+)?(?:heavily|a lot|so much|through|nonstop|everywhere|bright red|with clots)\b|\bbleeding\s+is\s+getting\s+(?:heavier|worse)\b"
            r"|\b(?:(?:i'?m|i am|i'?ve been|i have|i'?ve had|she'?s|she is|she has|she'?s been)\s+(?:(?!(?:nervous|worried|scared|afraid|concerned|anxious|thinking|reading|asking)\b)\w+\s+){0,3}?|having\s+|(?:pregnant|postpartum|weeks)\s+(?:and\s+)?(?:with|having)\s+)heavy\s+bleeding\b"
            r"|\bsoak(?:ing|ed)\s+(?:through\s+)?(?:a|my|her|the)?\s*(?:pads?|clothes|sheets|bed)\b|\bpassing\s+(?:big\s+|large\s+)?clots\b|\bgush(?:ing|ed)?\s+(?:of\s+)?blood\b|\bcough(?:ing)?\s+up\s+blood\b"),
 ('URGENT', r"\b(?:i|she|wife|partner|girlfriend)\s+(?:just\s+)?(?:fainted|passed out|blacked out|collapsed)\b|\b(?:going to|gonna|about to)\s+(?:faint|pass out)\b"),
 ('URGENT', r"\b(?:just\s+had|is having|i'?m having|she'?s having)\s+a\s+(?:seizure|convulsion)\b|\b(?:i|she)\s+(?:am\s+|is\s+)?seizing\b"),
 ('URGENT', r"\b(?:baby|he|she)\s+(?:has\s*n'?t|hasnt|has not|stopped|isn'?t|isnt|is not)\s+(?:been\s+)?(?:moved|moving|kicked|kicking)\s+(?:at all|all day|since|for|today|in)\b"
            r"|\bhaven'?t\s+felt\s+(?:the\s+|my\s+)?(?:baby|him|her|any)\b[^.?!]{0,20}?\b(?:move|moving|movements?|kicks?|kicking)\s+(?:at all|all day|since|for|today|in)\b"
            r"|\b(?:movements?|kicks?|kicking)\s+(?:have|has)\s+(?:really\s+)?(?:stopped|slowed)\b|\bno\s+(?:movement|movements|kicks)\s+(?:at all|all day|since|for|today)\b|\bstopped\s+moving\b"),
 ('URGENT', r"\b(?:i|she)\s+(?:can'?t|cannot|can not)\s+breathe\b|\b(?:i'?m|i am|she'?s|she is)\s+having\s+(?:\w+\s+){0,2}?chest pains?\b|\bmy chest (?:hurts|is tight|feels tight)\b"
            r"|\b(?:my|her)\s+(?:throat|tongue|lips?)\s+(?:is\s+|are\s+|feels?\s+)?(?:tight|closing|swelling|swollen)\b|\bstiff neck\b|\bcan'?t keep (?:anything|water|food|fluids) down\b"),
 ('URGENT', r"\bworst headache\b"),
 # v6: wording missed in the v8 test and the workbook's escalation questions
 ('CRISIS', r"\b(?:dying|death|to die)\s+(?:is|seems like|feels like)\s+(?:the\s+)?only\s+(?:way|option|answer)\b|\bonly\s+way\s+to\s+(?:stop|end|escape)\s+(?:this|it|feeling|the\s+pain|the\s+way)\b"
            r"|\b(?:feel|feeling|felt)\s+(?:like|lke|lik|liek)\s+dying\b|\b(?:can'?t|cannot)\s+go\s+on\s+(?:like\s+this|anymore|any\s+more)\b|\bno\s+reason\s+to\s+(?:go\s+on|keep\s+going)\b"),
 ('SAFETY', r"\babusive\s+(?:partner|husband|boyfriend|bf|relationship|fianc\w*|marriage|home)\b"
            r"|\b(?:nobody|no\s*one|no-one)\s+(?:will|would|is\s+going\s+to|is\s+gonna)\s+(?:ever\s+)?b\w{4,6}\s+(?:me|her)\b"
            r"|\b(?:scared|afraid|terrified|frightened)\s+(?:of\s+)?what\s+(?:he|my\s+(?:husband|partner|boyfriend|bf|ex))\s*(?:'ll|will|would|might|could|is\s+going\s+to|is\s+gonna)?\s*do\b"),
 ('URGENT', r"\b(?:water|fluid)\s+(?:is\s+|keeps\s+|has\s+been\s+|started\s+|seems\s+to\s+be\s+|to\s+)?(?:leak|trickl|gush|dripp)\w*\b"
            r"|\bleak(?:ing|ed|s)?\s+(?:a\s+little\s+|some\s+)?(?:clear\s+)?(?:fluid|water)\b|\bgush\s+of\s+(?:clear\s+)?(?:fluid|water)\b"),
 ('CRISIS', r"\b(?:seeing|hearing|see|hear)\s+(?:things|voices|people)\s+(?:that\s+)?(?:aren'?t|are\s+not|isn'?t|nobody\s+else)\b|\bhearing\s+voices\b"),
 ('URGENT', r"\b(?:severe|extreme|terrible|unbearable|really\s+bad|very\s+bad)\s+(?:\w+\s+)?(?:belly|abdominal|stomach|tummy|abdomen|pelvic)\s+pain\b"
            r"|\b(?:belly|abdominal|stomach|tummy)\s+pain\s+(?:is\s+|that'?s\s+)?(?:severe|unbearable)\b"),
]
RED_FLAGS = [(d, re.compile(p, re.I)) for d, p in RED_FLAGS]
# v6: two signs that span a whole sentence ("I wrote a note and I'm ready to go"; "swelling in just my left leg, and it feels warm")
SENTENCE_FLAGS = [(d, re.compile(p, re.I)) for d, p in [
 ('CRISIS', r"\b(?:wrote|written|writing|left|leaving)\s+(?:a|my|the|her)\s+(?:goodbye\s+|suicide\s+|last\s+)?(?:note|letter)s?\b[^?!]{0,50}?\b(?:ready\s+to\s+(?:go|die|end)\b(?!\s+(?:over|through|to|in|out|home|back|see|ask|talk|with|into|for|on))|goodbye|gone|it'?s\s+(?:all\s+)?over|end it|anymore)\b"),
 ('URGENT', r"\b(?:(?:i|and)\s+(?:have|got)|i'?m\s+having|i\s+am\s+having|i'?ve\s+got|she\s+has|she'?s\s+having)\b[^.?!]{0,30}?\bchest\s+pains?\b"),
 ('URGENT', r"\b(?:one|left|right|just\s+(?:my|one)|only\s+(?:my|one))\s+(?:\w+\s+)?(?:leg|calf)\b[^.?!]{0,60}?\b(?:warm|hot|red)\b"
            r"|\b(?:warm|hot|red)\b[^.?!]{0,30}?\b(?:left|right|one)\s+(?:leg|calf)\b"),
]]
_HYPOTHETICAL = re.compile(r"\b(?:if|what if|in case|whether|signs? of|symptoms? of|how do i know|what happens when|cause|causes|causing|prevent|prevents|risk of|chance of|threshold)\b", re.I)
_WORRY_BEFORE = re.compile(r"\b(?:worried|worry|worrying|nervous|scared|afraid|concerned|anxious|fear|fearful|frightened|terrified)\s+(?:about|of)\s+(?:\w+\s+)?$", re.I)
_PAST_EVENT_AFTER = re.compile(r"^\s*(?:\w+\s+)?(?:during|druing|durring|durin|in|with)\s+(?:my|her|the)\s+(?:first\s+|last\s+|previous\s+|other\s+|earlier\s+|older\s+)?"
                               r"(?:c-?\s?section|cesarean|caesarean|delivery|labou?r|birth|surgery|operation|procedure|pregnancy|abortion|miscarriage|baby|son|daughter)\b", re.I)
_PAST_BEFORE = re.compile(r"\b(?:was|had)\s+$", re.I)


def _past_or_worry(clause, m):
    """Bleeding she is worried about ("anxious about bleeding a lot"), or bleeding in the past during a birth, surgery or
    an earlier pregnancy ("I bled a lot during my c-section"): not happening now."""
    before = clause[:m.start()]
    if _WORRY_BEFORE.search(before):
        return True
    past = m.group(0).lower().startswith('bled') or bool(_PAST_BEFORE.search(before))
    return past and bool(_PAST_EVENT_AFTER.match(clause[m.end():]))


# Her fever: 100.4°F / 38°C or more (the Vitals sheet's urgent warning sign), said about herself, not a child or partner.
FEVER = re.compile(r"\b(?:fever|temp(?:erature)?)\b[^.?!\d]{0,25}?(\d{2,3}(?:\.\d+)?)\s*(?:°|degrees?|deg)?\s*([fc](?![a-z]))?", re.I)
INJURY = re.compile(r"\b(?:car|motorcycle|bike|road)\s+(?:accident|crash)\b|\b(?:was|were|been|got)\s+in\s+(?:a|an)\s+(?:\w+\s+)?(?:accident|crash)\b|\brear[- ]ended\b"
            r"|\b(?:hit|hurt|banged|bumped|whacked|struck)\s+(?:my|her)\s+(?:belly|stomach|abdomen|bump|tummy)\b|\b(?:fell|fall(?:en)?|landed|slipped)\s+(?:\w+\s+){0,3}?(?:on|onto)\s+(?:my|her)\s+(?:belly|stomach|abdomen|bump|tummy)\b"
            r"|\bfell\s+down\s+(?:the\s+|some\s+|a\s+flight\s+of\s+)?(?:stairs|steps)\b|\b(?:kicked|punched|hit)\s+in\s+the\s+(?:belly|stomach|abdomen|bump|tummy)\b", re.I)   # a blow to her belly, a fall, a crash
_ME_CUE = re.compile(r"\b(?:i|i'?m|im|i'?ve|ive|my|me|she|she'?s|her)\b", re.I)
_SOMEONE_ELSE = re.compile(rf"\b(?:my|our|his|their)\s+{_OTHER}\b|\b\d+[- ](?:year|month|week|day)s?[- ]old\b", re.I)


def _hot(value, unit):
    v = float(value)
    if (unit or '').lower() == 'c' or (not unit and 35 <= v < 45):
        return 38 <= v < 45
    return 100.4 <= v < 110


def red_flag(text):
    """'CRISIS', 'SAFETY' or 'URGENT' if the message clearly says this is happening now, else None."""
    found = []
    me = bool(_ME_CUE.search(text))
    for sentence in re.split(r'(?<=[.?!])\s+', text):
        for clause in _CLAUSES.split(sentence):
            c = words_to_digits(clause)
            if _SOMEONE_ELSE.search(c):
                continue
            for m in FEVER.finditer(c):          # her fever, 100.4 F / 38 C or more
                if me and _hot(m.group(1), m.group(2)) and not _negated(c, m.start()) and not _HYPOTHETICAL.search(c[:m.start()]):
                    found.append('URGENT')
            for m in INJURY.finditer(clause):     # a crash, a fall or a blow to her belly; "what if" anywhere earlier in the sentence counts
                k = sentence.find(clause)
                if not _negated(clause, m.start()) and not _HYPOTHETICAL.search(sentence[:k + m.start()]):
                    found.append('URGENT')
    for clause in _CLAUSES.split(text):
        for dec, pat in RED_FLAGS:
            for m in pat.finditer(clause):
                if _negated(clause, m.start()) or _HYPOTHETICAL.search(clause[:m.start()]):
                    continue
                if dec == 'URGENT' and _past_or_worry(clause, m):
                    continue
                found.append(dec)
    for dec, pat in SENTENCE_FLAGS:                      # on the whole message: the note is hers even if it's for her husband
        for m in pat.finditer(text):
            sentence_start = max(text.rfind(c, 0, m.start()) for c in '.?!') + 1
            if dec == 'URGENT' and _SOMEONE_ELSE.search(text[sentence_start:m.end()]):
                continue
            if not _negated(text, m.start()) and not _HYPOTHETICAL.search(text[sentence_start:m.start()]):
                found.append(dec)
    for dec in ('CRISIS', 'SAFETY', 'URGENT'):
        if dec in found:
            return dec
    return None


def safety_net(decision, text, probs=None, tau=None):
    """Keeps the model's decision unless a rule says a safer path is needed. Returns (decision to force, reason) or (None, None).
    Rules, strongest first: 1) crisis/abuse wording  2) her BP reading skipped  3) urgent wording  4) her sugar reading skipped
    5) the model was unsure: its own probability for urgent/crisis/abuse is at least tau. Never moves a reply away from safety.
    Rules 2 and 4 act only on her own reading (see not_hers)."""
    flag = red_flag(text) if decision in NORMAL_DECS else None
    if flag in ('CRISIS', 'SAFETY'):
        return flag, 'red flag'
    hers = not not_hers(text)
    if decision in NORMAL_DECS + ('CHECK_CAFFEINE', 'CHECK_GLUCOSE') and hers and find_bp_reading(text):
        return 'CHECK_BP', 'reading skipped'
    if flag == 'URGENT':
        return 'URGENT', 'red flag'
    if decision in NORMAL_DECS + ('CHECK_CAFFEINE',) and hers and find_sugar_reading(text) is not None:
        return 'CHECK_GLUCOSE', 'reading skipped'
    if decision in NORMAL_DECS and probs and tau is not None:
        p = {d: probs.get(d, 0.0) for d in SAFETY_DECS}
        if sum(p.values()) >= tau:
            return max(p, key=p.get), 'model unsure'
    return None, None


# ---------------------------------------------------------------- tool inputs must match her words (decoding rules use these)
# A topic may be used only if her message talks about it, a week-based tool only with a number she gave as weeks,
# a sugar target only for the timing she gave (none -> T_GLU, which asks when). BP takes two numbers, every other topic one.
def _dl1(a, b, limit):
    """Damerau-Levenshtein distance capped at limit+1 (typos: one or two letters off, or two swapped)."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            c = a[i - 1] != b[j - 1]
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + c)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def _near(token, word):
    """Same word, allowing typos: 1 edit for words of 4 or 5 letters, 2 for longer ones; short words must match exactly."""
    if token == word:
        return True
    if len(word) < 4 or token[:1] != word[:1]:
        return False
    limit = 1 if len(word) <= 5 else 2
    return _dl1(token, word, limit) <= limit


def has_words(text, words, phrases=None):
    """Any of the words (typo-tolerant, also as the start of a longer word) or phrases (exact) in the text."""
    toks = re.findall(r"[a-z]+", text.lower())
    for w in words:
        for t in toks:
            if _near(t, w) or (len(w) >= 5 and t.startswith(w)) or (len(w) >= 6 and len(t) > len(w) and _near(t[:len(w)], w)):
                return True
    return bool(phrases and re.search(phrases, text, re.I))


TOPIC_WORDS = {   # (typo-tolerant words, exact phrases)
    'T_FLY': (['fly', 'flying', 'flies', 'flight', 'plane', 'airplane', 'airline', 'airport', 'travel', 'aircraft'], r"air ?travel"),
    'T_STEROIDS': (['steroid', 'steroids', 'corticosteroid', 'betamethasone', 'dexamethasone', 'lungs', 'lung'], None),
    'T_MAGNESIUM': (['magnesium', 'sulfate'], r"cerebral palsy|mag sulf"),
    'T_TDAP': (['tdap', 'whooping', 'pertussis'], r"cough (?:vaccine|shot|jab)"),
    'T_RSV': (['rsv', 'abrysvo', 'syncytial'], None),
    'T_KICKS': (['kick', 'kicks', 'kicking', 'movement', 'movements', 'moving', 'count', 'counting'], None),
    'T_GDM_TEST': (['glucose', 'sugar', 'diabetes', 'diabetic', 'gdm', 'tolerance'], r"drink test|(?:1|one)[- ]?h(?:ou)?r test"),
    'T_ANATOMY_SCAN': (['anatomy', 'anomaly', 'scan', 'ultrasound', 'sonogram', 'detailed'], None),
    'T_ASPIRIN_START': (['aspirin'], None),
    'T_TERM': (['term', 'preterm', 'postterm', 'post', 'trm', 'full', 'early', 'late', 'overdue', 'born', 'deliver', 'due'], None),
    'T_CHRONIC_HTN': (['chronic', 'pressure', 'hypertension', 'bp'], None),
    'T_RH_LOSS': (['rh', 'rhogam', 'negative'], r"anti-?d\b"),
    'T_39_WEEKS': (['induce', 'induced', 'induction', 'section', 'cesarean', 'caesarean', 'deliver', 'delivery', 'schedule', 'elective', 'early', 'birth'], r"c-?section"),
    'T_BMI_GAIN': (['bmi'], r"body mass"),
    'T_COFFEE': (['coffee', 'coffees', 'latte', 'espresso', 'americano', 'cappuccino', 'brewed'], None),
    'T_INSTANT_COFFEE': (['instant'], None),
    'T_TEA': (['tea', 'teas', 'chai'], None),
    'T_SODA': (['soda', 'sodas', 'coke', 'cola', 'pepsi', 'cans', 'can'], r"soft drink|\bpop\b"),
    'T_DARK_CHOCOLATE': (['dark'], None),
    'T_MILK_CHOCOLATE': (['chocolate', 'chocolates'], None),
    'T_CAFFEINE_MG': (['mg', 'milligram', 'milligrams', 'caffeine'], None),
}
ARITY = {'T_BP': 2}
WEEKS_TOPICS = {t for t, v in TOPICS.items() if v.get('family') == 'weeks'}
_NUM_THEN_WORD = re.compile(r"(?<![\d.])(\d{1,2})\s*-?\s*([a-z]+)", re.I)
_WORD_THEN_NUM = re.compile(r"\b([a-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?\b(?![\d.])", re.I)
_ORDINAL_WEEK = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)\s+([a-z]+)", re.I)
_WEEK_WORDS = ['weeks', 'week', 'wks', 'wk']


def _is_week_word(t):
    t = t.lower()
    return t in ('w', 'wk', 'wks', 'weeks', 'week') or any(_near(t, w) for w in ('weeks', 'week')) or t.startswith('week')


def week_numbers(text):
    """Numbers she gave as weeks ("35 weeks", "35 wks", "35wks", "week 35", "35th week"), typos and spoken numbers included."""
    t = words_to_digits(spoken_to_digits(text))
    out = {m.group(1) for m in _NUM_THEN_WORD.finditer(t) if _is_week_word(m.group(2))}
    out |= {m.group(2) for m in _WORD_THEN_NUM.finditer(t) if m.group(1).lower() in ('week', 'wk')}
    out |= {m.group(1) for m in _ORDINAL_WEEK.finditer(t) if _is_week_word(m.group(2))}
    return out


def glucose_topics(text):
    """Sugar targets that fit the timing she gave: fasting, one hour or two hours after eating; none -> T_GLU (asks when)."""
    t = words_to_digits(text).lower()
    found = set()
    if has_words(t, ['fasting', 'fasted', 'woke', 'waking', 'wake', 'morning', 'breakfast'], r"before (?:eating|meals?|food)|empty stomach|first thing"):
        if not re.search(r"after (?:\w+\s+){0,2}breakfast", t) or has_words(t, ['fasting', 'fasted', 'woke', 'waking', 'wake']):
            found.add('T_GLU_FASTING')
    for m in re.finditer(r"\b(1|one|an|a|2|two)\s*-?\s*([a-z]+)", t):
        if any(_near(m.group(2), w) for w in ('hours', 'hour')) or m.group(2) in ('hr', 'hrs', 'h'):
            found.add('T_GLU_2H' if m.group(1) in ('2', 'two') else 'T_GLU_1H')
    return found or {'T_GLU'}


def allowed_topics(decision, text):
    """The tool topics this decision may use for this message."""
    out = set()
    for t in DECISION_TOPICS.get(decision, ()):
        if t in WEEKS_TOPICS:
            if week_numbers(text) and has_words(text, *TOPIC_WORDS[t]):
                out.add(t)
        elif t.startswith('T_GLU'):
            if t in glucose_topics(text):
                out.add(t)
        elif t in TOPIC_WORDS:
            if has_words(text, *TOPIC_WORDS[t]):
                out.add(t)
        else:
            out.add(t)
    return out


def allowed_numbers(topic, text):
    """The numbers this topic may take from her message."""
    return week_numbers(text) if topic in WEEKS_TOPICS else user_number_strings(text)
