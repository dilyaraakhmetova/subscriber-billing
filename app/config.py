import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def database_path() -> Path:
    url = os.getenv("DATABASE_URL", "sqlite:///data/billing-kzt.sqlite3")
    prefix = "sqlite:///"
    if not url.startswith(prefix) or url == prefix or url == prefix + ":memory:":
        raise ValueError("DATABASE_URL должна указывать на файл: sqlite:///data/billing-kzt.sqlite3")
    return ROOT / url.removeprefix(prefix)
