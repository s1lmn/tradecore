"""Bounded, read-only HTTP clients. No URL supplied by browser users is ever fetched."""

import random
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit

import httpx


class AdapterError(Exception):
    """Stable public message instead of response bodies, headers or credentials."""


def retry_delay(attempt: int, retry_after: str | None) -> float:
    minimum = 0.0
    if retry_after:
        try:
            minimum = float(retry_after)
        except ValueError:
            try:
                minimum = (parsedate_to_datetime(retry_after) - datetime.now(timezone.utc)).total_seconds()
            except (TypeError, ValueError, OverflowError):
                minimum = 0
    return max(minimum, min(12, 2**attempt) + random.uniform(0, 0.25))


@dataclass
class Page:
    items: list[dict]
    cursor: str | None


class Service:
    def __init__(self, base: str, *, transport: httpx.BaseTransport | None = None, **kwargs: Any):
        self.http = httpx.Client(
            base_url=base, timeout=8, follow_redirects=False, trust_env=False, transport=transport, **kwargs
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.http.close()

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        if not path.startswith("/") or path.startswith("//") or ".." in path:
            raise AdapterError("Invalid path")
        write = (
            method != "GET"
            and path not in ("/v3/posting/fbs/list", "/v4/product/info/stocks")
            and not path.startswith("/api/v3/stocks/")
        )
        for attempt in range(3):
            try:
                response = self.http.request(method, path, **kwargs)
                if response.status_code == 429 and not write and attempt < 2:
                    delay = retry_delay(attempt, response.headers.get("retry-after"))
                    if delay > 20:
                        raise AdapterError("Rate limited; keep cursor and retry later")
                    time.sleep(delay)
                    continue
                response.raise_for_status()
                if len(response.content) > 10_485_760:
                    raise AdapterError("Response too large")
                return response.json()
            except (httpx.TimeoutException, httpx.NetworkError) as e:
                if write or attempt >= 2:
                    raise AdapterError("Connection failed; reconcile before writing again") from e
                time.sleep(retry_delay(attempt, None))
            except (httpx.HTTPError, ValueError) as e:
                raise AdapterError("Invalid or rejected provider response") from e
        raise AdapterError("Retry budget depleted")


class MoySklad(Service):
    def __init__(self, token: str, **opts):
        super().__init__(
            "https://api.moysklad.ru/api/remap/1.2",
            headers={
                "Authorization": "Bearer " + token,
                "Accept-Encoding": "gzip",
                "Accept": "application/json;charset=utf-8",
            },
            **opts,
        )

    def page(self, resource: str, offset: int = 0) -> Page:
        path = {
            "products": "/entity/product",
            "orders": "/entity/customerorder",
            "stock": "/report/stock/all",
        }[resource]
        params = {"limit": "100", "offset": str(offset)}
        if resource == "orders":
            params["expand"] = "positions"
        data = self.request("GET", path, params=params)
        rows = data["rows"]
        more = offset + len(rows) < int(data.get("meta", {}).get("size", 0))
        return Page(rows, str(offset + len(rows)) if more and rows else None)


class OneC(Service):
    """The entity set AND property names must be checked against test $metadata."""

    def __init__(self, publication: str, login: str, password: str, mapping: dict, **opts):
        url = urlsplit(publication)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.query
            or url.fragment
            or url.username
            or ".." in url.path
        ):
            raise AdapterError("Require an operator-configured HTTPS test publication")
        super().__init__(publication, auth=(login, password), **opts)
        self.mapping = mapping

    def page(self, resource: str, offset: int = 0) -> Page:
        conf = self.mapping[resource]
        keys = list(conf["fields"].values())
        if not all(re.fullmatch(r"[\w]{1,120}", name) for name in [conf["entity"], *keys]):
            raise AdapterError("Invalid OData identifier")
        data = self.request(
            "GET",
            "/" + conf["entity"],
            params={
                "$format": "json",
                "$top": "100",
                "$skip": str(offset),
                "$select": ",".join(keys),
                "$orderby": keys[0],
            },
        )
        try:
            rows = [{key: row[field] for key, field in conf["fields"].items()} for row in data["value"]]
        except KeyError as e:
            raise AdapterError("Check publication schema against mapping") from e
        return Page(rows, str(offset + len(rows)) if len(rows) == 100 else None)


class Ozon(Service):
    def __init__(self, client_id: str, key: str, **opts):
        super().__init__(
            "https://api-seller.ozon.ru", headers={"Client-Id": client_id, "Api-Key": key}, **opts
        )

    def orders(self, since: str, to: str, offset: int = 0) -> Page:
        data = self.request(
            "POST",
            "/v3/posting/fbs/list",
            json={"dir": "ASC", "filter": {"since": since, "to": to}, "limit": 100, "offset": offset},
        )["result"]
        return Page(data["postings"], str(offset + len(data["postings"])) if data["has_next"] else None)

    def stock(self, cursor: str = "") -> Page:
        data = self.request(
            "POST",
            "/v4/product/info/stocks",
            json={"filter": {"visibility": "ALL"}, "limit": 100, "cursor": cursor},
        )
        return Page(data["items"], data.get("cursor") or None)


class Wildberries(Service):
    def __init__(self, token: str, *, sandbox: bool = True, **opts):
        host = "marketplace-api-sandbox" if sandbox else "marketplace-api"
        super().__init__(f"https://{host}.wildberries.ru", headers={"Authorization": token}, **opts)

    def orders(self, date_from: int, date_to: int, cursor: int = 0) -> Page:
        data = self.request(
            "GET",
            "/api/v3/orders",
            params={"limit": 100, "next": cursor, "dateFrom": date_from, "dateTo": date_to},
        )
        return Page(data["orders"], str(data["next"]) if data["orders"] and data.get("next") else None)

    def stock(self, warehouse: int, chrt_ids: list[int]) -> Page:
        if not (
            1 <= len(chrt_ids) <= 1000
            and all(isinstance(i, int) and i > 0 for i in chrt_ids)
            and isinstance(warehouse, int)
            and warehouse > 0
        ):
            raise AdapterError("Warehouse and 1–1000 size IDs required")
        data = self.request("POST", f"/api/v3/stocks/{warehouse}", json={"chrtIds": chrt_ids})
        return Page(data["stocks"], None)


class WooCommerce(Service):
    """WordPress REST authentication. Writes exist only in a dedicated LocalWoo subclass."""

    def __init__(self, base: str, user: str, password: str, **opts):
        url = urlsplit(base)
        self.local = bool(re.fullmatch(r"http://127\.0\.0\.1:\d{4,5}", base))
        if not self.local and (
            url.scheme != "https" or not url.hostname or url.query or url.username or url.fragment
        ):
            raise AdapterError("HTTPS required outside the loopback lab")
        super().__init__(base, auth=(user, password), **opts)

    def page(self, resource: str, page: int = 1) -> Page:
        if resource not in ("products", "orders"):
            raise AdapterError("Read products or orders")
        rows = self.request(
            "GET",
            "/",
            params={
                "rest_route": "/wc/v3/" + resource,
                "per_page": 100,
                "page": page,
                "orderby": "id",
                "order": "asc",
            },
        )
        return Page(rows, str(page + 1) if len(rows) == 100 else None)

    def product(self, pid: int) -> dict:
        return self.request("GET", "/", params={"rest_route": f"/wc/v3/products/{int(pid)}"})


class LocalWoo(WooCommerce):
    def verify(self) -> None:
        if (
            not self.local
            or self.request("GET", "/", params={"rest_route": "/"})["name"] != "TradeCore Local Lab"
        ):
            raise AdapterError("Not the local lab")

    def set_price(self, pid: int, price: str, *, expected: Decimal) -> dict:
        self.verify()
        product = self.product(pid)
        if product["sku"] != "WC-001" or product["name"] != "Vector Cable 01":
            raise AdapterError("Only the WC-001 synthetic fixture may be updated")
        try:
            current = Decimal(str(product.get("regular_price")))
        except InvalidOperation as error:
            raise AdapterError("Missing or invalid Woo price") from error
        if not current.is_finite() or current != expected:
            raise AdapterError("Woo price changed since preview; reconcile before writing")
        return self.request(
            "PUT", "/", params={"rest_route": f"/wc/v3/products/{pid}"}, json={"regular_price": price}
        )
