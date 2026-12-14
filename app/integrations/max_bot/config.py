import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[3]

load_dotenv(BASE_DIR / ".env")

MAX_BOT_TOKEN = os.getenv("MAX_BOT_TOKEN", "").strip()

MAX_API_URL = os.getenv(
    "MAX_API_URL",
    "https://platform-api2.max.ru"
).rstrip("/")