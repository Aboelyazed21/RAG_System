# Before and after: the same questions, with the model off and on

Both runs use the same code and the same record (`web/record.json`, with the graduation case given
`credits_passed = 140`, `cgpa = 2.5`, `semesters_completed = 8`, `field_training_done = true`).
"Before" is `CSC4103_LLM=0`: the engine's own templates answer. "After" is `CSC4103_LLM=1` with
`gemini-3.5-flash-lite`, run live on 17 December 2026.

Read the pairs this way: the wording changes, the verdict does not, the numbered sources do not, and
the WHY trace does not. Every "after" answer below reports `sources identical: yes` and
`WHY trace identical: yes`, which is the check that matters: the model rewrote prose, not evidence.

## 1. A blocked prerequisite, Arabic

**Question:** ينفع أسجل AIN4102؟

**Engine:** intent `prereq`, verdict `blocked`

### Before (templates, no model)

```
مش أقدر أقول أيوه لكده. المتطلبات السابقة المباشرة لـAIN4102 أساسيات التعامل الإدراكي مع الروبوت:
- AIN3102 تعلم الآلة (1) (مسجل، ص.26)
- AIN3104 أساسيات الروبوت (مسجل، ص.26)

AIN4102 مش ينفع يتسجل: AIN3102, AIN3104 لسه متعدّاش.
```

### After (Gemini writes the three prose slots)

```
مش أقدر أقول أيوه لكده. مش هتقدر تسجل مقرر AIN4102 خالص دلوقتي عشان المتطلبات السابقة المباشرة ليه مش مخلصة. المقررات المطلوبة هي AIN3102 تعلم الآلة (1) وAIN3104 أساسيات الروبوت، وAIN4102 مش ينفع يتسجل عشان AIN3102 وAIN3104 لسه متعدّاش حسب المادة 9(5) صفحة 8، ومكتوب في خريطة المقررات صفحة 26 إنهم متطلبات أساسية.
```

**What this means for you:** القرار ده معناه إن النظام قافل قدامك تسجيل المقرر ده لحد ما تخلص المواد المعتمدة كمتطلب سابق ليه.

**What to do next:**

```
- سجّل المتطلب السابق الناقص الأول، عدّيه، وبعدها سجّل المقرر ده في فصل لاحق.
```

- badge: `gemini/gemini-3.5-flash-lite, guardrail passed`
- verdict: `blocked` before, `blocked` after
- sources identical: yes
- WHY trace identical: yes (13 lines)
- numbered sources, unchanged:

  1. `p.8, Article 9(5)`
  2. `p.26, course AIN3102`
  3. `p.26, course AIN3104`

---

## 2. A graduation-requirement question, Arabic

**Question:** إيه شروط التخرج؟

**Engine:** intent `graduation`, verdict `answer`

### Before (templates, no model)

```
الطالب في المستوى 4 (Senior) لأن عدد الساعات المعتمدة اللي عدّاها 140 ساعة.

الساعات اللي عدّيتها (140) وصلت لـ68 المطلوبة للتدريب الميداني.

كل شروط التخرج في المادة ١٧ متحققة.
```

### After (Gemini writes the three prose slots)

```
أنت استوفيت كل شروط التخرج في المادة ١٧ وبقيت في المستوى 4 (Senior) لأنك عدّيت 140 ساعة معتمدة.
```

**What this means for you:** الساعات اللي عدّيتها (140) وصلت للحد المطلوب (68) للتدريب الميداني وكل شروط التخرج متحققة.

**What to do next:**

```
- مفيش حاجة تتصلح من ناحية القواعد. راجع الفحص تاني لما الـCGPA أو الساعات المتعدّية تتغير.
```

- badge: `gemini/gemini-3.5-flash-lite, guardrail passed`
- verdict: `answer` before, `answer` after
- sources identical: yes
- WHY trace identical: yes (22 lines)
- numbered sources, unchanged:

  1. `p.10, Article 12 - Student level by passed credit hours: Freshman, Sophomore, Junior, Senior`
  2. `p.10, Article 13(3)`
  3. `p.16, Article 17 - Graduation requirements for the bachelor degree`

---

## 3. The same blocked prerequisite, English

**Question:** Can I register for AIN4102?

**Engine:** intent `prereq`, verdict `blocked`

### Before (templates, no model)

```
I cannot say yes to this. The direct prerequisites of AIN4102 Fundamental of Cognitive Interaction with Robots are:
- AIN3102 Machine Learning (1) (documented, p.26)
- AIN3104 Fundamentals of Robotics (documented, p.26)

AIN4102 cannot be registered: AIN3102, AIN3104 are not passed.
```

### After (Gemini writes the three prose slots)

```
I cannot say yes to this. The direct prerequisites of AIN4102 Fundamental of Cognitive Interaction with Robots are AIN3102 Machine Learning (1) and AIN3104 Fundamentals of Robotics, as documented on p.26. AIN4102 cannot be registered because AIN3102 and AIN3104 are not passed, per p.8, Article 9 and Article 9(5).
```

**What this means for you:** This blocks your registration request for AIN4102 since those required prerequisite courses have not been successfully passed yet.

**What to do next:**

```
- Register the missing prerequisite first, pass it, then register this course in a later semester.
```

- badge: `gemini/gemini-3.5-flash-lite, guardrail passed`
- verdict: `blocked` before, `blocked` after
- sources identical: yes
- WHY trace identical: yes (13 lines)
- numbered sources, unchanged:

  1. `p.8, Article 9 - Course registration rules: prerequisites must be passed first`
  2. `p.8, Article 9(5)`
  3. `p.26, course AIN3102`
  4. `p.26, course AIN3104`

---

## 4. A credit-load question, English

**Question:** How many credit hours can I register for with a CGPA of 2.40?

**Engine:** intent `load`, verdict `answer`

### Before (templates, no model)

```
CGPA 2.40 is at or above 2.00: no warning, no probation.

18 registered hours are within the cap of 18.

18 registered hours meet the minimum of 9.
```

### After (Gemini writes the three prose slots)

```
You are allowed to register for 18 credit hours because your CGPA of 2.40 is at or above 2.00, meaning you have no warning and no probation, and 18 registered hours are within the cap of 18 while also meeting the minimum of 9 according to p.8, Article 8 and p.14, Article 16(5).
```

**What this means for you:** Your current academic standing allows you to maintain your registered load for the regular semester without facing credit restrictions or probation measures.

**What to do next:**

```
- Nothing to fix on the rule side. Re-run the check when your CGPA or passed hours change.
```

- badge: `gemini/gemini-3.5-flash-lite, guardrail passed`
- verdict: `answer` before, `answer` after
- sources identical: yes
- WHY trace identical: yes (18 lines)
- numbered sources, unchanged:

  1. `p.14, Article 16(5) - Academic warning and probation: load capped at 12 credit hours`
  2. `p.8, Article 8 - Credit load: minimum and maximum hours per semester`
  3. `p.8, Article 9 - Course registration rules: prerequisites must be passed first`
  4. `p.8, Article 8(1)`

---

## 5. An attendance question, Arabic

**Question:** كم نسبة الحضور المطلوبة؟

**Engine:** intent `attendance`, verdict `answer`

### Before (templates, no model)

```
الحضور 92٪ بيغطي المطلوب (75٪).
```

### After (Gemini writes the three prose slots)

```
نسبة الحضور المطلوبة هي 75 بالمية من ساعات التدريس عشان تقدر تدخل امتحان نهاية الفصل حسب المادة (11). وحضورك اللي وصل 92 بالمية بيغطي النسبة المطلوبة دي.
```

**What this means for you:** ده معناه إن موقفك تمام ومفيش أي مشكلة تخص الحضور بالنسبة لامتحان نهاية الفصل.

**What to do next:**

```
- مفيش حاجة تتصلح من ناحية القواعد. راجع الفحص تاني لما الـCGPA أو الساعات المتعدّية تتغير.
```

- badge: `gemini/gemini-3.5-flash-lite, guardrail passed`
- verdict: `answer` before, `answer` after
- sources identical: yes
- WHY trace identical: yes (11 lines)
- numbered sources, unchanged:

  1. `p.9, Article 11 - Attendance: 75 per cent of teaching hours to sit the final exam`
  2. `p.9 - Regulation page 9`
  3. `p.9, Article 10 - Add, drop and withdrawal deadlines`
  4. `p.9, Article 11(1)`

---

## 6. A question the regulation does not answer

**Question:** إيه أسعار الكافيتريا؟

**Engine:** intent `general`, verdict `unknown`

### Before (templates, no model)

```
مش عارف. مفيش نص في اللائحة اللي عندي ولا قاعدة أقدر أطبقها تجاوب على السؤال ده. مش هخمّن: اسأل منسق البرنامج أو راجع اللائحة.
```

### After (Gemini writes the three prose slots)

```
مش عارف. مفيش نص في اللائحة اللي عندي ولا قاعدة أقدر أطبقها تجاوب على السؤال ده. مش هخمّن: اسأل منسق البرنامج أو راجع اللائحة.
```

**What this means for you:** مفيش قاعدة انطبقت ولا نص اتطابق، فمفيش حاجة أشرحها.

**What to do next:**

```
- اسأل منسق البرنامج، أو ضيف النص في data/ لو موجود.
```

- badge: `no answer to phrase: the engine refused (verdict unknown)`
- verdict: `unknown` before, `unknown` after
- sources identical: yes
- WHY trace identical: yes (1 lines)
- numbered sources, unchanged:


---

## What these runs do not show

- The phrasing is a language model's: the same question can come back worded differently, and a
  reply that fails a check falls back to the template. Both are by design, and the badge says which
  happened.
- The model sometimes repeats a citation it read in the brief ("per p.8, Article 9 and Article
  9(5)"). It is grounded, so it passes the checks; the Sources panel is still the citation list that
  counts.
- Case 6 is the refusal: the engine's sentence is printed as it is, because a refusal is never sent
  to the model.
