# RUN — تشغيل محلي

كل حاجة أوفلاين. مفيش نت، مفيش حساب، مفيش API key.

## مرة واحدة

```bash
cd csc4103_rag
python3 -m venv .venv
.venv/bin/pip install -r web/requirements.txt
```

## كل مرة

```bash
.venv/bin/python -m web.server
```

افتح <http://127.0.0.1:8000>.

على ويندوز: `.venv\Scripts\python -m web.server`.

## اللي محتاج تعرفه

- بياخد حوالي ٣ ثواني يجهّز فهرس BM25 (١٧٥ مقتطف) ومحرك القواعد (١٢ قاعدة) قبل ما يفتح البورت.
- بيشتغل على ١٢٧.٠.٠.١:٨٠٠٠ افتراضيًا. تقدر تغيّر: `PORT=9000 python -m web.server`.
  لو عايزه متاح على الشبكة المحلية: `HOST=0.0.0.0 python -m web.server` (ومحدش بره شبكتك يوصله).
- الـStreamlit القديم لسه شغّال زي ما هو: `.venv/bin/streamlit run app/streamlit_app.py`.
  الاتنين بيقروا نفس `data/` ومش بيتعارضوا.
- السجل اللي في الشريط تجريبي (`web/record.json`)، والواجهة بتقول ده.
- أول ما تحمّل الصفحة بيتعمل كاش لصور صفحات اللائحة في `/tmp/csc4103-web-cache`
  (أول فتحة لأي مادة بتاخد لحظة، بعدها فورية).

## لو حصلت مشكلة

| الأعراض | السبب والحل |
| --- | --- |
| `Address already in use` | فيه نسخة شغّالة: `pkill -f "web.server"` أو غيّر البورت |
| الصفحة بتفتح بيضاء | افتح `/api/health` — لو رجّع JSON المشكلة في الـJS (اعمل refresh قوي) |
| `ModuleNotFoundError: fastapi` | الـvenv مش مفعّل، أو اتعمل install من `requirements.txt` بتاع المشروع مش `web/requirements.txt` |
| صور المواد مش ظاهرة | `pymupdf` مش متثبت، أو `data/BUA-AIDM-regulation-2023.pdf` مش موجود |
