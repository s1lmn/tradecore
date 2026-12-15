from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from io import BytesIO
from threading import Barrier

import openpyxl
from fastapi.testclient import TestClient

from api.db import connect, record, records
from api.main import app
from api.orders import balance
from api.procurement import COLUMNS
from api.reports import RECONCILE
from api.seed import seed_order
from api.sync import process_page

from .conftest import login


def post(client, path, body=None):
    response = client.post(path, json=body)
    assert response.status_code == 200, (path, response.text[:300])
    return response.json()


def count(table):
    assert table in ("sales_order", "payment_event", "stock_movement", "payment", "refund", "product")
    with connect() as db:
        return record(db, "SELECT count(*) AS n FROM " + table)["n"]


def ledger():
    with connect() as db:
        assert records(db, RECONCILE) == []
        return balance(db, "VT-001", "N")


def test_a1_last_unit_concurrent_api_calls(admin):
    assert ledger() == {"stock": 1, "reserved": 0, "available": 1}
    barrier = Barrier(2)

    def reserve(pair):
        oid, client = pair
        barrier.wait(timeout=10)
        return post(client, f"/orders/{oid}/reserve")["status"]

    with login("operator") as operator, ThreadPoolExecutor(max_workers=2) as pool:
        states = list(pool.map(reserve, [(499, admin), (500, operator)]))
    assert sorted(states) == ["exception", "reserved"]
    assert ledger() == {"stock": 1, "reserved": 1, "available": 0}
    assert admin.get("/dashboard").json()["totals"]["exceptions"] == 9


def test_a2_replay_500_orders_20_notifications(admin):
    tables = ("sales_order", "payment_event", "payment", "stock_movement")
    baseline = [count(t) for t in tables]
    assert baseline[0] == 500
    result = post(
        admin, "/orders/import", {"orders": [seed_order(i).model_dump(mode="json") for i in range(1, 501)]}
    )
    assert result["inserted"] == 0
    assert {r["state"] for r in result["results"]} == {"duplicate"}
    for _ in range(20):
        assert post(
            admin, "/payment-events/sim", {"event": "payment.succeeded", "object": {"id": "sim-1-pay"}}
        )["duplicate"]
    assert [count(t) for t in tables] == baseline
    changed = seed_order(1).model_dump(mode="json")
    changed["fee"] = "899"
    assert post(admin, "/orders/import", {"orders": [changed]})["results"][0]["state"] == "conflict"
    assert count("sales_order") == 500


def test_a3_cancel_ship_return_fifo_and_refund(admin):
    post(admin, "/orders/499/reserve")
    assert ledger()["available"] == 0
    post(admin, "/orders/499/cancel")
    assert post(admin, "/orders/499/cancel")["duplicate"]
    assert ledger()["available"] == 1
    assert admin.post("/orders/499/ship").status_code == 409
    post(admin, "/orders/500/reserve")
    assert admin.post("/orders/500/ship").status_code == 409
    post(admin, "/simulator", {"order_id": 500})
    post(admin, "/orders/500/ship")
    assert ledger() == {"stock": 0, "reserved": 0, "available": 0}
    trace = admin.get("/orders/500").json()
    assert float(trace["margin"]["cogs"]) == 524.7
    assert trace["margin"]["margin"] == 256.2
    post(admin, "/orders/500/return")
    assert ledger() == {"stock": 1, "reserved": 0, "available": 1}
    assert admin.get("/orders/500").json()["margin"]["margin"] == -149.7
    assert post(admin, "/simulator", {"order_id": 500, "outcome": "refund"})["status"] == "verified"
    assert post(admin, "/simulator", {"order_id": 500, "outcome": "refund"})["duplicate"]
    assert admin.get("/orders/500").json()["order"]["pay_status"] == "refunded"
    assert count("refund") == 2
    with connect() as db:
        layer = record(
            db, "SELECT unit_cost FROM cost_layer WHERE sku='VT-001' AND warehouse='N' AND qty_left=1"
        )
        assert layer["unit_cost"] == Decimal("524.70")


def test_a4_csv_xlsx_fx_moq_purchase(admin):
    def upload(name, payload):
        return admin.post("/supplier-prices/import", files={"file": (name, payload)})

    assert upload("sample.csv", open("examples/prices.csv", "rb").read()).json()["imported"] == 3
    body = {"sku": "VT-001", "warehouse": "N", "as_of": "2026-12-15"}
    quote = post(admin, "/purchase-orders/preview", body)
    assert quote["need"] == 5
    assert [(o["supplier_id"], o["total"]) for o in quote["offers"]] == [
        ("S3", 2340),
        ("S1", 2375),
        ("S2", 3937),
    ]
    wb = openpyxl.Workbook()
    wb.active.append(COLUMNS)
    wb.active.append(["S4", "VT-001", 1500, "KZT", 100, 4, 5, "2026-12-15"])
    output = BytesIO()
    wb.save(output)
    assert upload("suppliers.xlsx", output.getvalue()).json()["imported"] == 1
    assert admin.post("/purchase-orders/preview", json=body).status_code == 409
    post(admin, "/exchange-rates", {"currency": "KZT", "as_of": "2026-12-15", "rate": "0.2"})
    best = post(admin, "/purchase-orders/preview", body)["offers"][0]
    assert best["unit_cost"] == 320 and best["total"] == 1600
    draft = {**body, "request_key": "buyer-1", "offer_id": best["id"]}
    pid = post(admin, "/purchase-orders", draft)["id"]
    assert post(admin, "/purchase-orders", draft)["id"] == pid
    assert post(admin, "/purchase-orders/preview", body)["need"] == 0
    with login("operator") as operator:
        assert operator.post(f"/purchase-orders/{pid}/approve").status_code == 403
        post(admin, f"/purchase-orders/{pid}/approve")
        post(operator, f"/purchase-orders/{pid}/receive")
        assert post(operator, f"/purchase-orders/{pid}/receive")["duplicate"]
    assert ledger()["available"] == 6
    assert upload("broken.xlsx", b"junk").status_code == 422
    assert upload("file.csv", b"A" * 1_048_577).status_code == 413


def test_a6_provider_verification_not_webhook_payload(admin):
    forged = {
        "event": "payment.succeeded",
        "object": {"id": "not-issued", "amount": {"value": "990.00"}, "status": "succeeded"},
    }
    assert admin.post("/payment-events/sim", json=forged).status_code == 404
    assert admin.post("/payment-events/yookassa", json=forged).status_code == 403
    for outcome in ("wrong_amount", "wrong_currency"):
        r = post(admin, "/simulator", {"order_id": 500, "outcome": outcome})
        assert r["status"] == "mismatch"
        assert admin.get("/orders/500").json()["order"]["pay_status"] == "pending"
    paid = post(admin, "/simulator", {"order_id": 500})
    assert paid["status"] == "verified"
    assert post(admin, "/simulator", {"order_id": 500})["duplicate"]
    assert admin.get("/orders/500").json()["order"]["pay_status"] == "paid"


def test_a7_cursor_conflicts_dryrun_cancel_and_ownership(admin):
    before = admin.get("/products/VT-003").json()["product"]
    jid = post(admin, "/sync/preview", {"source": "moysklad", "scenario": "all"})["id"]
    assert admin.get("/products/VT-003").json()["product"] == before
    post(admin, f"/sync/{jid}/execute")
    with connect() as db:
        assert process_page(db)["cursor"] == 1
        backoff = process_page(db)
        assert backoff["cursor"] == 1 and backoff["state"] == "retry"
        assert process_page(db) is None
        db.execute("UPDATE sync_job SET next_run=now() WHERE id=%s", (jid,))
        for idx in range(2, 5):
            page = process_page(db)
            assert page["cursor"] == idx
    job = admin.get(f"/sync/{jid}").json()
    assert job["skipped"] == 4 and job["state"] == "issues"
    assert [r["outcome"] for r in job["rows"]] == ["owner", "version", "owner", "unknown_sku"]
    assert admin.get("/products/VT-003").json()["product"] == before
    post(admin, "/settings", {"tax_rate": "0.06", "owner_price": "erp", "owner_stock": "erp"})
    new = post(admin, "/sync/preview", {"source": "erp"})
    post(admin, f"/sync/{new['id']}/execute")
    with connect() as db:
        for _ in range(4):
            result = process_page(db)
        assert result["applied"] == 4 and result["state"] == "done"
    assert admin.get("/products/VT-003").json()["product"]["price"] == 1200
    assert admin.get("/reconciliation").json()["balances"] == []
    again = post(admin, "/sync/preview", {"source": "erp"})
    post(admin, f"/sync/{again['id']}/execute")
    with connect() as db:
        for _ in range(4):
            result = process_page(db)
        assert result["applied"] == 0 and result["skipped"] == 4
    discard = post(admin, "/sync/preview", {"source": "wb"})
    assert post(admin, f"/sync/{discard['id']}/cancel")["state"] == "cancelled"
    assert admin.post(f"/sync/{discard['id']}/execute").status_code == 409


def test_rbac_csrf_public_and_invalid_input(admin, monkeypatch):
    with TestClient(app) as anonymous:
        assert anonymous.get("/dashboard").status_code == 401
        assert (
            anonymous.post("/session/login", json={"username": "admin", "password": "no"}).status_code == 401
        )
    with login("viewer") as viewer:
        assert viewer.get("/dashboard").status_code == 200
        assert viewer.get("/export").status_code == 403
        assert viewer.post("/orders/500/reserve").status_code == 403
    assert admin.post("/orders/500/reserve", headers={"X-CSRF-Token": "invalid"}).status_code == 403
    assert admin.post("/orders/500/reserve", headers={"Origin": "https://invalid.example"}).status_code == 403
    assert admin.post("/stock/movements", json={"quantity": -5}).status_code == 422
    assert "password_hash" not in admin.get("/export").text
    assert "demo-admin" not in admin.get("/export").text
    monkeypatch.setenv("APP_MODE", "public")
    assert admin.get("/session").json()["role"] == "viewer"
    assert admin.post("/orders/500/reserve").status_code == 403
    assert admin.get("/export").status_code == 403


def test_sku_mapping_digital_and_atomic_multiline_order(admin):
    order = {
        "channel": "store",
        "external_id": "bulk-75",
        "warehouse": "N",
        "lines": [
            {"external_product_id": "store-001", "qty": 1, "price": "13.99"},
            {"external_product_id": "unknown", "qty": 2, "price": "100.00"},
        ],
    }
    assert post(admin, "/orders/import", {"orders": [order]})["results"][0]["state"] == "unmapped"
    assert count("product") == 200
    post(admin, "/products/mapping", {"channel": "store", "external_id": "unknown", "sku": "VT-002"})
    oid = post(admin, "/orders/import", {"orders": [order]})["results"][0]["id"]
    assert post(admin, f"/orders/{oid}/reserve")["status"] == "exception"
    assert ledger()["available"] == 1
    order["external_id"] = "digital"
    order["lines"] = [{"external_product_id": "store-196", "qty": 1, "price": "6000"}]
    did = post(admin, "/orders/import", {"orders": [order]})["results"][0]["id"]
    post(admin, f"/orders/{did}/reserve")
    post(admin, "/simulator", {"order_id": did})
    post(admin, f"/orders/{did}/ship")
    trace = admin.get(f"/orders/{did}").json()
    assert trace["movements"] == [] and trace["margin"]["cogs"] > 0


def test_two_fifo_layers_stocktake_and_idempotent_receipt(admin):
    move = {
        "sku": "VT-001",
        "warehouse": "N",
        "kind": "receipt",
        "quantity": 3,
        "unit_cost": "100",
        "request_key": "ui-1",
    }
    post(admin, "/stock/movements", move)
    assert post(admin, "/stock/movements", move)["duplicate"]
    assert admin.post("/stock/movements", json={**move, "quantity": 5}).status_code == 409
    assert ledger()["available"] == 4
    order = {
        "external_id": "two-layers",
        "channel": "store",
        "warehouse": "N",
        "lines": [{"external_product_id": "store-001", "qty": 3, "price": "999.99"}],
    }
    oid = post(admin, "/orders/import", {"orders": [order]})["results"][0]["id"]
    post(admin, f"/orders/{oid}/reserve")
    adjust = {**move, "kind": "inventory", "quantity": 1, "request_key": "ui-2"}
    assert admin.post("/stock/movements", json=adjust).status_code == 409
    post(admin, "/simulator", {"order_id": oid})
    post(admin, f"/orders/{oid}/ship")
    assert admin.get(f"/orders/{oid}").json()["margin"]["cogs"] == 724.7
    post(admin, f"/orders/{oid}/return")
    assert ledger()["available"] == 4
    post(admin, "/stock/movements", adjust)
    assert ledger()["available"] == 1


def test_actual_optimistic_conflict_after_preview(admin):
    post(admin, "/settings", {"owner_price": "erp", "owner_stock": "TradeCore", "tax_rate": "0.06"})
    job = post(admin, "/sync/preview", {"source": "oneC"})
    before = admin.get("/products/VT-003").json()["product"]
    post(
        admin,
        "/stock/movements",
        {
            "sku": "VT-003",
            "warehouse": "N",
            "kind": "receipt",
            "quantity": 1,
            "unit_cost": "263.15",
            "request_key": "ui-version-change",
        },
    )
    post(admin, f"/sync/{job['id']}/execute")
    with connect() as db:
        page = process_page(db)
        assert page["rows"][0]["outcome"] == "version"
    after = admin.get("/products/VT-003").json()["product"]
    assert after["price"] == before["price"]
    assert after["version"] == before["version"] + 1
    assert admin.get("/reconciliation").json()["issues"][0]["reason"] == "version"


def test_rounding_reconciliation_across_sku(admin):
    order = {
        "channel": "store",
        "external_id": "multi-01",
        "warehouse": "N",
        "fee": "7.61",
        "shipping": "111.11",
        "lines": [
            {"external_product_id": "store-" + code, "qty": 1, "price": "11.11"}
            for code in ("196", "197", "198")
        ],
    }
    oid = post(admin, "/orders/import", {"orders": [order]})["results"][0]["id"]
    post(admin, f"/orders/{oid}/reserve")
    post(admin, "/simulator", {"order_id": oid})
    post(admin, f"/orders/{oid}/ship")
    values = admin.get(f"/orders/{oid}").json()["margin"]
    assert (values["fee"], values["shipping"], values["tax"]) == (7.61, 111.11, 2)


def test_admin_only_confirmed_demo_reset(admin):
    with login("operator") as operator:
        assert operator.post("/demo/reset", json={"confirmation": "СБРОС ДЕМО"}).status_code == 403
    assert admin.post("/demo/reset", json={"confirmation": "no"}).status_code == 422
    post(admin, "/orders/500/reserve")
    assert post(admin, "/demo/reset", {"confirmation": "СБРОС ДЕМО"}) == {"reset": True}
    assert admin.get("/session").status_code == 401
    assert count("sales_order") == 500 and ledger()["available"] == 1


def test_purchase_key_covers_request_even_below_minimum(admin):
    body = {"sku": "VT-001", "warehouse": "N", "as_of": "2026-12-14", "quantity": 1}
    offers = post(admin, "/purchase-orders/preview", body)["offers"]
    offer = next(row for row in offers if row["moq"] == 12)
    draft = dict(body, request_key="manual-order-1", offer_id=offer["id"])
    purchase = post(admin, "/purchase-orders", draft)
    assert post(admin, "/purchase-orders", draft) == purchase
    for change in ({"quantity": 2}, {"quantity": None}, {"as_of": "2026-12-15"}, {"sku": "VT-002"}):
        assert admin.post("/purchase-orders", json={**draft, **change}).status_code == 409
    with connect() as db:
        db.execute("UPDATE purchase_order SET request_fingerprint=NULL WHERE id=%s", (purchase["id"],))
    assert admin.post("/purchase-orders", json=draft).status_code == 409


def test_purchase_concurrent_key_collision_across_skus(admin):
    barrier = Barrier(2)

    def draft(sku):
        with login("operator") as operator:
            body = {"sku": sku, "warehouse": "N", "as_of": "2026-12-14", "quantity": 2}
            offer = post(operator, "/purchase-orders/preview", body)["offers"][0]
            barrier.wait(timeout=10)
            payload = dict(body, request_key="joined-request-1", offer_id=offer["id"])
            return operator.post("/purchase-orders", json=payload).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(draft, ("VT-001", "VT-002"))) == [200, 409]
    with connect() as db:
        sql = "SELECT count(*) AS n FROM purchase_order WHERE request_key='joined-request-1'"
        assert record(db, sql)["n"] == 1
