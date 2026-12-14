"""Durable, page-atomic sync jobs. Redis is a wake-up channel, never the source of truth."""

import os
from decimal import Decimal
from functools import lru_cache

import redis
from psycopg.types.json import Jsonb

from .connectors import retry_delay
from .db import DB, audit, conflict, money, record, require
from .orders import balance, import_order, receipt
from .schemas import Item, Move, Order, Sync

QUEUE = "tradecore:wakeup"
ERP = {"erp", "moysklad", "oneC"}


@lru_cache(maxsize=1)
def queue() -> redis.Redis:
    return redis.Redis.from_url(
        os.environ["REDIS_URL"], socket_connect_timeout=2, socket_timeout=3, decode_responses=True
    )


def preview_sync(db: DB, actor: str, s: Sync) -> dict:
    settings = record(db, "SELECT * FROM settings")
    rows = []
    for i, n in enumerate([3, 4, 5, 6]):
        ext = f"{s.source}-{n:03d}"
        if i == 3 and s.scenario in ("missing", "all"):
            ext = f"{s.source}-unknown"
        p = db.execute(
            """SELECT p.* FROM product p JOIN channel_product m USING(sku)
                WHERE m.channel=%s AND m.external_id=%s""",
            (s.source, ext),
        ).fetchone()
        field = "price" if i in (0, 3) else "stock"
        if s.source not in ERP and i in (0, 3):
            field = "order"
        expected = p["version"] if p else None
        if expected and i == 1 and s.scenario in ("version", "all"):
            expected -= 1
        before = None
        target = None
        if p:
            if field == "stock":
                before = str(balance(db, p["sku"], "N")["stock"])
                target = str(20 + n)
            elif field == "price":
                before = str(p["price"])
                target = str(money(900 + n * 100))
            else:
                target = f"SIM-{s.source}-{n:03d}"
        owner = "channel" if field == "order" else settings["owner_" + field]
        allowed = field == "order" or (s.source in ERP and owner == "erp")
        rows.append(
            {
                "sku": p["sku"] if p else None,
                "external_id": ext,
                "field": field,
                "before": before,
                "after": target,
                "sku_version": expected,
                "source_version": "fixture-v1",
                "owner": owner,
                "allowed": allowed,
            }
        )
    job = record(
        db,
        """INSERT INTO sync_job(source,state,rows,owner_version,inject_429)
        VALUES(%s,'preview',%s,%s,%s) RETURNING *""",
        (s.source, Jsonb(rows), settings["version"], s.scenario in ("rate_limit", "all")),
    )
    audit(db, actor, "preview", f"sync:{job['id']}", source=s.source, simulation=True)
    return job


def schedule(db: DB, actor: str, jid: int, action: str) -> dict:
    job = record(db, "SELECT * FROM sync_job WHERE id=%s FOR UPDATE", (jid,))
    if action == "execute":
        if job["state"] in ("queued", "running", "retry", "done", "issues"):
            return job
        require(job["state"] in ("preview", "failed"), "Задачу нельзя запустить")
        state = "queued"
    else:
        require(job["state"] in ("preview", "queued", "running", "retry"), "Задача уже закрыта")
        state = "cancelled"
    result = record(
        db,
        """UPDATE sync_job SET state=%s,next_run=now(),updated_at=now(),failures=0 WHERE id=%s RETURNING *""",
        (state, jid),
    )
    audit(db, actor, action, f"sync:{jid}", cursor=result["cursor"])
    return result


def wake(jid: int) -> None:
    try:
        r = queue()
        r.lpush(QUEUE, str(jid))
        r.ltrim(QUEUE, 0, 200)
    except redis.RedisError:
        pass  # the durable scan is the recovery path


def apply_row(db: DB, job: dict, row: dict) -> str:
    source, ext, field = job["source"], row["external_id"], row["field"]
    cfg = record(db, "SELECT * FROM settings FOR SHARE")

    def issue(reason: str, message: str) -> str:
        conflict(db, source, ext, reason, message, job["id"])
        return reason

    p = db.execute(
        """SELECT p.* FROM product p JOIN channel_product m USING(sku) WHERE m.channel=%s
        AND m.external_id=%s FOR UPDATE OF p""",
        (source, ext),
    ).fetchone()
    if not p or row["sku"] is None:
        return issue("unknown_sku", "Добавьте соответствие и пересоздайте предпросмотр")
    if cfg["version"] != job["owner_version"] or p["sku"] != row["sku"] or p["version"] != row["sku_version"]:
        return issue("version", "Версия SKU или правила изменились. Нужен новый снимок.")
    if not row["allowed"] or (field != "order" and (source not in ERP or cfg["owner_" + field] != "erp")):
        return issue("owner", "Источник не владеет полем " + field + ". Изменений нет.")
    signature = (source, ext, field, row["source_version"])
    if db.execute(
        "SELECT 1 FROM sync_receipt WHERE (source,external_id,field,source_version)=(%s,%s,%s,%s)", signature
    ).fetchone():
        return "replay"
    if field == "price":
        price = money(row["after"])
        db.execute(
            """UPDATE product SET price=%s,source=%s,source_version=%s,version=version+1,updated_at=now()
                   WHERE sku=%s""",
            (price, source, row["source_version"], p["sku"]),
        )
        db.execute("INSERT INTO price_history(sku,price,source) VALUES(%s,%s,%s)", (p["sku"], price, source))
    elif field == "stock":
        b = balance(db, p["sku"], "N")
        target = int(row["after"])
        if target < b["reserved"]:
            return issue("reserved", "Внешний остаток меньше локального резерва")
        if target != b["stock"]:
            receipt(
                db,
                "worker",
                Move(
                    sku=p["sku"],
                    warehouse="N",
                    kind="inventory",
                    quantity=target,
                    unit_cost=Decimal("420.00"),
                    request_key=f"sync:{job['id']}:{p['sku']}",
                ),
                source=source,
            )
    else:
        imported = import_order(
            db,
            "worker",
            Order(
                channel=source,
                warehouse="N",
                external_id=row["after"],
                lines=[Item(external_product_id=ext, qty=1, price=p["price"])],
            ),
        )
        if imported["state"] != "imported":
            return "replay" if imported["state"] == "duplicate" else "order_changed"
    db.execute(
        "INSERT INTO sync_receipt(source,external_id,field,source_version,job_id) VALUES(%s,%s,%s,%s,%s)",
        (*signature, job["id"]),
    )
    return "applied"


def process_page(db: DB, jid: int | None = None) -> dict | None:
    params: tuple = () if jid is None else (jid,)
    # Take a row only while actively processing its page. A crash rolls back this page and the cursor together.
    query = (
        """SELECT * FROM sync_job WHERE state IN ('queued','running','retry') AND next_run<=now()
      """
        + ("" if jid is None else "AND id=%s ")
        + """ORDER BY next_run,id LIMIT 1 FOR UPDATE SKIP LOCKED"""
    )
    job = db.execute(query, params).fetchone()
    if not job:
        return None
    jid = job["id"]
    idx = job["cursor"]
    if job["inject_429"] and idx == 1 and not job["attempts"]:
        delay = retry_delay(0, "1")
        audit(db, "worker", "rate_limited", f"sync:{jid}", cursor=idx, retry_after=1, delay=delay)
        return record(
            db,
            """UPDATE sync_job SET attempts=attempts+1,state='retry',last_error='429 · Retry-After: 1',
                      next_run=now()+(%s*interval '1 second'),updated_at=now() WHERE id=%s RETURNING *""",
            (delay, jid),
        )
    try:
        with db.transaction():
            outcome = apply_row(db, job, job["rows"][idx])
    except Exception as e:
        failures = job["failures"] + 1
        delay = retry_delay(failures, None)
        state = "failed" if failures >= 3 else "retry"
        audit(db, "worker", "page_failed", f"sync:{jid}", cursor=idx, error=type(e).__name__)
        return record(
            db,
            """UPDATE sync_job SET state=%s,failures=%s,last_error=%s,
           next_run=now()+(%s*interval '1 second'),updated_at=now() WHERE id=%s RETURNING *""",
            (state, failures, type(e).__name__, delay, jid),
        )
    job["rows"][idx]["outcome"] = outcome
    ok = outcome == "applied"
    skipped = job["skipped"] + int(not ok)
    state = "running"
    if idx + 1 == len(job["rows"]):
        state = "issues" if any(row["outcome"] not in ("applied", "replay") for row in job["rows"]) else "done"
    audit(db, "worker", "page", f"sync:{jid}", cursor=idx + 1, outcome=outcome)
    return record(
        db,
        """UPDATE sync_job SET cursor=cursor+1,failures=0,rows=%s,applied=applied+%s,skipped=%s,state=%s,
       updated_at=now(),next_run=now(),last_error=NULL WHERE id=%s RETURNING *""",
        (Jsonb(job["rows"]), int(ok), skipped, state, jid),
    )
