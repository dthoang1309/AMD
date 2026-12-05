import re
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from common import config

MIGRATIONS_ROOT = Path(__file__).resolve().parent.parent / "migrations"
MIGRATION_NAME = re.compile(r"(\d{4})_([a-z0-9_]+)\.sql")
MIGRATION_LOCK = 28142026  # Serializes concurrent starts of processes sharing a database.


def connect():
    return psycopg.connect(config.DATABASE_URL, row_factory=dict_row, connect_timeout=5)


def load_migrations(service: str, root: Path = MIGRATIONS_ROOT) -> list[tuple[int, str, str]]:
    """Versioned SQL files for one service: NNNN_name.sql, numbered 1, 2, 3, ..."""
    migrations = []
    for path in sorted((root / service).glob("*.sql")):
        match = MIGRATION_NAME.fullmatch(path.name)
        if not match:
            raise ValueError(f"Unexpected migration file name: {path.name}")
        migrations.append((int(match[1]), match[2], path.read_text(encoding="utf-8")))
    if not migrations:
        raise ValueError(f"No migrations found for service {service!r}.")
    if [version for version, _, _ in migrations] != list(range(1, len(migrations) + 1)):
        raise ValueError(f"Migration versions for {service!r} must be contiguous from 0001.")
    return migrations


def pending_migrations(applied: set[int], migrations: list[tuple[int, str, str]]) -> list[tuple[int, str, str]]:
    return [migration for migration in migrations if migration[0] not in applied]


def migrate(service: str) -> list[int]:
    """Apply this service's pending migrations in order, in one transaction.

    The schema_migrations table records each applied version, so a schema
    change is a new numbered file rather than an edit to an existing one.
    Returns the versions applied by this call.
    """
    migrations = load_migrations(service)
    with connect() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK,))
        connection.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version integer PRIMARY KEY,
                name text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now()
            )
        """)
        applied = {row["version"] for row in connection.execute("SELECT version FROM schema_migrations")}
        newly_applied = []
        for version, name, sql in pending_migrations(applied, migrations):
            connection.execute(sql)
            connection.execute("INSERT INTO schema_migrations(version, name) VALUES (%s, %s)", (version, name))
            newly_applied.append(version)
        return newly_applied


def enqueue(connection, queue: str, event: dict):
    connection.execute(
        "INSERT INTO outbox (id, queue, payload) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
        (event["event_id"], queue, Jsonb(event)),
    )
