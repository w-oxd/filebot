"""
بوت تيليجرام لتعديل وإدارة ملفات PDF والمستندات
24 عملية، مع محرك خطوات عام، ومعالجة غير-حاجبة (non-blocking).

التشغيل:
    export BOT_TOKEN="التوكن الخاص بك"
    export ANTHROPIC_API_KEY="..."   # اختياري، لميزة "دردشة مع الملف"
    python3 bot.py

راجع README.md لتثبيت المتطلبات على مستوى النظام
(tesseract, poppler, ghostscript, libreoffice).
"""

import os
import re
import io
import sys
import shutil
import logging
import zipfile
import subprocess
import tempfile
import asyncio
import time
import fcntl
from pathlib import Path
from typing import Any, Dict, List, Tuple

from telegram import Update, ReplyKeyboardMarkup
from telegram.error import NetworkError, TimedOut
from telegram.request import HTTPXRequest
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

from pypdf import PdfReader, PdfWriter
from pdf2image import convert_from_path
from PIL import Image
import pytesseract

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import arabic_reshaper
from bidi.algorithm import get_display

from deep_translator import GoogleTranslator

try:
    import edge_tts
except ImportError:
    edge_tts = None

try:
    import anthropic
except ImportError:
    anthropic = None


# ----------------------------------------------------------------------
# الإعدادات العامة
# ----------------------------------------------------------------------

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
# تقليل ضجيج مكتبات httpx و urllib3 لتحسين وضوح السجل.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")

# سيرفر Bot API محلي اختياري (لتجاوز حد 20MB الرسمي من تيليجرام).
BOT_API_SERVER = os.environ.get("BOT_API_SERVER")
LOCAL_MODE = os.environ.get("LOCAL_BOT_API_SAME_MACHINE", "0") == "1"
MAX_TELEGRAM_FILE_MB = int(os.environ.get("MAX_FILE_MB", "20"))
POLLING_RESTART_DELAY_SECONDS = max(3, int(os.environ.get("POLLING_RESTART_DELAY", "5")))
PROCESS_TIMEOUT_SECONDS = max(60, int(os.environ.get("PROCESS_TIMEOUT", "900")))
LOCK_FILE = Path(tempfile.gettempdir()) / "filebot-single-instance.lock"

BASE_DIR = Path(__file__).resolve().parent
FONTS_DIR = BASE_DIR / "fonts"
FONT_REGULAR = FONTS_DIR / "Arabic-Regular.ttf"
FONT_HANDWRITING = FONTS_DIR / "Arabic-Handwriting.ttf"

WORK_ROOT = Path(tempfile.gettempdir()) / "filebot_users"
WORK_ROOT.mkdir(exist_ok=True)

TESSERACT_MISSING_MSG = (
    "⚠️ تثبيت ناقص على السيرفر: tesseract-ocr.\n"
    "ثبّته عن طريق:\nsudo apt install tesseract-ocr tesseract-ocr-ara\n"
    "ثم أعد تشغيل البوت."
)

# ----------------------------------------------------------------------
# القائمة الرئيسية
# ----------------------------------------------------------------------

MENU_BUTTONS = [
    ["تقسيم ملفات", "دمج ملفات"],
    ["حذف صفحات من الملف", "إضافة صفحات للملف"],
    ["تحويل صور إلى PDF", "تحويل PDF إلى صور"],
    ["تحويل نص إلى PDF", "تحويل النص إلى خط يدوي"],
    ["إضافة إطار للصفحات", "ترقيم الصفحات"],
    ["إعادة ترتيب الصفحات", "إعادة تسمية الملف"],
    ["قفل ملفات 🔒", "فتح قفل الملفات 🔓"],
    ["ضغط ملفات", "علامة مائية"],
    ["استخراج النص من الصور", "استخراج النص من الملف"],
    ["تدوير الصفحات", "تحويل النص إلى صوت"],
    ["ترجمة احترافية", "دردشة مع الملف"],
    ["دمج الصفحات", "تحويل الملفات إلى PDF"],
]

MENU_MAP = {
    "تقسيم ملفات": "split",
    "دمج ملفات": "merge",
    "حذف صفحات من الملف": "delete_pages",
    "إضافة صفحات للملف": "append_pages",
    "تحويل صور إلى PDF": "img2pdf",
    "تحويل PDF إلى صور": "pdf2img",
    "تحويل نص إلى PDF": "text2pdf",
    "تحويل النص إلى خط يدوي": "text2handwriting",
    "إضافة إطار للصفحات": "add_border",
    "ترقيم الصفحات": "page_numbers",
    "إعادة ترتيب الصفحات": "reorder",
    "إعادة تسمية الملف": "rename",
    "قفل ملفات 🔒": "lock",
    "فتح قفل الملفات 🔓": "unlock",
    "ضغط ملفات": "compress",
    "علامة مائية": "watermark",
    "استخراج النص من الصور": "ocr_image",
    "استخراج النص من الملف": "extract_text",
    "تدوير الصفحات": "rotate",
    "تحويل النص إلى صوت": "tts",
    "ترجمة احترافية": "translate",
    "دردشة مع الملف": "chat",
    "دمج الصفحات": "merge_pages",
    "تحويل الملفات إلى PDF": "any2pdf",
}

ENTRY_PATTERN = "^(" + "|".join(re.escape(k) for k in MENU_MAP) + ")$"

PROCESSING, CHATTING = range(2)
MULTI_KINDS = {"multi_document", "multi_photo_or_doc", "multi_mixed"}
TEXT_AS_MESSAGE_ACTIONS = {"ocr_image", "extract_text"}

# تعريف الخطوات المطلوبة لكل عملية
ACTIONS: Dict[str, Dict[str, Any]] = {
    "split": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل ملف PDF الذي تريد تقسيمه."},
        {"kind": "text", "key": "spec", "prompt": "✅ تم استلام ملف PDF.\nكم عدد الأجزاء أو الصفحات في كل جزء؟\nأرسل رقماً (مثل 3 = كل جزء 3 صفحات) أو نطاقات مثل 1-3,4-6"},
    ]},
    "merge": {"steps": [
        {"kind": "multi_document", "key": "files", "prompt": "📎 أرسل ملفات PDF للدمج واحداً تلو الآخر، ثم أرسل /done."},
    ]},
    "delete_pages": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل ملف الـ PDF."},
        {"kind": "text", "key": "pages", "prompt": "أرسل أرقام الصفحات للحذف:\nصفحة واحدة: 3\nعدة صفحات: 3,6,8,5\nنطاق: 1-5"},
    ]},
    "append_pages": {"steps": [
        {"kind": "document", "key": "base", "prompt": "أرسل ملف الـ PDF الذي تريد إضافة صورة إليه."},
        {"kind": "photo_or_doc_image", "key": "image", "prompt": "تم استلام الـ PDF. الآن أرسل الصورة."},
        {"kind": "text", "key": "page", "prompt": "تم استلام الصورة. أرسل رقم الصفحة لإدراج الصورة فيها (مثلاً: 3)."},
    ]},
    "img2pdf": {"steps": [
        {"kind": "multi_photo_or_doc", "key": "images", "prompt": "أرسل الصور الآن، ثم /done للتحويل."},
    ]},
    "pdf2img": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل ملف PDF."},
    ]},
    "text2pdf": {"steps": [
        {"kind": "text", "key": "text", "prompt": "✍️ أرسل النص للتحويل إلى PDF."},
    ]},
    "text2handwriting": {"steps": [
        {"kind": "text", "key": "text", "prompt": "✍️ أرسل النص للتحويل إلى خط يدوي."},
    ]},
    "add_border": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل ملف PDF."},
    ]},
    "page_numbers": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل ملف PDF."},
    ]},
    "reorder": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل ملف PDF."},
        {"kind": "text", "key": "order", "prompt": "🔢 أرسل الترتيب الجديد مفصولاً بفواصل (مثلاً لملف 4 صفحات: 4,1,3,2)."},
    ]},
    "rename": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل الملف."},
        {"kind": "text", "key": "new_name", "prompt": "📝 أرسل الاسم الجديد (بدون الامتداد)."},
    ]},
    "lock": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل ملف PDF."},
        {"kind": "text", "key": "password", "prompt": "🔒 أرسل كلمة السر."},
    ]},
    "unlock": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل ملف PDF المحمي بكلمة سر."},
        {"kind": "text", "key": "password", "prompt": "🔓 أرسل كلمة السر الحالية."},
    ]},
    "compress": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📦 أرسل ملف PDF للضغط."},
    ]},
    "watermark": {"steps": [
        {"kind": "text", "key": "text", "prompt": "💧 أرسل نص العلامة المائية."},
        {"kind": "document", "key": "file", "prompt": "📄 الآن أرسل ملف PDF."},
    ]},
    "ocr_image": {"steps": [
        {"kind": "photo_or_doc_image", "key": "image", "prompt": "🖼️ أرسل صورة فيها نص."},
    ]},
    "extract_text": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل ملف PDF."},
    ]},
    "rotate": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل ملف PDF."},
        {"kind": "text", "key": "angle", "prompt": "🔄 أرسل زاوية التدوير: 90 أو 180 أو 270."},
    ]},
    "tts": {"steps": [
        {"kind": "text", "key": "text", "prompt": "🎙️ أرسل النص للتحويل إلى صوت."},
    ]},
    "translate": {"steps": [
        {"kind": "text", "key": "lang", "prompt": "🌐 أرسل رمز اللغة الهدف (مثل: en, fr, tr, de)."},
        {"kind": "mixed_text_or_doc", "key": "source", "prompt": "📄 أرسل النص أو ملف PDF للترجمة."},
    ]},
    "chat": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل ملف PDF لبدء الدردشة حول محتواه."},
    ]},
    "merge_pages": {"steps": [
        {"kind": "multi_document", "key": "files", "prompt": "📎 أرسل الملفات، ثم /done."},
        {"kind": "text", "key": "spec", "prompt": (
            "🔢 حدّد الصفحات من كل ملف بالترتيب:\n"
            "1:1-3;2:5-7\n"
            "(صفحات 1-3 من الملف الأول، و5-7 من الثاني. افصل بين الملفات بـ ;)"
        )},
    ]},
    "any2pdf": {"steps": [
        {"kind": "document", "key": "file", "prompt": "📄 أرسل الملف للتحويل إلى PDF (Word, PowerPoint, Excel, صورة...)."},
    ]},
}


# ----------------------------------------------------------------------
# أدوات مساعدة عامة
# ----------------------------------------------------------------------

def get_user_dir(user_id: int) -> Path:
    d = WORK_ROOT / str(user_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def reset_user_dir(user_id: int) -> Path:
    d = WORK_ROOT / str(user_id)
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True, exist_ok=True)
    return d


def cleanup_user_dir(user_id: int) -> None:
    shutil.rmtree(WORK_ROOT / str(user_id), ignore_errors=True)


def parse_page_numbers(spec: str, total: int) -> List[int]:
    pages = set()
    for part in spec.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-")
            a, b = int(a), int(b)
            if a > b:
                a, b = b, a
            pages.update(range(a, b + 1))
        else:
            pages.add(int(part))
    for p in pages:
        if p < 1 or p > total:
            raise ValueError(f"رقم الصفحة {p} غير موجود (الملف فيه {total} صفحة).")
    return sorted(pages)


def parse_ranges_list(spec: str, total: int) -> List[Tuple[int, int]]:
    groups = []
    for part in spec.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-")
            a, b = int(a), int(b)
        else:
            a = b = int(part)
        if a < 1 or b > total or a > b:
            raise ValueError(f"النطاق {part} غير صالح (الملف فيه {total} صفحة).")
        groups.append((a, b))
    return groups


def _split_long_line(line: str, size: int) -> List[str]:
    if len(line) <= size:
        return [line]
    parts, current = [], ""
    for word in line.split(" "):
        candidate = (current + " " + word).strip() if current else word
        if len(candidate) > size:
            if current:
                parts.append(current)
            while len(word) > size:
                parts.append(word[:size])
                word = word[size:]
            current = word
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts


def chunk_text(text: str, size: int) -> List[str]:
    chunks, current = [], ""
    for line in text.split("\n"):
        for sub in _split_long_line(line, size):
            if len(current) + len(sub) + 1 > size:
                if current:
                    chunks.append(current)
                current = sub
            else:
                current = current + "\n" + sub if current else sub
    if current:
        chunks.append(current)
    return chunks or [text[:size]]


def extract_text_from_pdf(path) -> str:
    reader = PdfReader(str(path))
    text = "\n".join((page.extract_text() or "") for page in reader.pages)
    if text.strip():
        return text
    try:
        images = convert_from_path(str(path), dpi=200)
    except Exception as e:
        raise ValueError(f"تعذّر تحويل الملف لصور للقراءة الضوئية: {e}\nتأكد من تثبيت poppler-utils.")
    ocr_parts = []
    for img in images:
        try:
            ocr_parts.append(pytesseract.image_to_string(img, lang="ara+eng"))
        except Exception as e:
            if "tesseract" in str(e).lower():
                raise ValueError(TESSERACT_MISSING_MSG)
            raise
    return "\n".join(ocr_parts)


def make_overlay_page(width: float, height: float, draw_fn):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(width, height))
    draw_fn(c, width, height)
    c.save()
    buf.seek(0)
    return PdfReader(buf).pages[0]


_ARABIC_FONT_REGISTERED = {"regular": False, "handwriting": False}


def ensure_arabic_font(kind: str = "regular") -> str:
    path = FONT_REGULAR if kind == "regular" else FONT_HANDWRITING
    font_name = "ArFontRegular" if kind == "regular" else "ArFontHandwriting"
    if not path.exists():
        raise ValueError(
            f"⚠️ ملف الخط العربي غير موجود: {path}\n"
            "نزّل خطاً عربياً مجانياً بصيغة TTF (مثل Amiri أو Aref Ruqaa من Google Fonts) "
            f"وضعه في هذا المسار باسم {path.name}."
        )
    if not _ARABIC_FONT_REGISTERED[kind]:
        pdfmetrics.registerFont(TTFont(font_name, str(path)))
        _ARABIC_FONT_REGISTERED[kind] = True
    return font_name


def render_arabic_text_pdf(text: str, out_path, font_kind: str = "regular"):
    font_name = ensure_arabic_font(font_kind)
    width, height = A4
    margin = 50
    font_size = 16
    line_height = font_size * 1.5
    c = canvas.Canvas(str(out_path), pagesize=A4)
    c.setFont(font_name, font_size)
    max_width = width - 2 * margin
    y = height - margin

    def new_page():
        nonlocal y
        c.showPage()
        c.setFont(font_name, font_size)
        y = height - margin

    for para in text.split("\n"):
        words = para.split(" ") if para else [""]
        line = ""
        for word in words:
            test_line = (line + " " + word).strip()
            if test_line and pdfmetrics.stringWidth(
                get_display(arabic_reshaper.reshape(test_line)), font_name, font_size
            ) <= max_width or not line:
                line = test_line
            else:
                c.drawRightString(width - margin, y, get_display(arabic_reshaper.reshape(line)))
                y -= line_height
                if y < margin:
                    new_page()
                line = word
        if line:
            c.drawRightString(width - margin, y, get_display(arabic_reshaper.reshape(line)))
            y -= line_height
            if y < margin:
                new_page()
    c.save()


# ----------------------------------------------------------------------
# دوال المعالجة (Processors)
# ----------------------------------------------------------------------

def split_processor(user_dir, c):
    reader = PdfReader(str(c["file"]))
    total = len(reader.pages)
    spec = c["spec"].strip()
    outputs = []
    if spec.replace(" ", "").isdigit():
        n = int(spec)
        if n <= 0:
            raise ValueError("عدد الصفحات يجب أن يكون أكبر من صفر.")
        part = 1
        for start in range(0, total, n):
            end = min(start + n, total)
            writer = PdfWriter()
            for p in range(start, end):
                writer.add_page(reader.pages[p])
            out = user_dir / f"part_{part}.pdf"
            with open(out, "wb") as f:
                writer.write(f)
            outputs.append((out, f"الجزء {part} (صفحات {start+1}-{end})"))
            part += 1
    else:
        for i, (a, b) in enumerate(parse_ranges_list(spec, total), 1):
            writer = PdfWriter()
            for p in range(a - 1, b):
                writer.add_page(reader.pages[p])
            out = user_dir / f"part_{i}.pdf"
            with open(out, "wb") as f:
                writer.write(f)
            outputs.append((out, f"الجزء {i} (صفحات {a}-{b})"))
    return outputs


def merge_processor(user_dir, c):
    files = c["files"]
    if len(files) < 2:
        raise ValueError("يجب إرسال ملفين على الأقل للدمج.")
    writer = PdfWriter()
    for f in files:
        reader = PdfReader(str(f))
        for page in reader.pages:
            writer.add_page(page)
    out = user_dir / "merged.pdf"
    with open(out, "wb") as fh:
        writer.write(fh)
    return [(out, f"✅ تم دمج {len(files)} ملفات")]


def merge_pages_processor(user_dir, c):
    files = c["files"]
    readers = [PdfReader(str(f)) for f in files]
    writer = PdfWriter()
    groups = c["spec"].replace(" ", "").split(";")
    for g in groups:
        if not g:
            continue
        if ":" not in g:
            raise ValueError(f"صيغة غير صحيحة: {g}\nاستخدم: رقم_الملف:الصفحات (مثلاً 1:1-3)")
        idx_str, rng = g.split(":")
        idx = int(idx_str)
        if idx < 1 or idx > len(readers):
            raise ValueError(f"رقم الملف {idx} غير موجود (عدد الملفات: {len(readers)}).")
        reader = readers[idx - 1]
        for p in parse_page_numbers(rng, len(reader.pages)):
            writer.add_page(reader.pages[p - 1])
    out = user_dir / "merged_pages.pdf"
    with open(out, "wb") as fh:
        writer.write(fh)
    return [(out, "✅ تم دمج الصفحات المحددة")]


def delete_pages_processor(user_dir, c):
    reader = PdfReader(str(c["file"]))
    total = len(reader.pages)
    to_delete = set(parse_page_numbers(c["pages"], total))
    writer = PdfWriter()
    kept = 0
    for i, page in enumerate(reader.pages, 1):
        if i not in to_delete:
            writer.add_page(page)
            kept += 1
    if kept == 0:
        raise ValueError("لا يمكن حذف كل صفحات الملف!")
    out = user_dir / "result.pdf"
    with open(out, "wb") as fh:
        writer.write(fh)
    return [(out, "✅ تم حذف الصفحات")]


def append_pages_processor(user_dir, c):
    reader = PdfReader(str(c["base"]))
    total = len(reader.pages)
    try:
        page_number = int(str(c["page"]).strip())
    except ValueError:
        raise ValueError("رقم الصفحة يجب أن يكون رقماً صحيحاً.")
    if page_number < 1 or page_number > total + 1:
        raise ValueError(f"رقم الصفحة يجب أن يكون بين 1 و {total + 1}.")

    image_path = Path(c["image"])
    if image_path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
        raise ValueError("يجب إرسال صورة بصيغة PNG أو JPG أو JPEG أو BMP أو WEBP.")
    img = Image.open(image_path).convert("RGB")
    tmp_pdf = user_dir / "_inserted_image.pdf"
    img.save(tmp_pdf, "PDF")
    image_page = PdfReader(str(tmp_pdf)).pages[0]

    writer = PdfWriter()
    insert_index = page_number - 1
    for index, page in enumerate(reader.pages):
        if index == insert_index:
            writer.add_page(image_page)
        writer.add_page(page)
    if insert_index == total:
        writer.add_page(image_page)

    out = user_dir / "appended.pdf"
    with open(out, "wb") as fh:
        writer.write(fh)
    return [(out, f"✅ تمت إضافة الصورة في الصفحة {page_number}")]


def img2pdf_processor(user_dir, c):
    images = c["images"]
    if not images:
        raise ValueError("لم يتم استلام صور.")
    pil_images = [Image.open(p).convert("RGB") for p in images]
    out = user_dir / "images.pdf"
    pil_images[0].save(out, save_all=True, append_images=pil_images[1:])
    return [(out, f"✅ تم تحويل {len(images)} صورة إلى PDF")]


def pdf2img_processor(user_dir, c):
    try:
        images = convert_from_path(str(c["file"]), dpi=150)
    except Exception as e:
        raise ValueError(f"تعذّر تحويل الملف لصور: {e}\nتأكد من تثبيت poppler-utils.")
    zpath = user_dir / "pages.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        for i, img in enumerate(images, 1):
            imgpath = user_dir / f"page_{i}.png"
            img.save(imgpath, "PNG")
            zf.write(imgpath, arcname=f"page_{i}.png")
    return [(zpath, f"✅ {len(images)} صفحة (ZIP)")]


def text2pdf_processor(user_dir, c):
    out = user_dir / "text.pdf"
    render_arabic_text_pdf(c["text"], out, "regular")
    return [(out, "📄 تم تحويل النص إلى PDF")]


def text2handwriting_processor(user_dir, c):
    out = user_dir / "handwriting.pdf"
    render_arabic_text_pdf(c["text"], out, "handwriting")
    return [(out, "✍️ تم تحويل النص إلى خط يدوي")]


def add_border_processor(user_dir, c):
    reader = PdfReader(str(c["file"]))
    writer = PdfWriter()
    for page in reader.pages:
        w, h = float(page.mediabox.width), float(page.mediabox.height)

        def draw(cv, w, h):
            margin = 15
            cv.setLineWidth(3)
            cv.rect(margin, margin, w - 2 * margin, h - 2 * margin)

        page.merge_page(make_overlay_page(w, h, draw))
        writer.add_page(page)
    out = user_dir / "bordered.pdf"
    with open(out, "wb") as fh:
        writer.write(fh)
    return [(out, "✅ تم إضافة الإطار")]


def page_numbers_processor(user_dir, c):
    reader = PdfReader(str(c["file"]))
    total = len(reader.pages)
    writer = PdfWriter()
    for i, page in enumerate(reader.pages, 1):
        w, h = float(page.mediabox.width), float(page.mediabox.height)

        def draw(cv, w, h, i=i, total=total):
            cv.setFont("Helvetica", 10)
            cv.drawCentredString(w / 2, 20, f"{i} / {total}")

        page.merge_page(make_overlay_page(w, h, draw))
        writer.add_page(page)
    out = user_dir / "numbered.pdf"
    with open(out, "wb") as fh:
        writer.write(fh)
    return [(out, "✅ تم ترقيم الصفحات")]


def reorder_processor(user_dir, c):
    reader = PdfReader(str(c["file"]))
    total = len(reader.pages)
    order = [int(x) for x in c["order"].replace(" ", "").split(",") if x]
    if sorted(order) != list(range(1, total + 1)):
        raise ValueError(f"يجب إدخال كل صفحات الملف ({total} صفحة) مرة واحدة بالترتيب الجديد.")
    writer = PdfWriter()
    for p in order:
        writer.add_page(reader.pages[p - 1])
    out = user_dir / "reordered.pdf"
    with open(out, "wb") as fh:
        writer.write(fh)
    return [(out, "✅ تم إعادة ترتيب الصفحات")]


def rename_processor(user_dir, c):
    path = Path(c["file"])
    new_name = re.sub(r'[\\/*?:"<>|]', "_", c["new_name"].strip())
    out = user_dir / f"{new_name}{path.suffix}"
    shutil.copy(path, out)
    return [(out, f"✅ تم تغيير الاسم إلى: {out.name}")]


def lock_processor(user_dir, c):
    reader = PdfReader(str(c["file"]))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt(c["password"])
    out = user_dir / "locked.pdf"
    with open(out, "wb") as fh:
        writer.write(fh)
    return [(out, "🔒 تم قفل الملف")]


def unlock_processor(user_dir, c):
    reader = PdfReader(str(c["file"]))
    if reader.is_encrypted:
        try:
            result = reader.decrypt(c["password"])
        except Exception:
            result = 0
        if not result:
            raise ValueError("❌ كلمة السر غير صحيحة.")
    writer = PdfWriter()
    try:
        for page in reader.pages:
            writer.add_page(page)
    except Exception:
        raise ValueError("❌ كلمة السر غير صحيحة أو الملف تالف.")
    out = user_dir / "unlocked.pdf"
    with open(out, "wb") as fh:
        writer.write(fh)
    return [(out, "🔓 تم فتح قفل الملف")]


def compress_processor(user_dir, c):
    path = c["file"]
    out = user_dir / "compressed.pdf"
    try:
        subprocess.run(
            ["gs", "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.4", "-dPDFSETTINGS=/screen",
             "-dNOPAUSE", "-dQUIET", "-dBATCH", f"-sOutputFile={out}", str(path)],
            check=True, capture_output=True,
        )
    except FileNotFoundError:
        raise ValueError("⚠️ Ghostscript غير مثبت.\nثبّته: sudo apt install ghostscript")
    except subprocess.CalledProcessError as e:
        raise ValueError(f"فشل الضغط: {e.stderr.decode(errors='ignore')[:200]}")
    before, after = os.path.getsize(path), os.path.getsize(out)
    return [(out, f"📦 تم الضغط: {before//1024}KB → {after//1024}KB")]


def watermark_processor(user_dir, c):
    text = c["text"]
    try:
        font_name = ensure_arabic_font("regular")
        reshaped = get_display(arabic_reshaper.reshape(text))
    except ValueError:
        font_name, reshaped = "Helvetica", text
    reader = PdfReader(str(c["file"]))
    writer = PdfWriter()
    for page in reader.pages:
        w, h = float(page.mediabox.width), float(page.mediabox.height)

        def draw(cv, w, h):
            cv.saveState()
            cv.translate(w / 2, h / 2)
            cv.rotate(45)
            try:
                cv.setFillAlpha(0.25)
            except Exception:
                pass
            cv.setFillColorRGB(0.5, 0.5, 0.5)
            cv.setFont(font_name, 40)
            cv.drawCentredString(0, 0, reshaped)
            cv.restoreState()

        page.merge_page(make_overlay_page(w, h, draw))
        writer.add_page(page)
    out = user_dir / "watermarked.pdf"
    with open(out, "wb") as fh:
        writer.write(fh)
    return [(out, "✅ تم إضافة العلامة المائية")]


def ocr_image_processor(user_dir, c):
    try:
        img = Image.open(c["image"])
        text = pytesseract.image_to_string(img, lang="ara+eng")
    except Exception as e:
        if "tesseract" in str(e).lower():
            raise ValueError(TESSERACT_MISSING_MSG)
        raise
    out = user_dir / "extracted_text.txt"
    out.write_text(text.strip() or "(لم يتم العثور على نص واضح في الصورة)", encoding="utf-8")
    return [(out, "📝 النص المستخرج")]


def extract_text_processor(user_dir, c):
    text = extract_text_from_pdf(c["file"])
    out = user_dir / "extracted_text.txt"
    out.write_text(text.strip() or "(لا يوجد نص)", encoding="utf-8")
    return [(out, "📝 النص المستخرج")]


def rotate_processor(user_dir, c):
    angle = c["angle"].strip()
    if angle not in ("90", "180", "270", "-90"):
        raise ValueError("الزاوية يجب أن تكون 90 أو 180 أو 270.")
    angle = int(angle)
    reader = PdfReader(str(c["file"]))
    writer = PdfWriter()
    for page in reader.pages:
        page.rotate(angle)
        writer.add_page(page)
    out = user_dir / "rotated.pdf"
    with open(out, "wb") as fh:
        writer.write(fh)
    return [(out, f"🔄 تم تدوير الصفحات {angle}°")]


def translate_processor(user_dir, c):
    lang = c["lang"].strip()
    source = c["source"]
    text = extract_text_from_pdf(source[1]) if source[0] == "pdf" else source[1]
    if not text.strip():
        raise ValueError("لا يوجد نص لترجمته.")
    translator = GoogleTranslator(source="auto", target=lang)
    translated = "\n".join(translator.translate(chunk) for chunk in chunk_text(text, 4000))
    out = user_dir / "translated.txt"
    out.write_text(translated, encoding="utf-8")
    return [(out, f"🌐 الترجمة إلى {lang}")]


def any2pdf_processor(user_dir, c):
    path = Path(c["file"])
    ext = path.suffix.lower()
    if ext == ".pdf":
        return [(path, "ℹ️ الملف أصلاً PDF")]
    if ext in (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif"):
        img = Image.open(path).convert("RGB")
        out = user_dir / f"{path.stem}.pdf"
        img.save(out)
        return [(out, "✅ تم التحويل إلى PDF")]
    try:
        subprocess.run(
            ["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(user_dir), str(path)],
            check=True, capture_output=True, timeout=120,
        )
    except FileNotFoundError:
        raise ValueError("⚠️ LibreOffice غير مثبت.\nثبّته: sudo apt install libreoffice")
    except subprocess.CalledProcessError as e:
        raise ValueError(f"فشل التحويل: {e.stderr.decode(errors='ignore')[:200]}")
    result = user_dir / f"{path.stem}.pdf"
    if not result.exists():
        raise ValueError("فشل التحويل، تأكد أن نوع الملف مدعوم.")
    return [(result, "✅ تم التحويل إلى PDF")]


PROCESSORS = {
    "split": split_processor,
    "merge": merge_processor,
    "merge_pages": merge_pages_processor,
    "delete_pages": delete_pages_processor,
    "append_pages": append_pages_processor,
    "img2pdf": img2pdf_processor,
    "pdf2img": pdf2img_processor,
    "text2pdf": text2pdf_processor,
    "text2handwriting": text2handwriting_processor,
    "add_border": add_border_processor,
    "page_numbers": page_numbers_processor,
    "reorder": reorder_processor,
    "rename": rename_processor,
    "lock": lock_processor,
    "unlock": unlock_processor,
    "compress": compress_processor,
    "watermark": watermark_processor,
    "ocr_image": ocr_image_processor,
    "extract_text": extract_text_processor,
    "rotate": rotate_processor,
    "translate": translate_processor,
    "any2pdf": any2pdf_processor,
}


# ----------------------------------------------------------------------
# دوال التحميل من تيليجرام
# ----------------------------------------------------------------------

async def download_document(update: Update, dest_dir: Path) -> Path:
    doc = update.message.document
    if doc.file_size and doc.file_size > MAX_TELEGRAM_FILE_MB * 1024 * 1024:
        raise ValueError(f"حجم الملف ({doc.file_size // 1024 // 1024}MB) أكبر من الحد ({MAX_TELEGRAM_FILE_MB}MB).")
    filename = doc.file_name or f"file_{doc.file_unique_id}"
    dest = dest_dir / filename
    tg_file = await doc.get_file()
    await tg_file.download_to_drive(str(dest))
    return dest


async def download_photo(update: Update, dest_dir: Path) -> Path:
    photo = update.message.photo[-1]
    if photo.file_size and photo.file_size > MAX_TELEGRAM_FILE_MB * 1024 * 1024:
        raise ValueError(f"حجم الصورة ({photo.file_size // 1024 // 1024}MB) أكبر من الحد ({MAX_TELEGRAM_FILE_MB}MB).")
    dest = dest_dir / f"photo_{photo.file_unique_id}.jpg"
    tg_file = await photo.get_file()
    await tg_file.download_to_drive(str(dest))
    return dest


# ----------------------------------------------------------------------
# معالجات تيليجرام
# ----------------------------------------------------------------------

WELCOME_TEXT = (
    "📂 بوت إدارة وتحويل الملفات الشامل\n\n"
    "مرحباً بك 👋\n\n"
    "✨ يوفر لك هذا البوت مجموعة متكاملة من الأدوات:\n\n"
    "🔹 دمج وتقسيم ملفات PDF\n"
    "🔹 حذف وإضافة وإعادة ترتيب الصفحات\n"
    "🔹 تحويل الصور إلى PDF والعكس\n"
    "🔹 استخراج النصوص من الصور والمستندات (OCR)\n"
    "🔹 إضافة العلامات المائية وترقيم الصفحات\n"
    "🔹 ضغط الملفات وحمايتها بكلمات مرور\n"
    "🔹 تحويل النص إلى صوت وترجمة المستندات\n"
    "🔹 الدردشة مع ملفات PDF بالذكاء الاصطناعي\n\n"
    "⚡ سرعة في التنفيذ\n"
    "🔒 خصوصية وأمان\n"
    "🌍 دعم كامل للغة العربية\n\n"
    "اختر من القائمة أدناه للبدء 👇"
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    logger.info("Received /start: user_id=%s chat_id=%s",
                update.effective_user.id if update.effective_user else None,
                update.effective_chat.id if update.effective_chat else None)
    context.user_data.clear()
    reset_user_dir(update.effective_user.id)
    await update.message.reply_text(
        WELCOME_TEXT,
        reply_markup=ReplyKeyboardMarkup(MENU_BUTTONS, resize_keyboard=True),
    )
    return ConversationHandler.END


async def cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    cleanup_user_dir(update.effective_user.id)
    context.user_data.clear()
    await update.message.reply_text(
        "تم الإلغاء. اختر عملية جديدة:",
        reply_markup=ReplyKeyboardMarkup(MENU_BUTTONS, resize_keyboard=True),
    )
    return ConversationHandler.END


async def handle_menu_selection(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text
    action = MENU_MAP[text]
    reset_user_dir(update.effective_user.id)
    context.user_data.clear()
    context.user_data["action"] = action
    context.user_data["step_index"] = 0
    context.user_data["collected"] = {}
    first_prompt = ACTIONS[action]["steps"][0]["prompt"]
    await update.message.reply_text(f"✅ اخترت: {text}\n\n{first_prompt}")
    return PROCESSING


def _action_steps(context):
    action = context.user_data["action"]
    return action, ACTIONS[action]["steps"], context.user_data["collected"]


async def process_step(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    action, steps, collected = _action_steps(context)
    idx = context.user_data["step_index"]
    step = steps[idx]
    kind, key, prompt = step["kind"], step["key"], step["prompt"]
    user_dir = get_user_dir(update.effective_user.id)
    msg = update.message

    if msg.text and msg.text.strip() == "/done":
        if kind in MULTI_KINDS:
            if not collected.get(key):
                await msg.reply_text("⚠️ لم تُرسل أي ملف بعد. أرسل ملفاً أولاً أو /cancel للإلغاء.")
                return PROCESSING
            context.user_data["step_index"] += 1
            return await _advance(update, context)
        await msg.reply_text("ℹ️ هذه الخطوة لا تحتاج /done، فقط أكمل الإرسال.")
        return PROCESSING

    try:
        if kind == "document":
            if not msg.document:
                await msg.reply_text("⚠️ من فضلك أرسل ملف PDF.\n\n" + prompt)
                return PROCESSING
            collected[key] = await download_document(update, user_dir)
            context.user_data["step_index"] += 1

        elif kind == "multi_document":
            if not msg.document:
                await msg.reply_text("⚠️ أرسل ملف PDF، أو /done لإنهاء الإرسال.")
                return PROCESSING
            path = await download_document(update, user_dir)
            collected.setdefault(key, []).append(path)
            await msg.reply_text(f"✅ تم استقبال الملف ({len(collected[key])}). أرسل ملفاً آخر أو /done.")
            return PROCESSING

        elif kind == "multi_mixed":
            if msg.document:
                path = await download_document(update, user_dir)
            elif msg.photo:
                path = await download_photo(update, user_dir)
            else:
                await msg.reply_text("⚠️ أرسل ملف أو صورة، أو /done.")
                return PROCESSING
            collected.setdefault(key, []).append(path)
            await msg.reply_text(f"✅ تم الاستقبال ({len(collected[key])}). أرسل عنصراً آخر أو /done.")
            return PROCESSING

        elif kind == "multi_photo_or_doc":
            if msg.photo:
                path = await download_photo(update, user_dir)
            elif msg.document and (msg.document.mime_type or "").startswith("image/"):
                path = await download_document(update, user_dir)
            else:
                await msg.reply_text("⚠️ أرسل صورة، أو /done.")
                return PROCESSING
            collected.setdefault(key, []).append(path)
            await msg.reply_text("✅ تم استلام الصورة.\nارسل /done للتحويل أو مزيد من الصور.")
            return PROCESSING

        elif kind == "photo_or_doc_image":
            if msg.photo:
                collected[key] = await download_photo(update, user_dir)
            elif msg.document and (msg.document.mime_type or "").startswith("image/"):
                collected[key] = await download_document(update, user_dir)
            else:
                await msg.reply_text("⚠️ من فضلك أرسل صورة.")
                return PROCESSING
            context.user_data["step_index"] += 1

        elif kind == "text":
            if not msg.text:
                await msg.reply_text("⚠️ من فضلك أرسل نصاً.\n\n" + prompt)
                return PROCESSING
            collected[key] = msg.text.strip()
            context.user_data["step_index"] += 1

        elif kind == "mixed_text_or_doc":
            if msg.document:
                collected[key] = ("pdf", await download_document(update, user_dir))
            elif msg.text:
                collected[key] = ("text", msg.text.strip())
            else:
                await msg.reply_text("⚠️ أرسل نصاً أو ملف PDF.\n\n" + prompt)
                return PROCESSING
            context.user_data["step_index"] += 1

        else:
            await msg.reply_text("⚠️ نوع خطوة غير معروف.")
            return ConversationHandler.END

    except ValueError as e:
        await msg.reply_text(f"⚠️ {e}")
        return PROCESSING
    except Exception as e:
        logger.exception("download error")
        await msg.reply_text(f"⚠️ تعذّر استقبال الملف: {e}\nحاول مرة ثانية، أو أرسل /cancel.")
        return PROCESSING

    return await _advance(update, context)


async def _advance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    action, steps, collected = _action_steps(context)
    idx = context.user_data["step_index"]
    if idx >= len(steps):
        return await finalize_action(update, context)
    await update.message.reply_text(steps[idx]["prompt"])
    return PROCESSING


async def _send_document(update: Update, path, caption: str):
    with open(path, "rb") as f:
        await update.message.reply_document(document=f, filename=Path(path).name, caption=caption)


async def _cleanup_after_processing(task, user_id: int) -> None:
    try:
        await task
    except Exception:
        logger.exception("background processor finished with an error after timeout")
    finally:
        cleanup_user_dir(user_id)


async def _send_with_retry(coro_fn, retries: int = 3):
    last_err = None
    for attempt in range(retries + 1):
        try:
            return await coro_fn()
        except (TimedOut, NetworkError) as e:
            last_err = e
            delay = min(2 ** attempt, 8)
            logger.warning("Telegram send failed (attempt %s/%s): %s", attempt + 1, retries + 1, e)
            if attempt < retries:
                await asyncio.sleep(delay)
        except Exception:
            raise
    raise last_err


async def finalize_action(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    action, _, collected = _action_steps(context)
    user_dir = get_user_dir(update.effective_user.id)

    if action == "tts":
        return await _do_tts(update, context, collected, user_dir)
    if action == "chat":
        return await _start_chat(update, context, collected)

    processor_task = asyncio.create_task(
        asyncio.to_thread(PROCESSORS[action], user_dir, collected)
    )
    deferred_cleanup = False
    try:
        outputs = await asyncio.wait_for(
            asyncio.shield(processor_task),
            timeout=PROCESS_TIMEOUT_SECONDS,
        )

        if action in TEXT_AS_MESSAGE_ACTIONS:
            path, _caption = outputs[0]
            text = Path(path).read_text(encoding="utf-8").strip() or "(لا يوجد نص)"
            if len(text) <= 12000:
                for chunk in chunk_text(text, 4000):
                    await _send_with_retry(lambda chunk=chunk: update.message.reply_text(chunk))
            else:
                await _send_with_retry(lambda path=path: _send_document(
                    update, path, "📝 النص طويل، تم إرساله كملف."
                ))
        else:
            for path, caption in outputs:
                await _send_with_retry(lambda path=path, caption=caption: _send_document(update, path, caption))

        await _send_with_retry(lambda: update.message.reply_text(
            "✅ تم! اختر عملية جديدة 👇",
            reply_markup=ReplyKeyboardMarkup(MENU_BUTTONS, resize_keyboard=True),
        ))
    except asyncio.TimeoutError:
        deferred_cleanup = True
        logger.error("Processing timeout for action=%s", action)
        await update.message.reply_text("⏱️ استغرقت العملية وقتاً أطول. حاول بملف أصغر أو /start.")
    except ValueError as e:
        await update.message.reply_text(f"❌ {e}")
    except Exception as e:
        logger.exception("processing error")
        await update.message.reply_text(f"❌ حدث خطأ غير متوقع: {e}")
    finally:
        context.user_data.clear()
        if deferred_cleanup:
            asyncio.create_task(_cleanup_after_processing(processor_task, update.effective_user.id))
        else:
            cleanup_user_dir(update.effective_user.id)
    return ConversationHandler.END


async def _do_tts(update, context, collected, user_dir) -> int:
    if edge_tts is None:
        await update.message.reply_text("⚠️ مكتبة edge-tts غير مثبتة. شغّل: pip install edge-tts")
        cleanup_user_dir(update.effective_user.id)
        context.user_data.clear()
        return ConversationHandler.END
    out = user_dir / "speech.mp3"
    try:
        communicate = edge_tts.Communicate(collected["text"], voice="ar-SA-HamedNeural")
        await communicate.save(str(out))
        with open(out, "rb") as f:
            await update.message.reply_voice(voice=f, caption="🎙️ الصوت جاهز")
        await _send_with_retry(lambda: update.message.reply_text(
            "✅ تم! اختر عملية جديدة 👇", reply_markup=ReplyKeyboardMarkup(MENU_BUTTONS, resize_keyboard=True)
        ))
    except Exception as e:
        logger.exception("tts error")
        await update.message.reply_text(f"❌ تعذّر إنشاء الصوت: {e}")
    finally:
        context.user_data.clear()
        cleanup_user_dir(update.effective_user.id)
    return ConversationHandler.END


async def _start_chat(update, context, collected) -> int:
    try:
        text = await asyncio.to_thread(extract_text_from_pdf, collected["file"])
    except ValueError as e:
        await update.message.reply_text(f"❌ {e}")
        cleanup_user_dir(update.effective_user.id)
        context.user_data.clear()
        return ConversationHandler.END
    context.user_data["chat_text"] = text[:15000]
    context.user_data["chat_history"] = []
    await update.message.reply_text("💬 تم تحميل الملف! اسألني أي شيء عن محتواه.\nأرسل /done لإنهاء الدردشة.")
    return CHATTING


async def chat_step(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.message.text and update.message.text.strip() == "/done":
        cleanup_user_dir(update.effective_user.id)
        context.user_data.clear()
        await update.message.reply_text(
            "تم إنهاء الدردشة.", reply_markup=ReplyKeyboardMarkup(MENU_BUTTONS, resize_keyboard=True)
        )
        return ConversationHandler.END

    if not update.message.text:
        await update.message.reply_text("⚠️ أرسل سؤالك كنص.")
        return CHATTING

    if anthropic is None or not ANTHROPIC_API_KEY:
        await update.message.reply_text(
            "⚠️ ميزة الدردشة تحتاج ANTHROPIC_API_KEY ومكتبة anthropic (pip install anthropic)."
        )
        return CHATTING

    question = update.message.text.strip()
    history = context.user_data["chat_history"]
    file_text = context.user_data["chat_text"]

    def call_claude():
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            system=f"أنت مساعد يجاوب بالعربي بالاعتماد على محتوى الملف التالي فقط:\n\n{file_text}",
            messages=history + [{"role": "user", "content": question}],
        )
        return resp.content[0].text

    try:
        answer = await asyncio.to_thread(call_claude)
    except Exception as e:
        logger.exception("claude error")
        await update.message.reply_text(f"❌ تعذّر الحصول على رد: {e}")
        return CHATTING

    history.append({"role": "user", "content": question})
    history.append({"role": "assistant", "content": answer})
    await update.message.reply_text(answer)
    return CHATTING


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Unhandled exception", exc_info=context.error)
    try:
        if isinstance(update, Update) and update.effective_message:
            await update.effective_message.reply_text("⚠️ حدث خطأ غير متوقع. حاول مرة أخرى أو /start.")
    except Exception:
        pass


# ----------------------------------------------------------------------
# نقطة التشغيل
# ----------------------------------------------------------------------

def build_application() -> Application:
    """يبني تطبيقاً جديداً عند كل محاولة تشغيل لضمان تنظيف الاتصال القديم."""
    # فصل اتصال polling عن اتصال الردود لمنع تأخر الاستجابة.
    # مع اتصال مشترك، طلب getUpdates الطويل (30 ثانية) يحجز الـ pool
    # ويجعل رد /start بسيط ينتظر خلفه.
    reply_request = HTTPXRequest(
        connection_pool_size=8,
        connect_timeout=10,
        read_timeout=20,
        write_timeout=20,
        pool_timeout=5,
        media_write_timeout=120,
    )
    updates_request = HTTPXRequest(
        connection_pool_size=2,
        connect_timeout=10,
        read_timeout=40,
        write_timeout=20,
        pool_timeout=5,
    )
    builder = (
        Application.builder()
        .token(BOT_TOKEN)
        .request(reply_request)
        .get_updates_request(updates_request)
    )
    if BOT_API_SERVER:
        builder = builder.base_url(f"{BOT_API_SERVER}/bot").base_file_url(f"{BOT_API_SERVER}/file/bot")
        if LOCAL_MODE:
            builder = builder.local_mode(True)
        logger.info("Using local Bot API server at %s", BOT_API_SERVER)

    app = builder.build()
    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            MessageHandler(filters.Regex(ENTRY_PATTERN), handle_menu_selection),
        ],
        states={
            PROCESSING: [
                CommandHandler("done", process_step),
                MessageHandler(filters.ALL & ~filters.COMMAND, process_step),
            ],
            CHATTING: [
                CommandHandler("done", chat_step),
                MessageHandler(filters.ALL & ~filters.COMMAND, chat_step),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_cmd), CommandHandler("start", start)],
    )
    app.add_handler(conv_handler)
    app.add_error_handler(error_handler)
    return app


def main() -> None:
    if not BOT_TOKEN:
        sys.exit("❌ متغير البيئة BOT_TOKEN غير معرّف. شغّل: export BOT_TOKEN='التوكن'")

    # قفل نسخة واحدة لمنع Conflict من تيليجرام عند تشغيل نسختين.
    # هذا سبب شائع لعدم استجابة البوت!
    lock_file = LOCK_FILE.open("w")
    try:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("❌ توجد نسخة أخرى من البوت تعمل بالفعل. أوقفها أولاً.")

    # run_polling يعالج انقطاعات الشبكة المؤقتة داخلياً. هذه الحلقة
    # تعيد بناء التطبيق إذا توقف الـ polling بشكل غير متوقع.
    while True:
        try:
            app = build_application()
            logger.info("Bot polling is starting")
            app.run_polling(
                allowed_updates=Update.ALL_TYPES,
                drop_pending_updates=False,
                poll_interval=1.0,
                timeout=20,
                bootstrap_retries=-1,
                close_loop=False,
                stop_signals=None,
            )
        except (KeyboardInterrupt, SystemExit):
            logger.info("Bot stopped by administrator")
            raise
        except (NetworkError, TimedOut):
            logger.exception("Telegram connection failed; restarting polling")
        except Exception:
            logger.exception("Polling stopped unexpectedly; restarting polling")
        else:
            logger.warning("Polling ended unexpectedly; restarting polling")

        time.sleep(POLLING_RESTART_DELAY_SECONDS)


if __name__ == "__main__":
    main()
