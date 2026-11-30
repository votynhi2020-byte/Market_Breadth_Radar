
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

SSI_API_KEY = os.getenv("SSI_API_KEY")
SSI_API_SECRET = os.getenv("SSI_API_SECRET")

if not SSI_API_KEY or not SSI_API_SECRET:
    raise ValueError(
        "Thiếu SSI_API_KEY hoặc SSI_API_SECRET trong file .env"
    )
