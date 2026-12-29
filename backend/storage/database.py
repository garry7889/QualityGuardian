import os
from pathlib import Path

from dotenv import load_dotenv
from tortoise import Tortoise
from tortoise.backends.base.config_generator import expand_db_url

BACKEND = Path(__file__).resolve().parents[1]


def database_url() -> str:
    load_dotenv(BACKEND / ".env")
    return os.getenv("DATABASE_URL", "sqlite://backend/guardian.sqlite3")


async def connect(url: str):
    db = expand_db_url(url)
    key_file = os.getenv("MYSQL_PUBLIC_KEY")
    if url.startswith("mysql://") and key_file:
        db["credentials"]["server_public_key"] = Path(key_file).read_bytes()
    await Tortoise.init(
        config={
            "connections": {"default": db},
            "apps": {"models": {"models": ["backend.storage.models"]}},
        }
    )
