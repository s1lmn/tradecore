"""The only supported outbound mutation: one regular_price in the local fixture lab."""

import argparse
import json
import os
from decimal import Decimal

from psycopg.types.json import Jsonb

from api.connectors import LocalWoo
from api.db import DB, audit, connect, money, record, require
from api.orders import import_order, map_product, receipt
from api.schemas import Item, Mapping, Move, Order


def import_snapshot(db: DB, products: list[dict], orders: list[dict]) -> dict:
    require(len(products) == 10 and len(orders) == 3, "Ожидались ровно 10 и 3 фикстуры")
    require(set(x["sku"] for x in products) == {f"WC-{i:03}" for i in range(1, 11)}, "Только фикстуры Woo")
    imported_products = 0
    imported_orders = 0
    for p in products:
        sku = p["sku"]
        external = f"wc-{p['id']}"
        require(p["name"] == "Vector Cable " + sku[-2:] and p["manage_stock"], "Посторонний товар")
        created = db.execute(
            """INSERT INTO product(sku,name,variant,unit,price,min_stock,source,source_version)
            VALUES(%s,%s,'Lab','шт',%s,3,'woo',%s) ON CONFLICT DO NOTHING RETURNING sku""",
            (sku, p["name"], money(p["regular_price"]), p["date_modified_gmt"]),
        ).fetchone()
        if created:
            imported_products += 1
            map_product(db, "woo-lab", Mapping(channel="woo", external_id=external, sku=sku))
            db.execute(
                "INSERT INTO price_history(sku,price,source) VALUES(%s,%s,'woo')",
                (sku, money(p["regular_price"])),
            )
            # Separate, documented fixture assumption; WooCommerce has no cost in this sample.
            receipt(
                db,
                "woo-lab",
                Move(
                    sku=sku,
                    warehouse="N",
                    kind="receipt",
                    quantity=p["stock_quantity"],
                    unit_cost=Decimal("250"),
                    request_key="woo:" + sku,
                ),
                source="woo",
            )
        else:
            existing = record(
                db, "SELECT sku FROM channel_product WHERE channel='woo' AND external_id=%s", (external,)
            )
            require(existing["sku"] == sku, "Связь Woo изменилась; нужна сверка")
    for item in orders:
        require(
            item["created_via"] == "tradecore-lab"
            and item["status"] == "pending"
            and item["currency"] == "RUB",
            "Только созданные в лаборатории заказы",
        )
        lines = [
            Item(external_product_id=f"wc-{row['product_id']}", qty=row["quantity"], price=money(row["price"]))
            for row in item["line_items"]
        ]
        order = Order(channel="woo", external_id=f"WOO-{item['id']}", warehouse="N", lines=lines)
        require(sum(line.qty * line.price for line in lines) == money(item["total"]), "Проверьте сумму")
        result = import_order(db, "woo-lab", order)
        require(result["state"] in ("imported", "duplicate"), "Не удалось сопоставить заказ")
        imported_orders += int(result["state"] == "imported")
    snapshot = {
        "products": len(products),
        "orders": len(orders),
        "inserted_products": imported_products,
        "inserted_orders": imported_orders,
        "opening_stock": sum(p["stock_quantity"] for p in products),
    }
    audit(db, "woo-lab", "woo_import", "woo", **snapshot)
    return snapshot


def run(woo: LocalWoo, price: Decimal) -> dict:
    woo.verify()
    products, orders = woo.page("products").items, woo.page("orders").items
    first = next((p for p in products if p.get("sku") == "WC-001"), None)
    if first is None:
        raise ValueError("Нет WC-001 в локальном каталоге: проверьте фикстуры")
    pid = first["id"]
    with connect() as db:
        require(
            db.info.dbname in ("tradecore_demo", "tradecore_test")
            and os.getenv("APP_MODE", "local") == "local",
            "Локальная демонстрационная база обязательна",
        )
        settings = record(db, "SELECT * FROM settings FOR SHARE")
        require(
            settings["owner_price"] == settings["owner_stock"] == "TradeCore",
            "Для импорта владельцем остатков и цены должен быть TradeCore",
        )
        report = import_snapshot(db, products, orders)
        item = record(db, "SELECT price,version FROM product WHERE sku='WC-001' FOR UPDATE")
        current = item["price"]
        require(current == money(first["regular_price"]), "Внешняя цена уже изменилась; нужна сверка")
        audit(db, "woo-lab", "woo_intent", "WC-001", old=current, target=price)
    # A failed write may have succeeded. No blind replays: check the remote value first.
    before = money(woo.product(pid)["regular_price"])
    require(before == current, "Конфликт цены Woo")
    if before != price:
        woo.set_price(pid, str(price), expected=before)
    remote = woo.product(pid)
    require(money(remote["regular_price"]) == price, "Запись не подтверждена; нужна сверка")
    with connect() as db:
        require(
            record(db, "SELECT owner_price FROM settings FOR SHARE")["owner_price"] == "TradeCore",
            "Изменились права владельца; нужна сверка",
        )
        local = record(db, "SELECT price,version FROM product WHERE sku='WC-001' FOR UPDATE")
        require(local == item, "Локальная карточка изменилась, нужна сверка")
        # A read-only replay must not invalidate an unrelated sync preview.
        if before != price:
            db.execute(
                """UPDATE product SET price=%s,version=version+1,source='TradeCore',
                   source_version=%s,updated_at=now() WHERE sku='WC-001'""",
                (price, remote["date_modified_gmt"]),
            )
            db.execute("INSERT INTO price_history(sku,price,source) VALUES('WC-001',%s,'TradeCore')", (price,))
        report.update(
            {
                "mode": "Local real",
                "product_id": pid,
                "field": "regular_price",
                "before": str(before),
                "target": str(price),
                "read_back": str(remote["regular_price"]),
                "write": before != price,
                "local_version_before": item["version"],
                "local_version_after": record(db, "SELECT version FROM product WHERE sku='WC-001'")["version"],
            }
        )
        audit(db, "woo-lab", "woo_read_back", "WC-001", **report)
        rows = [
            {"sku": p["sku"], "external_id": str(p["id"]), "field": "catalog", "after": p["name"]}
            for p in products
        ]
        rows.extend(
            {"sku": "—", "external_id": str(o["id"]), "field": "order", "after": o["total"]} for o in orders
        )
        db.execute(
            """INSERT INTO sync_job(source,state,cursor,rows,owner_version,applied)
             VALUES ('woo-local','done',13,%s,%s,%s)""",
            (Jsonb(rows), settings["version"], report["inserted_orders"] + report["inserted_products"]),
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm-local", action="store_true", required=True)
    parser.add_argument("--price", type=money, default=Decimal("449.90"))
    args = parser.parse_args()
    if not Decimal("1") <= args.price <= Decimal("10000"):
        parser.error("Demo price must be between 1 and 10000")
    with LocalWoo(os.environ["TC_WOO_URL"], os.environ["TC_WOO_USER"], os.environ["TC_WOO_PASS"]) as client:
        print(json.dumps(run(client, args.price), ensure_ascii=False, indent=2))
