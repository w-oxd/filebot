# Dockerfile لبوت تيليجرام لإدارة ملفات PDF
# يدعم كل الـ24 عملية بما فيها OCR العربي وتحويل LibreOffice

FROM ubuntu:22.04

# منع interactive prompts أثناء apt
ENV DEBIAN_FRONTEND=noninteractive
ENV TZ=Asia/Amman

# تثبيت مكتبات النظام المطلوبة
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    python3-venv \
    tesseract-ocr \
    tesseract-ocr-ara \
    poppler-utils \
    ghostscript \
    libreoffice-core \
    libreoffice-writer \
    libreoffice-calc \
    libreoffice-impress \
    fonts-noto \
    fonts-noto-cjk \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# إنشاء مجلد التطبيق
WORKDIR /app

# نسخ ملفات المتطلبات أولاً (للاستفادة من cache)
COPY requirements.txt .

# تثبيت مكتبات Python
RUN pip3 install --no-cache-dir --break-system-packages -r requirements.txt

# نسخ باقي الملفات
COPY bot.py .
COPY fonts/ ./fonts/

# إنشاء مجلد العمل المؤقت
RUN mkdir -p /tmp/filebot_users

# متغيرات البيئة (تُمرّر وقت التشغيل)
ENV BOT_TOKEN=""
ENV ANTHROPIC_API_KEY=""
ENV MAX_FILE_MB="20"
ENV POLLING_RESTART_DELAY="5"
ENV PROCESS_TIMEOUT="900"
ENV PYTHONUNBUFFERED=1

# تشغيل البوت
CMD ["python3", "bot.py"]
