import asyncio
import logging
import os
import re
import tempfile
import threading
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer

import yt_dlp
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# Logging setup
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

logger = logging.getLogger(__name__)

# Configuration from environment variables
BOT_TOKEN = os.environ.get("BOT_TOKEN")
PORT = int(os.environ.get("PORT", "10000"))

SUPPORTED_URL_PATTERN = re.compile(
    r"(https?://(?:www\.|m\.|web\.)?(?:youtube\.com|youtu\.be|facebook\.com|fb\.watch|instagram\.com)"
    r"/[^\s]+)",
    re.IGNORECASE,
)


# --- Keepalive HTTP Server for Render ---
class KeepAliveHandler(BaseHTTPRequestHandler):

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Bot is running!")

    def log_message(self, format, *args):
        # Silence noisy HTTP request logs
        return


def start_http_server():
    server = HTTPServer(("0.0.0.0", PORT), KeepAliveHandler)
    logger.info("Keepalive HTTP server listening on port %s", PORT)
    server.serve_forever()


# --- yt-dlp Helper ---
def download_video_sync(url: str, output_dir: str) -> tuple[str, str]:
    """Download video using yt-dlp and return (file_path, title)."""
    ydl_opts = {
        "outtmpl": os.path.join(output_dir, "%(title).50s.%(ext)s"),
        "format": "best[filesize<48M][ext=mp4]/best[filesize<48M]/best[ext=mp4]/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        file_path = ydl.prepare_filename(info)
        title = info.get("title", "video")
        return file_path, title


# --- Telegram Bot Handlers ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Hello! Send me a YouTube, Facebook, or Instagram link to download."
    )


async def handle_url(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if SUPPORTED_URL_PATTERN.match(text):
        status_message = await update.message.reply_text(
            "Downloading video... please wait."
        )
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                file_path, title = download_video_sync(text, temp_dir)

                await update.message.reply_chat_action("upload_video")
                with open(file_path, "rb") as video_file:
                    await update.message.reply_video(
                        video=video_file,
                        caption=f"Here is your video: {title}",
                    )
            await status_message.delete()
        except Exception as e:
            logger.error(f"Error handling URL {text}: {e}", exc_info=True)
            await status_message.edit_text("Failed to download or send video.")
    else:
        await update.message.reply_text(
            "Please send a valid YouTube, Facebook, or Instagram link."
        )


async def main():
    if not BOT_TOKEN:
        logger.error("BOT_TOKEN is not set!")
        return

    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_url)
    )

    await application.initialize()
    await application.start()
    await application.updater.start_polling()

    logger.info("Bot started successfully!")

    # Run keepalive server in background
    keepalive_thread = threading.Thread(target=start_http_server, daemon=True)
    keepalive_thread.start()

    # Keep alive until interrupted
    try:
        await asyncio.Event().wait()
    finally:
        await application.updater.stop()
        await application.stop()
        await application.shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        logger.critical("Bot failed to start or crashed!", exc_info=True)
        traceback.print_exc()
