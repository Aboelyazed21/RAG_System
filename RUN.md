# RUN — تشغيل المشروع على جهاز جديد

الواجهة (web) والمستشار القديم (Streamlit) شغّالين على نفس الباكدج. كل حاجة أوفلاين:
مفيش نت، مفيش حساب، مفيش مفتاح API.

## ١) الواجهة الجديدة (المطلوبة)

```bash
cd csc4103_rag
python3 -m venv .venv
.venv/bin/pip install -r web/requirements.txt
.venv/bin/python -m web.server
```

افتح <http://127.0.0.1:8000>

- ويندوز: `.venv\Scripts\python -m web.server`
- بياخد ~٣ ثواني يجهّز فهرس BM25 (١٧٧ مقتطف) ومحرك القواعد (١٥ قاعدة) قبل ما يفتح البورت.
- بورت تاني: `PORT=9000 .venv/bin/python -m web.server`
- متاح على الشبكة المحلية: `HOST=0.0.0.0 .venv/bin/python -m web.server`

## ٢) تطبيق Streamlit القديم (زي ما هو)

```bash
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app/streamlit_app.py
```

الاتنين بيقروا نفس `data/` ومش بيتعارضوا.

## ٣) الشاشات

| المسار | إيه فيه |
| --- | --- |
| `#/chat` | المحادثة: سؤال → حكم + إجابة + مصادر مرقّمة + «ليه؟»، والدوك على الشمال بيفتح المادة المستشهد بيها |
| `#/why/{id}` | تتبّع القرار: القاعدة المانعة بمقدماتها ومصادرها، جدول الـ١٥ قاعدة، المصادر، وتتبّع المحرك الخام |
| `#/graph` | خريطة المقررات (١٠٤ مقرر، ٨٢ علاقة): اضغط مقرر يظهر متطلباته واللي بيفتحه وسلسلته |
| `#/regulation` | مواد اللائحة مع صورة كل مادة من ملف الـPDF |

## ٣.٥) أسئلة «لو»: الطالب بيقول أرقامه في السؤال

السؤال نفسه يقدر يحدد بيانات الطالب بدل السجل التجريبي، عربي أو إنجليزي:

```bash
python3 -m csc4103 ask "معدلي 3.0، إيه تقديري؟" --lang ar
python3 -m csc4103 ask "My GPA is 2.0. What is my classification?"
python3 -m csc4103 ask "I passed CSB2104 and AIN3102. Can I register for AIN4102?"
python3 -m csc4103 ask "my GPA is 4.7, what is my classification?"
```

- بيفهم: الـCGPA أو معدل الفصل، الساعات المتعدّية، المستوى، الفصل، الساعات المسجلة، الحضور،
  عدد الفصول، الإنذارات، المقررات اللي عدّاها أو رسب فيها، وتقدير مقرر (A+ … F).
- الأرقام العربي (٣٫٠) بتتقرأ عادي، والفاصلة العشرية العربي كمان.
- أي رقم في السؤال بيغلب السجل في الإجابة دي بس، والإجابة بتطبع تحت «القيم اللي اتستخدمت» كل قيمة
  وجاية منين: «من سؤالك» أو «من السجل التجريبي»، ولو السؤال غيّر قيمة في السجل بتظهر القيمتين
  («السجل بيقول 2.40»). نفس المصدر مكتوب على كل مقدمة في «ليه؟».
- رقم بره مقياس اللائحة (CGPA أكبر من 4.00، ساعات أكتر من 136، مستوى غير 1-4، حضور أكتر من 100٪)
  الإجابة بتبقى `invalid` وبتقول الرقم والمدى والمادة، ومفيش أي قاعدة بتشتغل عليه.
- رقم ناقص: الإجابة بتبقى `clarify` بسؤال واحد قصير (ومعاه المادة اللي محتاجاه)، مش تخمين.
- التحليلات الخمسة كاملة (الحكم + الأرقام + الخطة + التتبّع) في `docs/analysis-samples.md`،
  وأمثلة الـwhat-if الأربعة في `docs/what-if-samples.md`، ويتولدوا بالأمر:

```bash
python3 -m csc4103 samples > docs/analysis-samples.md
python3 -m csc4103 samples --part whatif > docs/what-if-samples.md
```

## ٤) حاجات لازم تعرفها

- السجل اللي في الشريط **تجريبي** (`web/record.json`)، لأن بيانات الطالب مش موجودة في
  ملفات المشروع، والواجهة بتقول ده. لتغييره: عدّل الملف أو ابعت `record` في body الـ`/api/ask`.
- الـLLM مقفول افتراضيًا (`CSC4103_LLM` مش ١) فالنص بيتكتب بقوالب المحرك، وده مكتوب
  صريح في «مسار الشرح» في كل إجابة.
- الإجابات اللي حكمها `invalid` أو `clarify` مبتتبعتش للموديل أصلًا: رفض قيمة أو سؤال مش نص
  يتصاغ، فبتتطبع زي ما المحرك كتبها.
- أول فتحة لأي مادة بتقصّ صورتها من الـPDF وتخزّنها في `/tmp/csc4103-web-cache`، بعدها فورية.
- مفيش أي سر في المشروع: لا توكنز ولا مفاتيح ولا حسابات.

## ٥) لو حصلت مشكلة

| الأعراض | الحل |
| --- | --- |
| `Address already in use` | فيه نسخة شغّالة: `pkill -f "web.server"` أو غيّر البورت |
| `ModuleNotFoundError: fastapi` | الـvenv مش مفعّل، أو اتعمل install من `requirements.txt` مش `web/requirements.txt` |
| الصفحة بتفتح بيضاء | افتح `/api/health` — لو رجّع JSON فالمشكلة في المتصفح (refresh قوي) |
| صور المواد مش ظاهرة | `pymupdf` مش متثبت، أو `data/BUA-AIDM-regulation-2023.pdf` ناقص |
| سؤال فيه أرقام بيتجاهلها ويجاوب من السجل | الرقم مش بالصيغة اللي المحلل بيفهمها؛ اكتبها زي «معدلي 3.0» أو «my GPA is 3.0»، أو شوف `csc4103/stated.py` |
| الإجابة `invalid` وانت شايف الرقم صح | الرقم بره مقياس اللائحة نفسها (مثلًا CGPA 4.5)؛ المادة اللي حددت المدى مكتوبة في الإجابة |

## ٦) فحص سريع إن كل حاجة سليمة

```bash
curl -s http://127.0.0.1:8000/api/health
# {"ok":true,"chunks":177,"rules":15}

curl -s -X POST http://127.0.0.1:8000/api/ask \
  -H 'content-type: application/json' \
  -d '{"question":"ينفع أسجل AIN4102؟"}'
# verdict: "blocked" · أول مصدر: "p.8, Article 9(5)"
```

## Optional LLM phrasing (Gemini)

Off by default. The offline engine works with no key and no network, and every answer still carries
its verdict, its numbered citations and its WHY trace.

    Put these two lines in the file `.env` in the project folder (no export needed, works on Windows):

    CSC4103_LLM=1
    GEMINI_API_KEY=...        # .env is gitignored; never commit or share it

Start on Windows: double-click start.bat, or run `python main.py` in the folder, then open http://127.0.0.1:8000.

    # optional: export CSC4103_LLM_MODEL=gemini-3.5-flash-lite

**What the model does now.** It rewrites three pieces of prose for each answer - the answer itself,
what it means for the student, and what to do next - in natural Arabic or English, and it writes
them into the answer the interface prints. The verdict, the numbered sources and the WHY trace are
not sent for rewriting: they are printed by the engine, exactly as they are with the model off.

**How the answer stays honest.** The model gets a grounded brief (the question, the verdict label,
the engine's own sentences, the rules that fired with their pages, the retrieved passages) and must
reply in JSON that echoes the verdict label. Three checks run before anything is shown: the label
must match the engine's, every number, code, page and article must already be in the brief, and the
prose must not claim the opposite of the verdict. A refusal is never sent to the model at all.

**When it falls back.** No key, a timeout, a rate limit, a reply that is not JSON, a wrong label, an
invented number or a contradiction: the template answer is used and the badge under the answer says
which check failed. Nothing in the app depends on the call succeeding.

**Resilience.** On a rate limit (429) or server error (5xx) the app retries after 1s, 2s, 4s, then
answers from the offline path. Extra keys can be added to .env as GEMINI_API_KEY_2, GEMINI_API_KEY_3;
a rate-limited key rests for 5 minutes while the next one is used. Verified phrasings are cached in
`.cache/llm_answers.json`, so a repeated question makes no API call (delete the file to reset;
`CSC4103_LLM_CACHE=0` turns the cache off).

**Where to look when a sample looks wrong.**

| symptom | what happened | what to do |
| --- | --- | --- |
| badge says `templates` and the note mentions a number or a code | the model invented something and was rejected | that is the guardrail working; ask again or trust the template |
| badge says `templates`, note mentions `changed the verdict` | the model argued with the engine | the engine's answer is the one shown |
| badge says `templates`, note mentions `call failed` | network, key or rate limit | check `.env`, then the key quota |
| the prose repeats a citation like "p.8, Article 9(5)" | the model copied the brief | cosmetic; the Sources panel is the citation list that counts |
| an old answer comes back after you changed the prompt | the phrasing is cached | delete `.cache/llm_answers.json` |

`python tests/test_all.py` runs the whole suite offline with a stub client and checks each of those
paths, so the behaviour is testable without a key.
