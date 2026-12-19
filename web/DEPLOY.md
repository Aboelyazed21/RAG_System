# DEPLOY — لينك ثابت

اللينك المؤقت (cloudflared) بيموت مع المكنة اللي شغّالة عليها، وده مش مناسب لعرض أو مناقشة.
ده المسار للينك ثابت. الحاجة الوحيدة اللي محتاجها من صاحب المشروع: **حساب** (مجاني).

## ١) Hugging Face Spaces — مجاني، أسهل حاجة

المطلوب منه: حساب على <https://huggingface.co> + توكن كتابة من
Settings → Access Tokens (نوع `write`).

بعد كده:

1. يعمل Space جديد: <https://huggingface.co/new-space> — اختار **Docker** → **Blank**،
   والاسم مثلًا `aidm-advisor`، والظهور **Public** (أو Private، اللينك بيفضل شغّال بس محتاج تسجيل دخول).
2. ارفع المشروع من جهازه:

```bash
cd csc4103_rag
cp web/Dockerfile ./Dockerfile
cp web/deploy/hf-space/README.md ./README.md      # فيه إعدادات الـSpace
git init && git add -A && git commit -m "AIDM advisor"
git remote add space https://huggingface.co/spaces/<user>/aidm-advisor
git push space main        # هيطلب username + التوكن
```

3. الـSpace بيبني نفسه (٣–٥ دقايق) واللينك بيطلع بالشكل:
   `https://<user>-aidm-advisor.hf.space`

بديل أسرع من غير git: سكربت واحد بيرفع كل حاجة بالتوكن

```bash
pip install huggingface_hub
HF_TOKEN=hf_xxx python web/deploy/hf-space/push.py --repo <user>/aidm-advisor
```

السكربت بيعمل الـSpace لو مش موجود، بيرفع `Dockerfile` و`README.md` في الجذر،
وبعدهم `csc4103/` و`data/` و`web/`. التوكن بيتقرا من البيئة ومش بيتطبع ولا بيتكتب على الديسك.

ملاحظات مهمة:
- الـSpace المجاني بينام بعد ٤٨ ساعة من غير زيارات، وأول زيارة بعده بتاخد ~٣٠ ثانية تصحّى.
  للعرض في يوم المناقشة: افتحه قبلها بدقيقتين.
- الحجم: الصورة ~٤٠٠ ميجا (بايثون + pymupdf)، وده في حدود المجاني.
- `data/` لازم تكون مرفوعة مع المشروع (فيها الـPDF والجداول) — هي ٢.٦ ميجا.
- لو الـSpace Public، أي حد عنده اللينك يشوف التطبيق. مفيش فيه بيانات حقيقية، بس ده يستحق إنه يبقى عارف.

## ٢) Render — مجاني بدون أي وسيلة دفع (المسار المختار)

متحقق من دوكس Render: الـFree web service مش بيطلب كارت. لو خلصت ساعات الشهر (٧٥٠ ساعة)
بيوقف الخدمة لحد أول الشهر بدل ما يحاسب. الخدمة بتنام بعد ١٥ دقيقة بدون زيارات وبتصحى
في أول زيارة (حوالي دقيقة).

في الريبو `render.yaml` جاهز (Blueprint): `runtime: docker`، `plan: free`،
`dockerfilePath: ./web/Dockerfile`، `dockerContext: .`، `healthCheckPath: /api/health`.
لو اشتغل من غير Blueprint، نفس القيم بتتحط في الفورم.

المطلوب منه: حساب Render مربوط بـGitHub.

1. ارفع المشروع على GitHub (Public أو Private).
2. Render → New → **Web Service** → اختار الريبو → Runtime: **Docker**.
3. Dockerfile path: `web/Dockerfile` · Docker build context: `.` (جذر المشروع).
4. Health check path: `/api/health`.
5. الخطة المجانية بتنام بعد ١٥ دقيقة من غير زيارات، واللينك ثابت (`https://<name>.onrender.com`).

## ٣) أي VPS عنده Docker

```bash
git clone <repo> && cd csc4103_rag
docker build -f web/Dockerfile -t aidm-advisor .
docker run -d --restart unless-stopped -p 80:7860 --name aidm aidm-advisor
```

اللينك بيبقى `http://<ip>` أو دومين لو ركّب nginx.

## إيه اللي محتاج من صاحب المشروع بالظبط

| الخيار | اللي محتاجينه منه |
| --- | --- |
| Hugging Face | الحساب + توكن `write` (أو يعمل الخطوات بنفسه من غير ما يشارك التوكن) |
| Render | ريبو GitHub + ربط Render بحسابه |
| VPS | سيرفر عنده Docker |

مفيش حاجة تانية. مفيش secrets ولا متغيرات بيئة مطلوبة:
`HOST` و`PORT` بس، والـDockerfile بيظبطهم لوحده (`0.0.0.0:7860`).

## التأكد قبل ما تشارك اللينك

- `GET /api/health` → `{"ok": true, "chunks": 175, "rules": 12}`
- افتح الصفحة، اسأل «ينفع أسجل AIN4102؟» → لازم يرجع حكم **ممنوع** بمصدر `p.8, Article 9(5)`
  وصورة المادة. لو رجع حاجة تانية يبقى الـ`data/` مش مرفوع صح.
