"""Compare like-for-like, dated landed prices. No silent fallbacks for missing FX."""

import csv
import io
from datetime import date, datetime
from decimal import Decimal
from itertools import islice
from typing import Literal
from zipfile import ZipFile

import openpyxl
from fastapi import HTTPException
from pydantic import Field

from .db import DB, audit, digest, money, record, records, require
from .orders import receipt
from .schemas import SKU, Model, Money, Move, PositiveMoney, Purchase, Quote

COLUMNS = ("supplier_id", "sku", "price", "currency", "freight", "moq", "lead_days", "as_of")


class Offer(Model):
    supplier_id: str = Field(pattern=r"^S[1-5]$")
    sku: SKU
    price: PositiveMoney
    currency: Literal["RUB", "USD", "CNY", "EUR", "KZT"]
    freight: Money
    moq: int = Field(ge=1, le=10000)
    lead_days: int = Field(ge=0, le=365)
    as_of: date


def parse_prices(filename: str, payload: bytes) -> list[Offer]:
    require(0 < len(payload) <= 1_048_576, "Лимит прайса 1 МиБ", 413)
    try:
        if filename.lower().endswith(".csv"):
            data = list(islice(csv.reader(io.StringIO(payload.decode("utf-8-sig")), strict=True), 1002))
        elif filename.lower().endswith(".xlsx"):
            with ZipFile(io.BytesIO(payload)) as archive:
                require(
                    len(archive.infolist()) <= 100
                    and sum(f.file_size for f in archive.infolist()) <= 5_242_880,
                    "Слишком большой XLSX после распаковки",
                    413,
                )
                require(
                    not any("vbaProject" in f.filename for f in archive.infolist()), "Макросы запрещены", 422
                )
            wb = openpyxl.load_workbook(io.BytesIO(payload), read_only=True, data_only=False, keep_links=False)
            try:
                require(len(wb.worksheets) == 1, "В файле должен быть один лист", 422)
                sheet = wb.worksheets[0]
                require((sheet.max_column or 8) <= 8, "Слишком много столбцов", 422)
                data = [list(row) for row in islice(sheet.iter_rows(values_only=True, max_col=8), 1002)]
            finally:
                wb.close()
        else:
            raise HTTPException(415, "Загрузите CSV UTF-8 или XLSX")
        require(
            2 <= len(data) <= 1001 and tuple(data[0]) == COLUMNS, "Проверьте заголовки и лимит 1000 строк", 422
        )
        offers = []
        for row in data[1:]:
            require(len(row) == len(COLUMNS), "Неверное число полей", 422)
            normalized = [
                value.date().isoformat() if isinstance(value, datetime) else str(value).strip()
                for value in row
            ]
            offers.append(Offer.model_validate(dict(zip(COLUMNS, normalized, strict=True))))
        require(
            len({(o.supplier_id, o.sku, o.as_of) for o in offers}) == len(offers),
            "Дубль предложения в файле",
            422,
        )
        return offers
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(422, "Некорректный файл. Сверьте формат с примером, без формул.") from e


def store_prices(db: DB, actor: str, offers: list[Offer]) -> dict:
    count = 0
    for offer in offers:
        item = db.execute("SELECT 1 FROM product WHERE sku=%s AND NOT digital", (offer.sku,)).fetchone()
        require(item, "Неизвестный или цифровой SKU: " + offer.sku, 422)
        row = db.execute(
            """INSERT INTO supplier_offer (supplier_id,sku,price,currency,freight,moq,lead_days,as_of)
          VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
            tuple(offer.model_dump()[key] for key in COLUMNS),
        ).fetchone()
        if row:
            count += 1
        else:
            old = record(
                db,
                "SELECT * FROM supplier_offer WHERE supplier_id=%s AND sku=%s AND as_of=%s",
                (offer.supplier_id, offer.sku, offer.as_of),
            )
            require(
                all(old[key] == val for key, val in offer.model_dump().items()),
                "Цена уже зафиксирована. Укажите новую дату предложения.",
            )
    audit(db, actor, "import_prices", "suppliers", count=count, rows=len(offers))
    return {"imported": count, "duplicates": len(offers) - count}


def preview(db: DB, q: Quote) -> dict:
    b = record(db, "SELECT * FROM balances WHERE sku=%s AND warehouse=%s", (q.sku, q.warehouse))
    incoming = record(
        db,
        """SELECT coalesce(sum(l.qty),0) AS qty FROM purchase_line l JOIN purchase_order p
      ON p.id=l.purchase_id WHERE p.status IN ('draft','approved') AND l.sku=%s AND p.warehouse=%s""",
        (q.sku, q.warehouse),
    )["qty"]
    need = q.quantity or max(0, b["min_stock"] - b["available"] - incoming)
    quotes = records(
        db,
        """SELECT o.*,s.name,CASE WHEN o.currency='RUB' THEN 1 ELSE r.rate END AS rate
       FROM supplier_offer o JOIN supplier s ON s.id=o.supplier_id
       LEFT JOIN exchange_rate r ON r.as_of=o.as_of AND r.currency=o.currency
       WHERE o.sku=%s AND o.as_of=%s ORDER BY o.id""",
        (q.sku, q.as_of),
    )
    missing = sorted({r["currency"] for r in quotes if r["rate"] is None})
    require(not missing, "Нет курса на " + q.as_of.isoformat() + ": " + ", ".join(missing))
    for row in quotes:
        row["unit_cost"] = money((row["price"] + row["freight"]) * row["rate"])
        row["qty"] = max(row["moq"], need) if need else 0
        row["total"] = money(row["qty"] * row["unit_cost"])
    quotes.sort(key=lambda x: (x["total"], x["unit_cost"], x["lead_days"], x["id"]))
    return {"balance": b, "incoming": incoming, "need": need, "offers": quotes}


def create_purchase(db: DB, actor: str, q: Purchase) -> dict:
    # Serialize retries even if two clients accidentally choose the same key
    # for different SKUs. A product row lock alone cannot cover that case.
    db.execute("SELECT pg_advisory_xact_lock(440406, hashtext(%s))", (q.request_key,))
    fingerprint = digest(q.model_dump_json())
    existing = db.execute(
        "SELECT id,status,request_fingerprint FROM purchase_order WHERE request_key=%s",
        (q.request_key,),
    ).fetchone()
    if existing:
        require(existing["request_fingerprint"], "Закупка старой версии: сверьте заявку по номеру")
        require(existing["request_fingerprint"] == fingerprint, "Этот ключ уже использован для другой закупки")
        return {"id": existing["id"], "status": existing["status"]}
    record(db, "SELECT sku FROM product WHERE sku=%s FOR UPDATE", (q.sku,))
    result = preview(db, q)
    require(result["need"] > 0, "Потребность уже закрыта")
    offer = next((r for r in result["offers"] if r["id"] == q.offer_id), None)
    if not offer:
        raise HTTPException(422, "Нет такого предложения на дату")
    require(
        0 < offer["unit_cost"] <= Decimal("99999999.99"), "Стоимость единицы выходит за допустимый диапазон"
    )
    purchase = record(
        db,
        """INSERT INTO purchase_order(supplier_id,warehouse,created_by,request_key,request_fingerprint)
          VALUES(%s,%s,%s,%s,%s) RETURNING id,status""",
        (offer["supplier_id"], q.warehouse, actor, q.request_key, fingerprint),
    )
    db.execute(
        "INSERT INTO purchase_line VALUES(%s,%s,%s,%s,%s,%s)",
        (purchase["id"], q.sku, offer["qty"], offer["id"], offer["rate"], offer["unit_cost"]),
    )
    audit(db, actor, "purchase_draft", f"purchase:{purchase['id']}", sku=q.sku, total=offer["total"])
    return purchase


def change_purchase(db: DB, actor: str, pid: int, action: str) -> dict:
    state = {"approve": "approved", "receive": "received", "cancel": "cancelled"}[action]
    p = record(db, "SELECT * FROM purchase_order WHERE id=%s FOR UPDATE", (pid,))
    if p["status"] == state:
        return {"id": pid, "status": state, "duplicate": True}
    require(p["status"] == ("approved" if action == "receive" else "draft"), "Закупка не в нужном статусе")
    if action == "receive":
        for row in records(db, "SELECT * FROM purchase_line WHERE purchase_id=%s ORDER BY sku", (pid,)):
            receipt(
                db,
                actor,
                Move(
                    sku=row["sku"],
                    warehouse=p["warehouse"],
                    kind="receipt",
                    quantity=row["qty"],
                    unit_cost=row["unit_cost"],
                    request_key=f"po:{pid}:{row['sku']}",
                ),
                source="purchase",
            )
    db.execute(
        "UPDATE purchase_order SET status=%s,approved_by=coalesce(%s,approved_by) WHERE id=%s",
        (state, actor if action == "approve" else None, pid),
    )
    audit(db, actor, action, f"purchase:{pid}", state=state)
    return {"id": pid, "status": state}
