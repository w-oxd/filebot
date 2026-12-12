#!/bin/bash
# ============================================================================
# سكريبت تثبيت بوت تيليجرام لإدارة ملفات PDF
# يعمل على: Ubuntu 20.04 / 22.04 / 24.04 ، Debian 11/12
# مناسب لـ Oracle Cloud Free Tier, Google Cloud Free Tier, أي VPS Linux
# ============================================================================
set -e

# ألوان للطباعة
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

print_ok()   { echo -e "${GREEN}[✓]${NC} $1"; }
print_warn() { echo -e "${YELLOW}[!]${NC} $1"; }
print_err()  { echo -e "${RED}[✗]${NC} $1"; }

# التحقق من root
if [ "$EUID" -ne 0 ]; then
  print_err "شغّل السكريبت بصلاحيات root: sudo bash setup.sh"
  exit 1
fi

echo "================================================"
echo "  تثبيت بوت تيليجرام لإدارة ملفات PDF"
echo "================================================"
echo

# 1) تثبيت مكتبات النظام
echo "[1/6] تثبيت مكتبات النظام..."
apt-get update -y
apt-get install -y --no-install-recommends \
    python3 python3-pip python3-venv \
    tesseract-ocr tesseract-ocr-ara \
    poppler-utils ghostscript \
    libreoffice-core libreoffice-writer libreoffice-calc libreoffice-impress \
    fonts-noto fonts-noto-cjk \
    curl ca-certificates git
print_ok "تم تثبيت مكتبات النظام"

# التحقق
for cmd in tesseract gs pdftoppm soffice; do
  if ! command -v $cmd >/dev/null 2>&1; then
    print_warn "$cmd غير موجود - بعض العمليات لن تعمل"
  fi
done
tesseract --list-langs 2>&1 | grep -q ara && print_ok "OCR العربي مثبت" || print_warn "OCR العربي غير موجود"

# 2) إنشاء مستخدم للبوت (اختياري)
BOT_USER="filebot"
BOT_DIR="/opt/filebot"
if ! id -u $BOT_USER >/dev/null 2>&1; then
  echo "[2/6] إنشاء مستخدم $BOT_USER..."
  useradd --system --no-create-home --shell /usr/sbin/nologin $BOT_USER
  print_ok "تم إنشاء المستخدم $BOT_USER"
else
  echo "[2/6] المستخدم $BOT_USER موجود مسبقاً"
fi

mkdir -p $BOT_DIR
chown $BOT_USER:$BOT_USER $BOT_DIR

# 3) نسخ الملفات
echo "[3/6] نسخ ملفات البوت..."
# السكريبت يفترض أنه يُشغّل من نفس مجلد البوت
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cp -v "$SCRIPT_DIR/bot.py" $BOT_DIR/
cp -v "$SCRIPT_DIR/requirements.txt" $BOT_DIR/
if [ -d "$SCRIPT_DIR/fonts" ]; then
  cp -rv "$SCRIPT_DIR/fonts" $BOT_DIR/
fi
print_ok "تم نسخ الملفات إلى $BOT_DIR"

# 4) البيئة الافتراضية ومكتبات Python
echo "[4/6] تثبيت مكتبات Python..."
sudo -u $BOT_USER python3 -m venv $BOT_DIR/venv
sudo -u $BOT_USER $BOT_DIR/venv/bin/pip install --upgrade pip --quiet
sudo -u $BOT_USER $BOT_DIR/venv/bin/pip install -r $BOT_DIR/requirements.txt --quiet
print_ok "تم تثبيت مكتبات Python"

# 5) طلب التوكن
echo "[5/6] إعداد التوكن..."
if [ -z "$BOT_TOKEN" ]; then
  read -p "أدخل توكين البوت من BotFather: " BOT_TOKEN
fi
if [ -z "$BOT_TOKEN" ]; then
  print_err "لم يتم إدخال توكين. عدّل الملف /etc/systemd/system/filebot.service لاحقاً"
fi

read -p "أدخل مفتاح Anthropic للدردشة مع الملف (أو اتركه فارغاً لتعطيل الميزة): " ANTHROPIC_API_KEY

# 6) إعداد systemd service
echo "[6/6] إعداد خدمة systemd..."
cat > /etc/systemd/system/filebot.service <<EOF
[Unit]
Description=Telegram PDF File Bot
After=network.target

[Service]
Type=simple
User=$BOT_USER
WorkingDirectory=$BOT_DIR
Environment="BOT_TOKEN=$BOT_TOKEN"
Environment="ANTHROPIC_API_KEY=$ANTHROPIC_API_KEY"
Environment="MAX_FILE_MB=50"
Environment="PROCESS_TIMEOUT=900"
ExecStart=$BOT_DIR/venv/bin/python3 $BOT_DIR/bot.py
Restart=always
RestartSec=5
# أمان: منع الوصول للملفات الحساسة
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=/tmp $BOT_DIR
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable filebot
systemctl restart filebot
sleep 3
print_ok "تم تشغيل البوت"

echo
echo "================================================"
echo "  التثبيت اكتمل بنجاح!"
echo "================================================"
echo
echo "حالة البوت:"
systemctl status filebot --no-pager -l | head -15
echo
echo "أوامر مفيدة:"
echo "  sudo systemctl status filebot    # عرض الحالة"
echo "  sudo journalctl -u filebot -f    # مراقبة السجل"
echo "  sudo systemctl restart filebot  # إعادة التشغيل"
echo "  sudo systemctl stop filebot     # إيقاف البوت"
echo
echo "لتغيير التوكن لاحقاً:"
echo "  sudo nano /etc/systemd/system/filebot.service"
echo "  sudo systemctl daemon-reload"
echo "  sudo systemctl restart filebot"
