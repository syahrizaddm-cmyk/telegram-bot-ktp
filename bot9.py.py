import os
import re
import logging
import json
import requests
import datetime
import io
from PIL import Image

from telegram.ext import Application, MessageHandler, filters, ContextTypes, CallbackQueryHandler, PicklePersistence, CommandHandler
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from telegram.constants import ParseMode, ChatAction
from google import genai


# ================== KONFIGURASI ==================

TOKEN = os.getenv("TOKEN")
APPSCRIPT_URL = os.getenv("APPSCRIPT_URL")

GEMINI_API_KEYS = [
    os.getenv("GEMINI_API_KEY_1"),
    os.getenv("GEMINI_API_KEY_2"),
    os.getenv("GEMINI_API_KEY_3"),
    os.getenv("GEMINI_API_KEY_4"),
]


# ================== GEMINI ==================

def extract_data_with_gemini(image_file: io.BytesIO) -> dict:
    model = 'gemini-2.5-flash'

    for key in GEMINI_API_KEYS:
        if not key:
            continue

        try:
            temp_client = genai.Client(api_key=key)
            img = Image.open(image_file)

            prompt = """
            Anda adalah sistem ekstraksi data yang sangat akurat dari gambar KTP.
            Ekstrak: NIK, Nama, TTL, Status Perkawinan.
            Format JSON: "NIK", "Nama", "TTL", "Status Perkawinan".
            """

            response = temp_client.models.generate_content(
                model=model,
                contents=[prompt, img],
            )

            json_string = response.text.strip().replace("```json", "").replace("```", "")
            return json.loads(json_string)

        except Exception as e:
            logging.error(f"API gagal, coba key lain: {e}")
            continue

    return {"error": "Semua API gagal"}


# ================== LOGGING ==================

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

GLOBAL_SETTINGS = {}


# ================== HELPER ==================

def write_to_apps_script(data, contact, source):
    try:
        payload = {
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "contact_info": contact,
            "source": source,
            "nik": data.get('NIK'),
            "nama": data.get('Nama'),
            "ttl": data.get('TTL'),
            "status": data.get('Status Perkawinan')
        }

        requests.post(APPSCRIPT_URL, json=payload, timeout=10)
        return True
    except:
        return False


# ================== HANDLER ==================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Kirim foto KTP atau ketik /manual")


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    contact = context.user_data.get('phone')

    if not contact:
        await update.message.reply_text("Kirim nomor dulu")
        return

    await update.message.reply_text("⏳ Proses OCR...")

    file = await context.bot.get_file(update.message.photo[-1].file_id)
    buffer = io.BytesIO()
    await file.download_to_memory(buffer)
    buffer.seek(0)

    data = extract_data_with_gemini(buffer)

    if "error" in data:
        await update.message.reply_text("❌ Gagal OCR")
        return

    write_to_apps_script(data, contact, "OCR")

    await update.message.reply_text(f"✅ Data:\n{data}")


async def handle_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    phone = update.message.contact.phone_number
    context.user_data['phone'] = phone
    await update.message.reply_text("Nomor tersimpan")


async def manual(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Format:\nMANUAL: NIK; Nama; TTL; Status")


async def handle_manual(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text

    match = re.search(r'MANUAL:\s*(.+);(.+);(.+);(.+)', text)

    if not match:
        return

    data = {
        "NIK": match.group(1).strip(),
        "Nama": match.group(2).strip(),
        "TTL": match.group(3).strip(),
        "Status Perkawinan": match.group(4).strip()
    }

    write_to_apps_script(data, context.user_data.get('phone'), "MANUAL")

    await update.message.reply_text("✅ Data manual tersimpan")


# ================== MAIN ==================

def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("manual", manual))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.CONTACT, handle_contact))
    app.add_handler(MessageHandler(filters.TEXT & filters.Regex(r'^MANUAL:'), handle_manual))

    print("Bot jalan...")

    app.run_polling(poll_interval=3, timeout=20)


if __name__ == "__main__":
    main()