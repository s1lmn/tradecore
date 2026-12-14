"""Contract tests use a memory transport, never third-party accounts."""

import json
from pathlib import Path

import httpx
import pytest

from api import connectors
from api.connectors import AdapterError, LocalWoo, MoySklad, OneC, Ozon, Wildberries, WooCommerce


def test_moysklad_pagination_and_no_writes():
    routes = []

    def handler(r):
        assert r.method == "GET" and r.headers["authorization"] == "Bearer fixture"
        assert r.url.host == "api.moysklad.ru" and r.url.params["offset"] == "100"
        routes.append(r.url.path)
        return httpx.Response(200, json={"rows": [{"id": "uid"}], "meta": {"size": 102}})

    with MoySklad("fixture", transport=httpx.MockTransport(handler)) as adapter:
        for resource in ("products", "orders", "stock"):
            page = adapter.page(resource, 100)
            assert page.cursor == "101" and len(page.items) == 1
    assert routes == [
        "/api/remap/1.2/entity/product",
        "/api/remap/1.2/entity/customerorder",
        "/api/remap/1.2/report/stock/all",
    ]


def test_onec_mapping_depends_on_metadata():
    mapping = json.loads(Path("examples/one-c-map.json").read_text())

    def handler(request):
        assert request.url.path.endswith("/Catalog_Номенклатура")
        assert request.url.params["$select"] == "Ref_Key,Description,Артикул"
        return httpx.Response(
            200, json={"value": [{"Ref_Key": "demo-guid", "Description": "Demo", "Артикул": "УТ-1"}]}
        )

    with OneC(
        "https://example.invalid/test/odata/standard.odata",
        "lab",
        "unused",
        mapping,
        transport=httpx.MockTransport(handler),
    ) as adapter:
        assert adapter.page("products").items == [{"external_id": "demo-guid", "name": "Demo", "sku": "УТ-1"}]
        mapping["products"]["entity"] = "../bad-path"
        with pytest.raises(AdapterError):
            adapter.page("products")
    with pytest.raises(AdapterError):
        OneC("http://example.invalid", "a", "b", {})


def test_wb_uses_size_ids_and_distinct_read_method():
    def handler(r):
        assert r.url.host == "marketplace-api-sandbox.wildberries.ru"
        if r.url.path == "/api/v3/orders":
            assert r.method == "GET" and r.url.params["next"] == "12"
            return httpx.Response(200, json={"orders": [{"id": 17}], "next": 17})
        assert r.method == "POST" and r.url.path == "/api/v3/stocks/100"
        assert json.loads(r.content) == {"chrtIds": [55, 88]}
        return httpx.Response(200, json={"stocks": [{"chrtId": 55, "amount": 10}]})

    with Wildberries("fixture", transport=httpx.MockTransport(handler)) as adapter:
        assert adapter.orders(1, 2, 12).cursor == "17"
        assert adapter.stock(100, [55, 88]).items[0]["amount"] == 10
        with pytest.raises(AdapterError):
            adapter.stock(100, [])


def test_ozon_read_post_retries_same_cursor(monkeypatch):
    attempts = []
    sleeps = []
    monkeypatch.setattr(connectors.time, "sleep", sleeps.append)

    def handler(r):
        assert r.url.host == "api-seller.ozon.ru" and r.method == "POST"
        assert r.headers["client-id"] == "42"
        if r.url.path == "/v3/posting/fbs/list":
            assert json.loads(r.content)["offset"] == 0
            return httpx.Response(
                200, json={"result": {"postings": [{"posting_number": "FBS-2"}], "has_next": True}}
            )
        assert r.url.path == "/v4/product/info/stocks"
        attempts.append(json.loads(r.content)["cursor"])
        if len(attempts) == 1:
            return httpx.Response(429, headers={"Retry-After": "3"})
        return httpx.Response(200, json={"items": [{"offer_id": "A"}], "cursor": "b"})

    with Ozon("42", "fixture", transport=httpx.MockTransport(handler)) as adapter:
        assert adapter.orders("2026-12-12T00:00:00Z", "2026-12-13T00:00:00Z").cursor == "1"
        assert adapter.stock("a").cursor == "b"
    assert attempts == ["a", "a"] and sleeps == [3.0]


def test_woo_refuses_non_lab_targets_and_never_blind_retries():
    with pytest.raises(AdapterError):
        WooCommerce("http://shop.example.invalid", "lab", "unused")
    attempts = []

    def handler(r):
        if r.method == "PUT":
            attempts.append(json.loads(r.content))
            raise httpx.ReadTimeout("Timeout")
        if r.url.params["rest_route"] == "/":
            return httpx.Response(200, json={"name": "TradeCore Local Lab"})
        return httpx.Response(200, json={"sku": "WC-001", "name": "Vector Cable 01"})

    with LocalWoo("http://127.0.0.1:8404", "lab", "unused", transport=httpx.MockTransport(handler)) as adapter:
        with pytest.raises(AdapterError):
            adapter.set_price(1, "250.40")
    assert attempts == [{"regular_price": "250.40"}]


def test_yookassa_test_only_checks_provider_response(admin, monkeypatch):
    from types import SimpleNamespace

    from api import payments

    methods = []

    def handler(request):
        methods.append(request.method)
        assert request.url.path.startswith("/v3/payments/")
        assert request.url.host == "api.yookassa.ru"
        obj = request.url.path.rsplit("/", 1)[1]
        return httpx.Response(
            200,
            json={
                "id": obj,
                "test": obj != "non-test",
                "status": "succeeded",
                "paid": True,
                "metadata": {"tradecore_order_id": "500"},
                "amount": {"value": "990.00", "currency": "RUB"},
            },
        )

    monkeypatch.setenv("ENABLE_YOOKASSA_TEST", "1")
    monkeypatch.setenv("YOOKASSA_TEST_SHOP", "100")
    monkeypatch.setenv("YOOKASSA_TEST_KEY", "test_not_a_real_credential")

    def factory(**opts):
        return httpx.Client(transport=httpx.MockTransport(handler), **opts)

    monkeypatch.setattr(payments, "httpx", SimpleNamespace(Client=factory, HTTPError=httpx.HTTPError))
    url = "/payment-events/yookassa"
    body = {"event": "payment.succeeded", "object": {"id": "non-test", "test": True}}
    assert admin.post(url, json=body).status_code == 409
    body["object"]["id"] = "test-confirmed"
    body["object"]["amount"] = {"value": "1.00"}
    assert admin.post(url, json=body).json()["status"] == "verified"
    assert admin.post(url, json=body).json()["duplicate"]
    assert methods == ["GET", "GET"]
