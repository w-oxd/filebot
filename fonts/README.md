# مجلد الخطوط العربية

هذا المجلد يجب أن يحتوي على ملفيْن بصيغة TTF:

1. **Arabic-Regular.ttf** — خط عربي عادي، يُستخدم في:
   - تحويل النص إلى PDF
   - العلامة المائية

2. **Arabic-Handwriting.ttf** — خط يشبه الخط اليدوي، يُستخدم في:
   - تحويل النص إلى خط يدوي

## كيفية الحصول على الخطوط

### الطريقة الأولى: من Google Fonts (مجاني)

```bash
cd fonts

# خط Amiri (عربي عادي، أنيق ومجاني)
wget -O Arabic-Regular.ttf "https://github.com/googlefonts/amiri/raw/main/fonts/ttf/Amiri-Regular.ttf"

# خط Aref Ruqaa (يشبه الخط اليدوي العربي)
wget -O Arabic-Handwriting.ttf "https://github.com/googlefonts/aref-ruqaa/raw/main/fonts/ttf/ArefRuqaa-Regular.ttf"
```

### الطريقة الثانية: خطوط أخرى بديلة

أي خط TTF عربي يعمل. بعض الخيارات:
- [Cairo](https://fonts.google.com/specimen/Cairo) — عصري ونظيف
- [Tajawal](https://fonts.google.com/specimen/Tajawal) — أنيق
- [Reem Kufi](https://fonts.google.com/specimen/Reem+Kufi) — كوفي حديث
- [Lateef](https://fonts.google.com/specimen/Lateef) — نسخي تقليدي

الأهم: أن يكون بصيغة `.ttf` (وليس `.otf`) وأن يدعم الحروف العربية مع التشكيل.

## التحقق

بعد وضع الملفات:

```bash
ls -la fonts/
# يجب أن ترى:
# Arabic-Regular.ttf
# Arabic-Handwriting.ttf
```

إذا لم توجد، ستظهر رسالة خطأ عند محاولة استخدام:
- تحويل النص إلى PDF
- تحويل النص إلى خط يدوي
- العلامة المائية (في هذه الحالة يستخدم خط افتراضي لكن بدون عربي صحيح)
