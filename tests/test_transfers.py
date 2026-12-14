"""Transfer acceptance: preserved FIFO, replays, contention and atomic rollback."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

from fastapi import HTTPException

from api import orders
from api.db import connect, record, records
from api.orders import balance
from api.reports import RECONCILE

from .conftest import login
from .test_acceptance import count, post

PATH = "/stock/transfers"
ONE = {"sku": "VT-001", "warehouse": "N", "destination": "S", "quantity": 1, "request_key": "ui-last"}


def test_transfer_mixed_lots_valued_at_original_cost_and_replay(admin):
    for key, price in (("ui-a", "100.01"), ("ui-b", "123.47")):
        post(
            admin,
            "/stock/movements",
            dict(sku="VT-002", warehouse="S", kind="receipt", quantity=2, unit_cost=price, request_key=key),
        )
    before = count("stock_movement")
    move = dict(sku="VT-002", warehouse="S", destination="N", quantity=3, request_key="ui-mixed")
    result = post(admin, PATH, move)
    assert not result["duplicate"] and result["cost"] == 323.49
    assert post(admin, PATH, move) == {**result, "duplicate": True}
    assert admin.post(PATH, json={**move, "quantity": 1}).status_code == 409
    assert admin.post(PATH, json={**move, "warehouse": "N", "destination": "S"}).status_code == 409
    assert count("stock_movement") == before + 2
    with connect() as db:
        parts = records(
            db,
            "SELECT qty_left,unit_cost FROM cost_layer WHERE movement_id=%s ORDER BY id",
            (result["incoming_id"],),
        )
        assert [(p["qty_left"], p["unit_cost"]) for p in parts] == [
            (2, Decimal("100.01")),
            (1, Decimal("123.47")),
        ]
        pair = record(
            db,
            "SELECT sum(stock_delta) AS units, sum(cost_delta) AS cost FROM stock_movement WHERE id IN (%s,%s)",
            (result["id"], result["incoming_id"]),
        )
        assert pair == {"units": 0, "cost": 0}
        assert balance(db, "VT-002", "N")["available"] == 3
        assert balance(db, "VT-002", "S")["available"] == 1
        assert record(db, "SELECT count(*) AS n FROM audit_event WHERE kind='transfer'")["n"] == 1
        assert records(db, RECONCILE) == []
    sale = {
        "external_id": "AFTER-TRANSFER",
        "channel": "store",
        "warehouse": "N",
        "lines": [{"external_product_id": "store-002", "qty": 1, "price": "180"}],
    }
    oid = post(admin, "/orders/import", {"orders": [sale]})["results"][0]["id"]
    post(admin, f"/orders/{oid}/reserve")
    post(admin, "/simulator", {"order_id": oid})
    post(admin, f"/orders/{oid}/ship")
    assert admin.get(f"/orders/{oid}").json()["margin"]["cogs"] == 100.01
    assert admin.get("/reconciliation").json()["balances"] == []


def test_transfer_respects_reservations_permissions_and_erp_owner(admin):
    before = count("stock_movement")
    with login("viewer") as viewer:
        assert viewer.post(PATH, json=ONE).status_code == 403
    for invalid in (
        {"quantity": 0},
        {"quantity": 1.5},
        {"destination": "N"},
        {"request_key": "missing-prefix"},
    ):
        assert admin.post(PATH, json={**ONE, **invalid}).status_code == 422
    assert admin.post(PATH, json={**ONE, "sku": "VT-196"}).status_code == 409
    post(admin, "/orders/500/reserve")
    assert admin.post(PATH, json=ONE).status_code == 409
    post(admin, "/orders/500/cancel")
    post(admin, "/settings", {"tax_rate": "0.06", "owner_price": "TradeCore", "owner_stock": "erp"})
    assert admin.post(PATH, json=ONE).status_code == 409
    assert count("stock_movement") == before + 2


def test_race_reserve_or_transfer_last_unit_not_both(admin):
    gate = Barrier(2)

    def reserve():
        gate.wait(timeout=10)
        return post(admin, "/orders/500/reserve")["status"]

    def send(client):
        gate.wait(timeout=10)
        return client.post(PATH, json=ONE).status_code

    with login("operator") as operator, ThreadPoolExecutor(max_workers=2) as pool:
        sale, relocation = pool.submit(reserve), pool.submit(send, operator)
        state, code = sale.result(), relocation.result()
    assert (state, code) in {("reserved", 409), ("exception", 200)}
    with connect() as db:
        north = balance(db, "VT-001", "N")
        south = balance(db, "VT-001", "S")
        assert north["available"] == 0
        assert north["reserved"] == (state == "reserved")
        assert south["stock"] == (8 if code == 200 else 7)
        assert north["stock"] + south["stock"] == 8
        assert records(db, RECONCILE) == []


def test_rollback_after_source_debit_before_destination_credit(admin, monkeypatch):
    real = orders.movement
    before = count("stock_movement")
    visited = []

    def interrupt(db, wh, sku, kind, *args, **kwargs):
        visited.append(kind)
        if kind == "transfer_in":
            raise HTTPException(409, "Controlled interruption")
        return real(db, wh, sku, kind, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(orders, "movement", interrupt)
        assert admin.post(PATH, json=ONE).status_code == 409
    assert visited == ["transfer_out", "transfer_in"]
    assert count("stock_movement") == before
    with connect() as db:
        assert balance(db, "VT-001", "N")["available"] == 1
        assert balance(db, "VT-001", "S")["available"] == 7
        assert records(db, RECONCILE) == []
    assert not post(admin, PATH, ONE)["duplicate"]


def test_same_request_key_different_skus_rolls_back_loser(admin, monkeypatch):
    """Force both requests past their read of the unused key before inserting it."""
    post(
        admin,
        "/stock/movements",
        dict(sku="VT-002", warehouse="N", kind="receipt", quantity=1, unit_cost="90", request_key="ui-new"),
    )
    before = count("stock_movement")
    gate = Barrier(2)
    original = orders.take_fifo

    def synchronize(*args):
        pieces = original(*args)
        gate.wait(timeout=10)
        return pieces

    monkeypatch.setattr(orders, "take_fifo", synchronize)
    with login("operator") as operator, ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(admin.post, PATH, json=ONE)
        second = pool.submit(operator.post, PATH, json={**ONE, "sku": "VT-002"})
        statuses = first.result().status_code, second.result().status_code
    assert sorted(statuses) == [200, 409]
    assert count("stock_movement") == before + 2
    with connect() as db:
        for sku, status in zip(("VT-001", "VT-002"), statuses, strict=True):
            assert balance(db, sku, "N")["available"] == int(status == 409)
            initial_south = 7 if sku == "VT-001" else 0
            assert balance(db, sku, "S")["stock"] == initial_south + int(status == 200)
        assert record(db, "SELECT count(*) AS n FROM audit_event WHERE kind='transfer'")["n"] == 1
        assert records(db, RECONCILE) == []
