# دليل النشر من التلفون فقط (بدون لابتوب)

ما عندك لابتوب؟ ولا يهمك. كل اللي تحتاجه متصفح تلفون ومilage 30 دقيقة.

## الخطة

1. ترفع الكود على GitHub (من متصفح التلفون)
2. تربطه بمنصة نشر مجانية (Koyeb أو Render)
3. البوت يشتغل 24/7

---

## الخطوة 1: حساب GitHub

1. افتح https://github.com/signup من متصفح التلفون
2. أنشئ حساب (مجاني)

## الخطوة 2: رفع الكود على GitHub

### الطريقة الأسهل: رفع ملفات بصيغة zip

1. نزّل ملف `filebot-deploy.zip` (راح أعطيك إياه)
2. افتح https://github.com/new على التلفون
3. Repository name: `filebot`
4. اختر **Public**
5. اضغط **Create repository**
6. على صفحة الريبو، اضغط **uploading an existing file**
7. ارفع كل الملفات (bot.py, Dockerfile, requirements.txt, fonts/ إلخ)

### الطريقة البديلة: استخدم GitHub من المتصفح مباشرة

1. على GitHub، اضغط **+** → **New repository**
2. سمّه `filebot`، اختر Public، اضغط Create
3. اضغط **creating a new file**
4. اسم الملف: `bot.py`
5. افتح ملف bot.py من اللي بعتهولك، انسخ المحتوى، الصقه
6. اضغط **Commit changes**
7. كرّر لكل ملف: `requirements.txt`, `Dockerfile`, `docker-compose.yml`, `koyeb.yaml`, `.gitignore`
8. للـ fonts: اعمل **Upload files** وارفع `Arabic-Regular.ttf` و `Arabic-Handwriting.ttf` داخل مجلد `fonts/`
   - أول رفع: تطلع خيار "create new directory" — اكتب `fonts/Arabic-Regular.ttf`

---

## الخطوة 3: النشر على Koyeb (مجاني للأبد)

### ليش Koyeb؟

- مجاني للأبد (مش فترة تجريبية)
- يدعم Docker (يقدر يثبّت tesseract, libreoffice, إلخ)
- ما ينام البوت (always-on)
- نشر من GitHub بضغطة زر

### الخطوات

1. افتح https://www.koyeb.com/ من متصفح التلفون
2. اضغط **Sign Up** → سجّل بحساب GitHub (سهل)
3. بعد الدخول، اضغط **Create Service**
4. اختر **GitHub** واربط حسابك
5. اختر الريبو `filebot`
6. اختر **Branch:** `main`
7. **Build type:** Dockerfile
8. **Service type:** Web Service
9. **Region:** Frankfurt (أو الأقرب)
10. **Instance:** Free
11. في قسم **Environment Variables**:
    - `BOT_TOKEN` = ضع توكين البوت
    - `ANTHROPIC_API_KEY` = (اتركه فارغ لو ما تريد ميزة الدردشة)
    - `MAX_FILE_MB` = `50`
12. اضغط **Deploy**

انتظر 3-5 دقائق لينبنى الـDocker image. البوت راح يشتغل تلقائياً.

### التحقق

في صفحة الـService على Koyeb، شوف **Logs**. لازم تشوف:
```
Bot polling is starting
Application started
```

افتح @ISMAILpdf_bot على تيليجرام وابعث `/start` — لازم يرد فوراً.

---

## بديل: Render (لو Koyeb ما اشتغل)

1. https://render.com/ → Sign up with GitHub
2. **New +** → **Web Service**
3. اربط الريبو `filebot`
4. **Runtime:** Docker
5. **Instance Type:** Free
6. **Environment Variables:** نفس Koyeb (BOT_TOKEN, إلخ)
7. **Deploy**

**ملاحظة Render:** الـFree tier ينام بعد 15 دقيقة بدون نشاط. البوت ممكن يتأخر بالرد أول مرة بعد النوم. لو تقدر تدفع $7/شهر راح يضل 24/7.

---

## بديل ثاني: Replit (للتلفون بسهولة)

Replit عنده تطبيق تلفون، بس الفري تير فيه محدود:
- https://replit.com/ → Sign up
- **Create Repl** → اختر Python
- ارفع ملفات البوت
- في shell: `pip install -r requirements.txt`
- لتثبيت tesseract: استخدم `.replit` مع Nix
- شغّل البوت

**مشكلة Replit:** الـFree tier يطفي بعد فترة. ما ينفع 24/7 مجاناً.

---

## أيها الأنسب للتلفون؟

| المنصة | مجاني للأبد | 24/7 | يدعم Docker | سهولة من تلفون |
|---|---|---|---|---|
| **Koyeb** | ✓ | ✓ | ✓ | ⭐⭐⭐⭐⭐ |
| **Render** | فري (ينام) | ✗ | ✓ | ⭐⭐⭐⭐ |
| **Replit** | فري محدود | ✗ | partial | ⭐⭐⭐ |
| **Oracle Cloud** | ✓ | ✓ | (VPS مباشر) | ⭐⭐ (صعب من تلفون) |

**توصيتي:** ابدأ بـ **Koyeb** — هو الأفضل للتلفون والأسرع نشراً.

---

## حل المشاكل

### البوت ما يرد بعد النشر

1. افتح Logs على Koyeb/Render وشوف آخر رسائل
2. تأكد إن BOT_TOKEN صحيح
3. تأكد إن ما في نسخة ثانية شغّالة (kill أي process قديم)

### نسخة قديمة شغّالة بالـsandbox عندي

عندي بالـsandbox البوت لسه شغّال مؤقتاً. لو نشرت على Koyeb، **لازم تطفي النسخة عندي** عشان ما يصير Conflict.

قوللي "اطف البوت" وأنا بوقفه فوراً قبل ما تفعّل نسخة Koyeb.

---

## إذا واجهتك مشكلة

ابعثلي:
- رسالة الخطأ من Logs
- screenshot للخطأ
وأنا أساعدك تحلها.
