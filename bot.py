import asyncio
import logging
import os
import re
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import yt_dlp
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application, CommandHandler, ContextTypes, MessageHandler, filters,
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
    r"(https?://(?:www\.|m\.|web\.)?"
    r"(?:youtube\.com|youtu\.be|facebook\.com|fb\.watch|instagram\.com)"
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
        "outtmpl": os.path.join(
            "downloads", "%(title).50s.%(ext)s"
        ),
        "format": "best[filesize<48M][ext=mp4]/best[filesize<48M]/best[ext=mp4]/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }
    
