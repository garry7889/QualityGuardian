"""Apply versioned SQL files once, from the repository root."""

import asyncio

from tortoise import Tortoise, connections

from .database import BACKEND, connect, database_url


async def migrate(url: str) -> None:
    await connect(url)
    try:
        db = connections.get("default")
        folder = BACKEND / "storage" / "migrations" / db.capabilities.dialect
        scripts = sorted(folder.glob("*.sql"))
        if not scripts:
            raise ValueError("No migrations for this database")
        await db.execute_script(
            "CREATE TABLE IF NOT EXISTS guardian_migrations (version VARCHAR(128) PRIMARY KEY);"
        )
        applied = {
            r["version"] for r in await db.execute_query_dict("SELECT version FROM guardian_migrations")
        }
        for script in scripts:
            if script.name in applied:
                continue
            await db.execute_script(script.read_text(encoding="utf-8"))
            # Filenames come exclusively from the checked-in migration directory.
            param = "%s" if db.capabilities.dialect == "mysql" else "?"
            await db.execute_query(
                f"INSERT INTO guardian_migrations (version) VALUES ({param})", [script.name]
            )
            print(f"Applied {db.capabilities.dialect}/{script.name}")
    finally:
        await Tortoise.close_connections()


if __name__ == "__main__":
    asyncio.run(migrate(database_url()))
