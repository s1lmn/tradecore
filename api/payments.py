"""An incoming event is a pointer, never proof of settlement."""

import os

import httpx
from fastapi import HTTPException
from pydantic import ValidationError

from .db import DB, audit, money, record, require
from .schemas import Notification, Simulator


def simulate(db: DB, actor: str, s: Simulator) -> dict:
    order = record(db, "SELECT * FROM sales_order WHERE id=%s FOR UPDATE", (s.order_id,))
    kind = "refund" if s.outcome == "refund" else "payment"
    amount = order["amount"] if s.outcome != "wrong_amount" else order["amount"] + 1
    currency = order["currency"] if s.outcome != "wrong_currency" else "USD"
    obj_id = f"sim-{s.order_id}-{s.outcome}"
    parent_id = f"sim-{s.order_id}-pay" if kind == "refund" else None
    if parent_id:
        require(
            order["pay_status"] in ("paid", "refunded") and order["status"] in ("returned", "cancelled"),
            "Сначала верните или отмените оплаченный заказ",
        )
    db.execute(
        """INSERT INTO provider_object(object_id,kind,order_id,amount,currency,status,parent_id)
        VALUES(%s,%s,%s,%s,%s,'succeeded',%s) ON CONFLICT DO NOTHING""",
        (obj_id, kind, s.order_id, amount, currency, parent_id),
    )
    return process(
        db, actor, "sim", Notification.model_validate({"event": kind + ".succeeded", "object": {"id": obj_id}})
    )


def yookassa_test(db: DB, kind: str, obj_id: str) -> dict:
    shop = os.getenv("YOOKASSA_TEST_SHOP", "")
    key = os.getenv("YOOKASSA_TEST_KEY", "")
    require(
        os.getenv("ENABLE_YOOKASSA_TEST") == "1" and shop.isdigit() and key.startswith("test_"),
        "Тестовый магазин не подключён",
        403,
    )
    require(obj_id not in (".", "..") and "." not in obj_id, "Некорректный ID", 422)
    try:
        with httpx.Client(
            base_url="https://api.yookassa.ru/v3/",
            auth=(shop, key),
            timeout=6,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            result = client.get(f"{kind}s/{obj_id}")
            result.raise_for_status()
            body = result.json()
            require(body["id"] == obj_id and body["status"] == "succeeded", "Объект ещё не подтверждён")
            parent = None
            if kind == "payment":
                require(body["test"] is True and body["paid"] is True, "Нужен подтверждённый тестовый платёж")
                oid = int(body["metadata"]["tradecore_order_id"])
            else:
                parent = body["payment_id"]
                # The related payment must already have passed the test flag check.
                oid = record(
                    db, "SELECT order_id FROM payment WHERE provider='yookassa' AND object_id=%s", (parent,)
                )["order_id"]
            return {
                "object_id": obj_id,
                "order_id": oid,
                "kind": kind,
                "amount": money(body["amount"]["value"]),
                "currency": body["amount"]["currency"],
                "status": body["status"],
                "parent_id": parent,
            }
    except (httpx.HTTPError, KeyError, ValueError, TypeError, ArithmeticError, ValidationError) as error:
        raise HTTPException(502, "Не удалось проверить объект ЮKassa; требуется сверка") from error


def process(db: DB, actor: str, provider: str, notification: Notification) -> dict:
    kind = notification.event.split(".")[0]
    obj_id = notification.object.id
    require(provider in ("sim", "yookassa"), "Провайдер недоступен", 404)
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (provider + ":" + kind + ":" + obj_id,))
    previous = db.execute(
        "SELECT id,status,order_id FROM payment_event WHERE provider=%s AND kind=%s AND object_id=%s",
        (provider, kind, obj_id),
    ).fetchone()
    if previous:
        return {**previous, "duplicate": True}
    if provider == "sim":
        obj = record(db, "SELECT * FROM provider_object WHERE object_id=%s AND kind=%s", (obj_id, kind))
    else:
        obj = yookassa_test(db, kind, obj_id)
    require(obj["status"] == "succeeded", "Ожидаем подтверждение от провайдера")
    order = record(db, "SELECT * FROM sales_order WHERE id=%s FOR UPDATE", (obj["order_id"],))
    oid = order["id"]
    error = None
    if (obj["amount"], obj["currency"]) != (order["amount"], order["currency"]):
        error = "Сумма или валюта не совпали"
    elif kind == "payment":
        if order["status"] in ("cancelled", "returned") or order["pay_status"] != "pending":
            error = "Проверьте статус или вторую оплату"
        else:
            db.execute(
                "INSERT INTO payment VALUES(%s,%s,%s,%s,%s)",
                (provider, obj_id, oid, obj["amount"], obj["currency"]),
            )
            db.execute("UPDATE sales_order SET pay_status='paid' WHERE id=%s", (oid,))
    else:
        original = db.execute(
            "SELECT * FROM payment WHERE order_id=%s AND object_id=%s AND provider=%s",
            (oid, obj["parent_id"], provider),
        ).fetchone()
        if not original or order["status"] not in ("returned", "cancelled") or order["pay_status"] != "paid":
            error = "Нужна сверка возврата и исходного платежа"
        else:
            db.execute(
                "INSERT INTO refund VALUES(%s,%s,%s,%s,%s,%s)",
                (provider, obj_id, oid, obj["parent_id"], obj["amount"], obj["currency"]),
            )
            db.execute("UPDATE sales_order SET pay_status='refunded' WHERE id=%s", (oid,))
    event = record(
        db,
        """INSERT INTO payment_event (provider,object_id,kind,order_id,amount,currency,status,detail)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id,status,order_id""",
        (
            provider,
            obj_id,
            kind,
            oid,
            obj["amount"],
            obj["currency"],
            "mismatch" if error else "verified",
            error or "Проверено у провайдера",
        ),
    )
    audit(db, actor, kind, f"order:{oid}", provider=provider, result=event["status"], event_id=event["id"])
    return {**event, "duplicate": False}
