"""Deterministic synthetic ledger with one contested unit; no customer records."""

import argparse
import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from argon2 import PasswordHasher
from psycopg import sql

from .db import DB, audit, connect, migrate, money, record
from .orders import import_order, receipt, transition
from .payments import simulate
from .procurement import create_purchase
from .schemas import Channel, Item, Move, Order, Purchase, Simulator

AS_OF = date(2026, 12, 14)
CHANNELS: tuple[Channel, ...] = ("store", "ozon", "wb")
NAMES = (
    "Хаб USB-C",
    "Кабель HDMI",
    "Наушники",
    "Адаптер USB",
    "Коврик",
    "Сетевой фильтр",
    "Клавиатура",
    "Зарядная станция",
    "Веб-камера",
    "Чехол",
    "Подставка",
    "Картридер",
    "Док-станция",
    "Модуль памяти",
    "Микрофон",
    "Мышь",
    "Сумка",
    "Бокс SSD",
    "Внешний диск",
    "Мониторная лампа",
)
COLORS = ("Графит", "Белый", "Коралл", "Шалфей", "Серебро")
SUPPLIERS = ("Север Тех", "Линия", "Контур", "Вектор Логистик", "Форма")
ROLES = {"admin": "demo-admin", "operator": "demo-operator", "viewer": "demo-viewer"}


def sku(n: int) -> str:
    return f"VT-{n:03d}"


def price(n: int) -> Decimal:
    return money(990 if n == 1 else 490 + (n * 191) % 4800)


def seed_order(i: int) -> Order:
    n = 1 if i >= 499 else 3 + (i * 17) % 198
    bucket = (i * 53) % 100
    channel: Channel = "store" if i >= 499 or bucket < 46 else ("ozon" if bucket < 79 else "wb")
    ref = {"store": "WEB", "ozon": "OZ", "wb": "WB"}[channel]
    return Order(
        channel=channel,
        external_id=f"{ref}-{i:04d}",
        warehouse="N" if i >= 499 or i % 5 != 0 else "S",
        lines=[
            Item(external_product_id=f"{channel}-{n:03d}", qty=1 if i % 7 or i >= 499 else 2, price=price(n))
        ],
        fee=money(price(n) * (Decimal("0.03") if channel == "store" else Decimal("0.12"))),
        shipping=money(0 if n > 195 else 120),
    )


def seed(db: DB) -> None:
    db.execute("SELECT pg_advisory_xact_lock(440405)")
    if db.execute("SELECT 1 FROM product LIMIT 1").fetchone():
        return
    for name, pwd in ROLES.items():
        db.execute("INSERT INTO app_user VALUES(%s,%s,%s)", (name, PasswordHasher().hash(pwd), name))
    db.execute("INSERT INTO warehouse VALUES ('N','Северный'),('S','Южный')")
    for day in (AS_OF, AS_OF + timedelta(days=1)):
        db.execute(
            "INSERT INTO exchange_rate VALUES(%s,'CNY',12.70),(%s,'USD',90),(%s,'EUR',97)", (day, day, day)
        )
    for idx, name in enumerate(SUPPLIERS, 1):
        db.execute("INSERT INTO supplier VALUES(%s,%s)", (f"S{idx}", name))
    with db.cursor() as cur:
        for n in range(1, 201):
            digital = n > 195
            name = (
                f"Лицензия Line {n - 195}"
                if digital
                else NAMES[(n - 1) % 20] + " " + f"{(n - 1) // 20 + 1:02d}"
            )
            cost = money(price(n) * Decimal("0.53"))
            v = "На 30 дней" if digital else COLORS[(n - 1) % 5]
            ean = f"29000000{n:04d}"
            check = (-sum(int(x) * (3 if i % 2 else 1) for i, x in enumerate(ean))) % 10
            db.execute(
                """INSERT INTO product(sku,name,variant,unit,barcode,price,digital,digital_cost,min_stock,source)
               VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,'TradeCore')""",
                (
                    sku(n),
                    name,
                    v,
                    "код" if digital else "шт",
                    None if digital else ean + str(check),
                    price(n),
                    digital,
                    cost if digital else 0,
                    0 if digital else 5 + n % 5,
                ),
            )
            db.execute(
                """INSERT INTO price_history(sku,price,source,changed_at) VALUES
                (%s,%s,'TradeCore','2026-11-20'),(%s,%s,'TradeCore','2026-11-30')""",
                (sku(n), price(n) + 90, sku(n), price(n)),
            )
            cur.executemany(
                """INSERT INTO channel_product VALUES(%s,%s,%s,'2026-11-20')""",
                [(ch, f"{ch}-{n:03d}", sku(n)) for ch in CHANNELS + ("erp", "moysklad", "oneC", "woo")],
            )
            if digital:
                continue
            for wh in ("N", "S"):
                quantity = (
                    (1 if wh == "N" else 7)
                    if n == 1
                    else (
                        0
                        if n == 2 or (n % 41 == 0 and wh == "N")
                        else 7 + (n * 7 + (13 if wh == "S" else 0)) % 25
                    )
                )
                if quantity:
                    receipt(
                        db,
                        "seed",
                        Move(
                            sku=sku(n),
                            warehouse=wh,
                            kind="receipt",
                            quantity=quantity,
                            unit_cost=cost,
                            request_key=f"seed:{wh}:{n}",
                        ),
                    )
            for j, (currency, rate) in enumerate(
                (("RUB", 1), ("CNY", "12.70"), ("USD", 90), ("RUB", 1), ("EUR", 97)), 1
            ):
                db.execute(
                    """INSERT INTO supplier_offer(supplier_id,sku,price,currency,freight,moq,lead_days,as_of)
                     VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        f"S{j}",
                        sku(n),
                        money(
                            (cost * (Decimal("0.84") + Decimal("0.025") * ((n + j * 4) % 9)))
                            / Decimal(str(rate))
                        ),
                        currency,
                        money((10 + 6 * j) / Decimal(str(rate))),
                        (1, 12, 5, 2, 15)[j - 1],
                        (2, 12, 5, 4, 18)[j - 1],
                        AS_OF,
                    ),
                )
    db.execute("""INSERT INTO mapping_history(channel,external_id,sku,actor,changed_at)
            SELECT channel,external_id,sku,'seed',changed_at FROM channel_product ORDER BY sku,channel""")
    db.execute("UPDATE stock_movement SET created_at='2026-11-29'")
    db.execute("UPDATE audit_event SET created_at='2026-11-29'")
    daily = (27, 40, 31, 48, 57, 26, 34, 40, 44, 37, 59, 19, 17, 21)
    timestamps = [
        datetime(2026, 12, day, 6, tzinfo=timezone.utc) + timedelta(minutes=(780 * k) // volume)
        for day, volume in enumerate(daily, 1)
        for k in range(volume)
    ]
    for i in range(1, 501):
        order = seed_order(i)
        oid = import_order(db, "seed", order)["id"]
        # Rising and falling daily volumes, all computed from the order fixture.
        ts = timestamps[i - 1]
        if i < 496 and i % 19:
            tr = transition(db, "seed", oid, "reserve")
            if tr["status"] == "reserved":
                if i % 13 == 0:
                    transition(db, "seed", oid, "cancel")
                elif i % 11:
                    simulate(db, "seed", Simulator(order_id=oid))
                    if i % 17:
                        transition(db, "seed", oid, "ship")
                        if i == 4:
                            transition(db, "seed", oid, "return")
                            simulate(db, "seed", Simulator(order_id=oid, outcome="refund"))
        if i == 498:
            simulate(db, "seed", Simulator(order_id=oid, outcome="wrong_amount"))
        db.execute(
            """UPDATE sales_order SET created_at=%s,
           shipped_at=CASE WHEN shipped_at IS NOT NULL THEN %s::timestamptz+interval '12 minutes' END WHERE id=%s""",
            (ts, ts, oid),
        )
        db.execute(
            """UPDATE stock_movement SET created_at=%s::timestamptz+CASE kind WHEN 'reserve' THEN interval '1 minute'
                       WHEN 'return' THEN interval '16 minutes' ELSE interval '12 minutes' END WHERE order_id=%s""",
            (ts, oid),
        )
        db.execute(
            """UPDATE payment_event SET created_at=%s::timestamptz+CASE kind WHEN 'refund' THEN interval '18 minutes'
                       ELSE interval '4 minutes' END WHERE order_id=%s""",
            (ts, oid),
        )
        db.execute(
            """UPDATE audit_event SET created_at=%s::timestamptz+CASE kind WHEN 'import' THEN interval '0 minutes'
                       WHEN 'reserve' THEN interval '1 minute' WHEN 'payment' THEN interval '4 minutes'
                       WHEN 'ship' THEN interval '12 minutes' WHEN 'return' THEN interval '16 minutes'
                       ELSE interval '18 minutes' END WHERE subject=%s""",
            (ts, f"order:{oid}"),
        )
    for _ in range(20):
        simulate(db, "seed", Simulator(order_id=1))
    offer_id = record(db, "SELECT id FROM supplier_offer WHERE supplier_id='S1' AND sku='VT-002'")["id"]
    create_purchase(
        db,
        "operator",
        Purchase(sku="VT-002", warehouse="S", as_of=AS_OF, request_key="first-po", offer_id=offer_id),
    )
    audit(db, "seed", "seed_complete", "sandbox", catalog=200, orders=500, webhook_replays=20)


def reset(db: DB) -> None:
    # Never DROP a schema. Only explicitly enumerated, marked demo tables, no CASCADE.
    if os.getenv("APP_MODE", "local") != "local" or db.info.dbname not in ("tradecore_demo", "tradecore_test"):
        raise RuntimeError("Only isolated TradeCore demo/test databases can be reset")
    if record(db, "SELECT demo_marker FROM settings")["demo_marker"] != "vector-trade-sandbox":
        raise RuntimeError("Unmarked database")
    db.execute("SELECT pg_advisory_xact_lock(440405)")
    tables = """app_user auth_session product channel_product mapping_history price_history warehouse sales_order
      order_line stock_movement stock_reservation cost_layer allocation supplier exchange_rate supplier_offer
      purchase_order purchase_line provider_object payment_event payment refund sync_receipt sync_job conflict audit_event""".split()
    db.execute(sql.SQL("TRUNCATE {} RESTART IDENTITY").format(sql.SQL(",").join(map(sql.Identifier, tables))))
    db.execute("UPDATE settings SET tax_rate=.06,owner_price='TradeCore',owner_stock='TradeCore',version=1")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset-demo", action="store_true")
    args = parser.parse_args()
    with connect() as conn:
        if conn.info.dbname not in ("tradecore_demo", "tradecore_test"):
            raise RuntimeError("Use an isolated demo database only")
        migrate(conn)
        if args.reset_demo:
            reset(conn)
        seed(conn)
    print("TradeCore sandbox is ready.")
