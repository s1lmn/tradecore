"""Small, explicit PostgreSQL unit of work; every write has a single commit point."""

import hashlib
import json
import os
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import psycopg
from fastapi import HTTPException
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

DB = psycopg.Connection[dict[str, Any]]
ROOT = Path(__file__).resolve().parents[1]


def connect() -> DB:
    return psycopg.connect(
        os.environ["DATABASE_URL"],
        row_factory=dict_row,
        connect_timeout=4,
        options="-c lock_timeout=7000 -c statement_timeout=20000 -c timezone=UTC",
    )


def require(condition: object, message: str, status: int = 409) -> None:
    if not condition:
        raise HTTPException(status, message)


def record(db: DB, query: str, args: tuple = ()) -> dict:
    row = db.execute(query, args).fetchone()
    if not row:
        raise HTTPException(404, "Запись не найдена")
    return row


def records(db: DB, query: str, args: tuple = ()) -> list[dict]:
    return db.execute(query, args).fetchall()


def money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def audit(db: DB, actor: str, kind: str, subject: str, **detail: Any) -> None:
    db.execute(
        "INSERT INTO audit_event(actor,kind,subject,detail) VALUES(%s,%s,%s,%s)",
        (actor, kind, subject, Jsonb(json.loads(json.dumps(detail, default=str)))),
    )


def conflict(db: DB, source: str, external_id: str, reason: str, detail: str, job: int | None = None) -> None:
    db.execute(
        """INSERT INTO conflict(source,external_id,reason,detail,job_id)
                  VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        (source, external_id, reason, detail, job),
    )


def migrate(db: DB) -> None:
    db.execute("SELECT pg_advisory_xact_lock(440404)")
    db.execute("CREATE TABLE IF NOT EXISTS tc_migration (filename text PRIMARY KEY,checksum text NOT NULL)")
    for path in sorted((ROOT / "migrations").glob("*.sql")):
        sql = path.read_text()
        old = db.execute("SELECT checksum FROM tc_migration WHERE filename=%s", (path.name,)).fetchone()
        if old:
            if old["checksum"] != digest(sql):
                raise RuntimeError("Applied migration was edited: " + path.name)
            continue
        db.execute(sql)
        db.execute("INSERT INTO tc_migration VALUES(%s,%s)", (path.name, digest(sql)))


if __name__ == "__main__":
    with connect() as conn:
        migrate(conn)
