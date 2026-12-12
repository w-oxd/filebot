# دليل النشر على Oracle Cloud Free Tier (مجاني للأبد)

Oracle Cloud تقدم سيرفر **Always Free** حقيقي — مجاني للأبد، مش فترة تجريبية.
هاد الدليل خطوة بخطوة من الصفر لنشر بوتك عليه.

## المميزات اللي تحصل عليها

- معالج Ampere ARM64 بـ 4 cores
- 24 GB رام
- 200 GB تخزين
- 24/7 شغال بدون انقطاع
- Linux حقيقي (Ubuntu 22.04)
- مجاني للأبد

---

## الخطوة 1: إنشاء حساب Oracle Cloud

1. افتح: https://www.oracle.com/cloud/free/
2. اضغط **Start for free**
3. أدخل بياناتك (الاسم، الإيميل، الدولة)
   - **مهم:** اختر **Home Region** قريبة منك (مثلاً UAE - Dubai لو بالشرق الأوسط)
4. أدخل بطاقة بنكية (تُستخدم للتحقق فقط، **ما راح يخصموا شي**)
5. انتظر التفعيل (يصل إيميل خلال دقائق لساعات)

**ملاحظة:** أحياناً يرفضون البطاقات. جرب:
- فيزا/ماستركارد عادية
- بطاقة افتراضية مثل Revolut / Wise
- لو رفضت، انتظر يومين وجرب مرة ثانية

---

## الخطوة 2: إنشاء السيرفر (VM Instance)

بعد تسجيل الدخول:

1. من القائمة الجانبية: **Compute → Instances**
2. اضغط **Create instance**
3. املأ البيانات:
   - **Name:** `filebot-server`
   - **Image:** Ubuntu 22.04 (افتراضي، ممتاز)
   - **Shape:** اضغط Edit واختر:
     - **Ampere** → `VM.Standard.A1.Flex`
     - عدد OCPUs: **4**
     - Memory: **24 GB**
     - (هاد الشكل مجاني للأبد)
   - **SSH keys:** اختر "Generate a key pair"
     - نزّل المفتاحين (`.private` و`.public`) — **احفظهم بمكان آمن!**
4. اضغط **Create**

انتظر 1-2 دقيقة حتى يصير السيرفر في حالة **Running**.

انسخ الـ **Public IP** من صفحة الـinstance.

---

## الخطوة 3: الاتصال بالسيرفر

### على Linux / macOS:

```bash
# تأكد إن المفتاح الخاص بصلاحيات صحيحة
chmod 400 ~/Downloads/ssh-key-*.key

# اتصل بالسيرفر (الـIP من Oracle)
ssh -i ~/Downloads/ssh-key-*.key ubuntu@<PUBLIC_IP>
```

### على Windows:

استخدم WSL أو نزّل [Git Bash](https://gitforwindows.org/) أو [PuTTY](https://www.putty.org/).
مع PuTTY لازم تحوّل المفتاح بصيغة `.ppk` عبر PuTTYgen.

---

## الخطوة 4: فتح المنفذ للبوت (اختياري)

البوت يستخدم long-polling (مش webhook)، **فما تحتاج تفتح منافذ** على Oracle.
بس تأكد إن السيرفر يقدر يطلع للإنترنت (افتراضي: نعم).

لو حابب تفتح SSH (افتراضي مفتوح):
1.Oracle Cloud → Networking → Virtual Cloud Networks
2. اختر VCN → Security Lists → Default Security List
3. تأكد إن هناك rule للـSSH (port 22) من `0.0.0.0/0`

---

## الخطوة 5: رفع ملفات البوت للسيرفر

من جهازك (بعد ما اتصلت بالـSSH أو بـscp):

```bash
# من جهازك المحلي - ارفع مجلد filebot للسيرفر
scp -i ~/Downloads/ssh-key-*.key -r /path/to/filebot ubuntu@<PUBLIC_IP>:/home/ubuntu/
```

أو بديل أبسط: انسخ الكود مباشرة على السيرفر:

```bash
# اتصل بالسيرفر
ssh -i ~/Downloads/ssh-key-*.key ubuntu@<PUBLIC_IP>

# على السيرفر:
mkdir -p ~/filebot && cd ~/filebot

# ملفات البوت - انسخها من عندك ولصقها بمحرر
nano bot.py        # الصق كود bot.py
nano requirements.txt
# (أو استخدم git clone لو رفعت المشروع على GitHub)
```

---

## الخطوة 6: تشغيل السكريبت

```bash
cd ~/filebot
sudo bash setup.sh
```

السكريبت راح:
1. يثبّت كل مكتبات النظام (tesseract, poppler, ghostscript, libreoffice)
2. ينشئ مستخدم `filebot` للبوت
3. ينسخ الملفات لـ `/opt/filebot/`
4. يثبّت مكتبات Python
5. يطلب منك التوكن (الصق توكينك)
6. ينشئ خدمة systemd تشتغل 24/7

---

## الخطوة 7: التحقق

```bash
# حالة البوت
sudo systemctl status filebot

# السجل المباشر
sudo journalctl -u filebot -f
```

لازم تشوف:
```
Bot polling is starting
Application started
```

افتح البوت على تيليجرام وابعث `/start`. لازم يرد فوراً.

---

## استكشاف الأخطاء

### البوت ما يرد

```bash
# شوف السجل آخر 50 سطر
sudo journalctl -u filebot -n 50

# تأكد إن التوكن صح
sudo cat /etc/systemd/system/filebot.service | grep BOT_TOKEN

# اختبر الاتصال بتيليجرام من السيرفر
curl -s "https://api.telegram.org/bot<TOKEN>/getMe" | python3 -m json.tool
```

### الأخطاء الشائعة

| الخطأ | السبب | الحل |
|---|---|---|
| `Unauthorized` | توكين خطأ أو ملغي | `/revoke` على BotFather واحصل توكين جديد |
| `Conflict` | نسختان تعملان | `pkill -f bot.py` ثم `systemctl restart filebot` |
| `tesseract not found` | مكتبة ناقصة | `sudo apt install tesseract-ocr tesseract-ocr-ara` |
| `gs not found` | ghostscript ناقص | `sudo apt install ghostscript` |
| `soffice not found` | libreoffice ناقص | `sudo apt install libreoffice` |

### تغيير التوكن لاحقاً

```bash
sudo nano /etc/systemd/system/filebot.service
# عدّل سطر: Environment="BOT_TOKEN=..."
sudo systemctl daemon-reload
sudo systemctl restart filebot
```

---

## التحديث

لو عدّلت كود `bot.py`:

```bash
sudo cp bot.py /opt/filebot/bot.py
sudo systemctl restart filebot
```

---

## ملاحظات مهمة

- **الـAlways Free**: لازم تستخدم السيرفر بشكل نشط. Oracle ممكن يسترد الموارد الخاملة، بس استخدام البوت بشكل يومي كافي.
- **النسخ الاحتياطي**: احفظ مفتاح SSH بمكان آمن. لو فقدته، ما تقدر تدخل للسيرفر.
- **الأمان**: البوت يشغّل كمستخدم `filebot` (مش root) مع صلاحيات محدودة في systemd.
