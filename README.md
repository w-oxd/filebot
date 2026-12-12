# بوت تيليجرام لإدارة وتعديل ملفات PDF والمستندات

بوت شامل يقدم 24 عملية على ملفات PDF والمستندات، مع دعم كامل للغة العربية،
ومعالجة غير حاجبة (non-blocking) لتفادي تجمّد البوت.

## العمليات المتوفرة (24)

| الفئة | العملية |
|---|---|
| الدمج والتقسيم | تقسيم، دمج، دمج صفحات محددة |
| إدارة الصفحات | حذف، إضافة، إعادة ترتيب، تدوير، ترقيم |
| التحويل | صور→PDF، PDF→صور، نص→PDF، نص→خط يدوي، أي ملف→PDF |
| الاستخراج | استخراج النص من الصور (OCR)، استخراج النص من PDF |
| الحماية | قفل بكلمة سر، فتح القفل، علامة مائية |
| الضغط | ضغط PDF |
| الصوت | تحويل النص إلى صوت (TTS) |
| الترجمة | ترجمة احترافية عبر Google Translate |
| الذكاء الاصطناعي | الدردشة مع محتوى ملف PDF (يحتاج مفتاح Anthropic) |

## المتطلبات على مستوى النظام

هذه المكتبات يجب تثبيتها قبل تشغيل البوت (بصلاحيات root):

```bash
# Ubuntu / Debian
sudo apt update
sudo apt install -y \
    tesseract-ocr \
    tesseract-ocr-ara \
    poppler-utils \
    ghostscript \
    libreoffice \
    libffi-dev \
    libssl-dev
```

شرح كل مكتبة:
- **tesseract-ocr**: محرك OCR لاستخراج النص من الصور.
- **tesseract-ocr-ara**: بيانات اللغة العربية لـ tesseract.
- **poppler-utils**: يحتوي `pdftoppm` لتحويل PDF إلى صور.
- **ghostscript**: لضغط ملفات PDF.
- **libreoffice**: لتحويل Word/Excel/PowerPoint إلى PDF.

## التثبيت

```bash
# 1) أنشئ مجلد للمشروع وادخل إليه
mkdir -p ~/filebot && cd ~/filebot

# 2) انسخ الملفات إلى هذا المجلد (bot.py, requirements.txt, fonts/)

# 3) أنشئ بيئة افتراضية (اختياري لكن موصى به)
python3 -m venv venv
source venv/bin/activate

# 4) ثبت مكتبات Python
pip install -r requirements.txt
```

## إعداد الخطوط العربية (مطلوبة لعمليات: نص→PDF، خط يدوي، علامة مائية)

نزّل خطين عربيين بصيغة TTF وضعها في مجلد `fonts/`:

1. **Arabic-Regular.ttf** — خط عربي عادي (مثل [Amiri](https://fonts.google.com/specimen/Amiri))
2. **Arabic-Handwriting.ttf** — خط يشبه الخط اليدوي (مثل [Aref Ruqaa](https://fonts.google.com/specimen/Aref+Ruqaa))

```bash
mkdir -p fonts
# مثال: نزّل Amiri من Google Fonts وضعه باسم Arabic-Regular.ttf
wget -O fonts/Arabic-Regular.ttf "https://github.com/googlefonts/amiri/raw/main/fonts/ttf/Amiri-Regular.ttf"
wget -O fonts/Arabic-Handwriting.ttf "https://github.com/googlefonts/aref-ruqaa/raw/main/fonts/ttf/ArefRuqaa-Regular.ttf"
```

راجع ملف `fonts/README.md` لتفاصيل أكثر.

## التشغيل

```bash
export BOT_TOKEN="ضع_التوكن_هنا"
export ANTHROPIC_API_KEY="ضع_مفتاح_أنثروبيك_هنا"   # اختياري، لميزة الدردشة

python3 bot.py
```

ثم افتح بوتك على تيليجرام وأرسل `/start`.

## تشخيص عدم استجابة البوت (مهم!)

إذا البوت لا يستجيب، تحقق من الأسباب التالية بالترتيب:

### 1) التوكن ملغي أو خاطئ
توكن البوت حسّاس جداً. إذا نُشر علناً أو شاركته مع أحد، يجب إلغاؤه فوراً:
- افتح [@BotFather](https://t.me/BotFather) على تيليجرام.
- أرسل `/revoke` واختر البوت.
- ستحصل على توكين جديد. حدّث `BOT_TOKEN` به.

### 2) نسختان تعملان بالتوازي
إذا شغّلت البوت مرتين على نفس السيرفر (أو على سيرفرين مختلفين)،
سيحدث Conflict من تيليجرام وستتداخل التحديثات ويبدو وكأنه لا يستجيب.
البوت يستخدم قفل ملف (`/tmp/filebot-single-instance.lock`) لمنع هذا،
لكن إذا شغّلته على سيرفريْن منفصليْن يجب إيقاف أحدهما يدوياً.

```bash
# اعرض عمليات البوت العاملة
ps aux | grep bot.py
# أوقف أي نسخة قديمة
kill <PID>
```

### 3) نقص مكتبات النظام
تحقق من وجود كل المكتبات:

```bash
which tesseract && echo "OK: tesseract"
which gs && echo "OK: ghostscript"
which pdftoppm && echo "OK: poppler"
which soffice && echo "OK: libreoffice"
```

### 4) اتصال الشبكة بتيليجرام
من بعض السيرفرات قد يكون الوصول إلى `api.telegram.org` بطيئاً أو محجوباً.
اختبر:

```bash
curl -s -o /dev/null -w "%{time_total}s\n" https://api.telegram.org
```

### 5) ملفات السجل
شغّل البوت وراقب السجل مباشرة:

```bash
python3 bot.py 2>&1 | tee bot.log
```

ستظهر رسائل مثل:
- `Bot polling is starting` — البوت يعمل.
- `Received /start` — استلم البوت أمر /start.
- `Conflict` — نسختان تعملان (راجع النقطة 2).
- `Unauthorized` — التوكن خاطئ أو ملغي (راجع النقطة 1).

## تشغيل دائم (Systemd)

أنشئ ملف خدمة `/etc/systemd/system/filebot.service`:

```ini
[Unit]
Description=Telegram PDF File Bot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/root/filebot
Environment="BOT_TOKEN=ضع_التوكن_هنا"
Environment="ANTHROPIC_API_KEY=ضع_المفتاح_هنا"
ExecStart=/root/filebot/venv/bin/python3 /root/filebot/bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

ثم:

```bash
sudo systemctl daemon-reload
sudo systemctl enable filebot
sudo systemctl start filebot
sudo journalctl -u filebot -f   # مراقبة السجل
```

## الخصوصية

- كل الملفات تُحفظ في مجلد مؤقت (`/tmp/filebot_users/<user_id>/`) وتُحذف فور
  انتهاء العملية.
- لا يتم حفظ أي ملف بشكل دائم.
- ميزة "الدردشة مع الملف" تُرسل أول 15000 حرف من النص إلى Anthropic.

## الأوامر المتاحة في البوت

- `/start` — بدء/إعادة بدء وإظهار القائمة الرئيسية.
- `/done` — إنهاء إرسال عدة ملفات (في عمليات الدمج ودمج الصور).
- `/cancel` — إلغاء العملية الحالية.
