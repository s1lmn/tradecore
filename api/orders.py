"""A sales order is an atomic aggregate. Product locks fence all writers to its FIFO."""

from decimal import Decimal

from .db import DB, audit, conflict, digest, money, record, records, require
from .schemas import Mapping, Move, Order


def map_product(db: DB, actor: str, item: Mapping) -> dict:
    record(db, "SELECT sku FROM product WHERE sku=%s FOR UPDATE", (item.sku,))
    db.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (item.channel + ":" + item.external_id,)
    )
    old = db.execute(
        "SELECT sku FROM channel_product WHERE channel=%s AND external_id=%s", (item.channel, item.external_id)
    ).fetchone()
    if old and old["sku"] == item.sku:
        return {"changed": False}
    db.execute(
        """INSERT INTO channel_product(channel,external_id,sku) VALUES(%s,%s,%s)
      ON CONFLICT(channel,external_id) DO UPDATE SET sku=excluded.sku,changed_at=now()""",
        (item.channel, item.external_id, item.sku),
    )
    db.execute(
        """INSERT INTO mapping_history(channel,external_id,old_sku,sku,actor) VALUES(%s,%s,%s,%s,%s)""",
        (item.channel, item.external_id, old["sku"] if old else None, item.sku, actor),
    )
    db.execute(
        """UPDATE conflict SET resolved_by=%s WHERE source=%s AND external_id=%s
                  AND reason='unknown_sku' AND resolved_by IS NULL""",
        (actor, item.channel, item.external_id),
    )
    audit(db, actor, "mapping", item.sku, channel=item.channel, external_id=item.external_id)
    return {"changed": True}


def import_order(db: DB, actor: str, order: Order) -> dict:
    fp = digest(order.model_dump_json())
    old = db.execute(
        "SELECT id,fingerprint FROM sales_order WHERE channel=%s AND external_id=%s",
        (order.channel, order.external_id),
    ).fetchone()
    if old:
        if old["fingerprint"] != fp:
            conflict(db, order.channel, order.external_id, "order_changed", "Проверить версию заказа вручную")
            return {"state": "conflict", "id": old["id"]}
        return {"state": "duplicate", "id": old["id"]}
    rows = []
    for item in order.lines:
        mapped = db.execute(
            "SELECT sku FROM channel_product WHERE channel=%s AND external_id=%s",
            (order.channel, item.external_product_id),
        ).fetchone()
        if not mapped:
            conflict(
                db,
                order.channel,
                item.external_product_id,
                "unknown_sku",
                "Сопоставить артикул и повторить импорт " + order.external_id,
            )
            continue
        rows.append((mapped["sku"], item.qty, item.price))
    if len(rows) != len(order.lines):
        return {"state": "unmapped", "external_id": order.external_id}
    require(len({row[0] for row in rows}) == len(rows), "Объедините повторяющиеся SKU заказа", 422)
    total = sum(qty * price for _, qty, price in rows)
    require(total < Decimal("100000000000"), "Слишком большая сумма", 422)
    new = db.execute(
        """INSERT INTO sales_order(channel,external_id,warehouse,amount,currency,fee,shipping,tax_rate,fingerprint)
      SELECT %s,%s,%s,%s,%s,%s,%s,tax_rate,%s FROM settings
      ON CONFLICT(channel,external_id) DO NOTHING RETURNING id""",
        (
            order.channel,
            order.external_id,
            order.warehouse,
            total,
            order.currency,
            order.fee,
            order.shipping,
            fp,
        ),
    ).fetchone()
    if not new:
        return import_order(db, actor, order)  # concurrent commit won the unique key
    for sku, qty, price in rows:
        db.execute(
            "INSERT INTO order_line(order_id,sku,qty,price) VALUES(%s,%s,%s,%s)", (new["id"], sku, qty, price)
        )
    audit(db, actor, "import", f"order:{new['id']}", source=order.channel, external_id=order.external_id)
    return {"state": "imported", "id": new["id"]}


def balance(db: DB, sku: str, warehouse: str) -> dict:
    return record(
        db,
        """SELECT coalesce(sum(stock_delta),0)::int AS stock,coalesce(sum(reserved_delta),0)::int AS reserved,
        coalesce(sum(stock_delta-reserved_delta),0)::int AS available FROM stock_movement WHERE sku=%s AND warehouse=%s""",
        (sku, warehouse),
    )


def movement(
    db: DB,
    warehouse: str,
    sku: str,
    kind: str,
    stock: int,
    reserved: int,
    cost: Decimal,
    key: str,
    source: str,
    order_id: int | None = None,
    fingerprint: str | None = None,
) -> int:
    entry = record(
        db,
        """INSERT INTO stock_movement(warehouse,sku,kind,stock_delta,reserved_delta,cost_delta,event_key,source,order_id,request_fingerprint)
       VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (warehouse, sku, kind, stock, reserved, cost, key, source, order_id, fingerprint),
    )
    db.execute("UPDATE product SET version=version+1,updated_at=now() WHERE sku=%s", (sku,))
    return entry["id"]


def consume(db: DB, sku: str, warehouse: str, quantity: int, order_id: int | None = None) -> Decimal:
    layers = records(
        db,
        """SELECT id,qty_left,unit_cost FROM cost_layer WHERE sku=%s AND warehouse=%s
                          AND qty_left>0 ORDER BY id FOR UPDATE""",
        (sku, warehouse),
    )
    cost = Decimal(0)
    left = quantity
    for layer in layers:
        qty = min(left, layer["qty_left"])
        db.execute("UPDATE cost_layer SET qty_left=qty_left-%s WHERE id=%s", (qty, layer["id"]))
        if order_id:
            db.execute("INSERT INTO allocation VALUES(%s,%s,%s,%s)", (layer["id"], order_id, sku, qty))
        left -= qty
        cost += qty * layer["unit_cost"]
        if not left:
            break
    require(not left, "Нарушен баланс FIFO. Остановите операции и сверьте склад.")
    return money(cost)


def receipt(db: DB, actor: str, move: Move, source: str = "TradeCore") -> dict:
    p = record(db, "SELECT * FROM product WHERE sku=%s FOR UPDATE", (move.sku,))
    require(not p["digital"], "У цифрового товара нет склада")
    event_key = "intake:" + move.request_key
    fp = digest(f"{source}:{move.kind}:{move.quantity}:{money(move.unit_cost)}")
    old = db.execute(
        "SELECT id,sku,warehouse,request_fingerprint FROM stock_movement WHERE event_key=%s", (event_key,)
    ).fetchone()
    if old:
        require(
            (old["sku"], old["warehouse"], old["request_fingerprint"]) == (move.sku, move.warehouse, fp),
            "Ключ уже привязан к другому движению",
        )
        return {"id": old["id"], "duplicate": True}
    b = balance(db, move.sku, move.warehouse)
    delta = move.quantity - b["stock"] if move.kind == "inventory" else move.quantity
    require(delta != 0, "Остаток не изменился", 422)
    require(b["available"] + delta >= 0, "Инвентаризация ниже активного резерва")
    if delta > 0:
        require(move.unit_cost > 0, "Укажите себестоимость поступления", 422)
        cost = money(delta * move.unit_cost)
    else:
        cost = -consume(db, move.sku, move.warehouse, -delta)
    mid = movement(db, move.warehouse, move.sku, move.kind, delta, 0, cost, event_key, source, fingerprint=fp)
    if delta > 0:
        db.execute(
            "INSERT INTO cost_layer(sku,warehouse,qty_left,unit_cost,movement_id) VALUES(%s,%s,%s,%s,%s)",
            (move.sku, move.warehouse, delta, move.unit_cost, mid),
        )
    audit(db, actor, move.kind, move.sku, warehouse=move.warehouse, delta=delta, movement_id=mid)
    return {"id": mid, "duplicate": False}


FROM = {
    "reserve": {"new", "exception"},
    "cancel": {"new", "exception", "reserved"},
    "ship": {"reserved"},
    "return": {"shipped"},
}
TO = {"reserve": "reserved", "cancel": "cancelled", "ship": "shipped", "return": "returned"}


def transition(db: DB, actor: str, oid: int, action: str) -> dict:
    require(action in FROM, "Неизвестное действие", 404)
    order = record(db, "SELECT * FROM sales_order WHERE id=%s FOR UPDATE", (oid,))
    if order["status"] == TO[action]:
        return {"id": oid, "status": order["status"], "duplicate": True}
    require(order["status"] in FROM[action], "Переход из текущего состояния запрещён")
    require(action != "ship" or order["pay_status"] == "paid", "Сначала подтвердите оплату")
    lines = records(
        db,
        """SELECT l.*,p.digital,p.digital_cost FROM order_line l JOIN product p ON p.sku=l.sku
       WHERE order_id=%s ORDER BY p.sku FOR UPDATE OF p""",
        (oid,),
    )
    wh = order["warehouse"]
    if action == "reserve":
        missing = [
            l["sku"] for l in lines if not l["digital"] and balance(db, l["sku"], wh)["available"] < l["qty"]
        ]
        if missing:
            problem = "Не хватает: " + ", ".join(missing)
            db.execute("UPDATE sales_order SET status='exception',problem=%s WHERE id=%s", (problem, oid))
            audit(db, actor, "exception", f"order:{oid}", reason=problem)
            return {"id": oid, "status": "exception", "problem": problem}
    for line in lines:
        sku, qty = line["sku"], line["qty"]
        key = f"order:{oid}:{action}:{sku}"
        if line["digital"]:
            if action == "ship":
                db.execute(
                    "UPDATE order_line SET cost=%s WHERE order_id=%s AND sku=%s",
                    (qty * line["digital_cost"], oid, sku),
                )
            continue
        if action == "reserve":
            db.execute("INSERT INTO stock_reservation VALUES(%s,%s,%s,%s,'active')", (oid, sku, wh, qty))
            movement(db, wh, sku, "reserve", 0, qty, Decimal(0), key, actor, oid)
        elif action == "cancel" and order["status"] == "reserved":
            db.execute(
                "UPDATE stock_reservation SET status='released' WHERE order_id=%s AND sku=%s", (oid, sku)
            )
            movement(db, wh, sku, "release", 0, -qty, Decimal(0), key, actor, oid)
        elif action == "ship":
            cost = consume(db, sku, wh, qty, oid)
            db.execute("UPDATE order_line SET cost=%s WHERE order_id=%s AND sku=%s", (cost, oid, sku))
            db.execute(
                "UPDATE stock_reservation SET status='shipped' WHERE order_id=%s AND sku=%s", (oid, sku)
            )
            movement(db, wh, sku, "ship", -qty, -qty, -cost, key, actor, oid)
        elif action == "return":
            mid = movement(db, wh, sku, "return", qty, 0, line["cost"], key, actor, oid)
            db.execute(
                """INSERT INTO cost_layer(sku,warehouse,qty_left,unit_cost,movement_id)
                SELECT a.sku,c.warehouse,a.qty,c.unit_cost,%s FROM allocation a JOIN cost_layer c ON c.id=a.layer_id
                WHERE a.order_id=%s AND a.sku=%s ORDER BY c.id""",
                (mid, oid, sku),
            )
    db.execute(
        """UPDATE sales_order SET status=%s,problem=NULL,
               shipped_at=CASE WHEN %s='ship' THEN now() ELSE shipped_at END WHERE id=%s""",
        (TO[action], action, oid),
    )
    audit(db, actor, action, f"order:{oid}", status=TO[action])
    return {"id": oid, "status": TO[action], "duplicate": False}
