"""Keep SQLite and MySQL migration numbers unique and in release order."""

import os

import pytest
from tortoise import Tortoise, connections

from backend.storage.database import BACKEND, connect
from backend.storage.migrate import migrate


def test_migration_sequence():
    root = BACKEND / "storage" / "migrations"
    sqlite, mysql = (
        sorted(p.name for p in (root / dialect).glob("*.sql")) for dialect in ("sqlite", "mysql")
    )
    assert sqlite == mysql
    assert sqlite[3:5] == ["004_us26_reviews.sql", "005_experiment_report.sql"]
    for number, name in enumerate(sqlite, 1):
        assert name.startswith(f"{number:03d}_"), name


@pytest.mark.asyncio
async def test_migrations_repeat_without_reapplying(tmp_path, capsys):
    url = os.environ.get("R1_TEST_MYSQL_URL") or f"sqlite://{tmp_path.as_posix()}/migrations.sqlite3"
    await migrate(url)
    capsys.readouterr()
    await migrate(url)
    assert "Applied " not in capsys.readouterr().out
    await connect(url)
    try:
        db = connections.get("default")
        folder = BACKEND / "storage" / "migrations" / db.capabilities.dialect
        rows = await db.execute_query_dict("SELECT version FROM guardian_migrations")
        assert {p.name for p in folder.glob("*.sql")} <= {r["version"] for r in rows}
        await db.execute_query("SELECT id FROM business_review LIMIT 0")
        await db.execute_query("SELECT id FROM experiment_report LIMIT 0")
    finally:
        await Tortoise.close_connections()
