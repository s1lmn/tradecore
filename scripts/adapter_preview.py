"""One bounded read from an explicitly configured test source. Never prints records, names or tokens."""

import argparse
import json
import os
from datetime import datetime
from pathlib import Path

from api.connectors import AdapterError, MoySklad, OneC, Ozon, Page, Wildberries, WooCommerce


def read(args: argparse.Namespace) -> Page:
    env = os.environ
    if args.source == "oneC":
        if not args.mapping:
            raise ValueError("A mapping checked against test metadata is required")
        mapping = json.loads(args.mapping.read_text())
        with OneC(env["TC_1C_PUBLICATION"], env["TC_1C_USER"], env["TC_1C_PASSWORD"], mapping) as onec:
            return onec.page(args.resource, int(args.cursor or "0"))
    if args.source == "moysklad":
        with MoySklad(env["TC_MOYSKLAD_TOKEN"]) as ms:
            return ms.page(args.resource, int(args.cursor or "0"))
    if args.source == "woo":
        with WooCommerce(env["TC_WOO_URL"], env["TC_WOO_USER"], env["TC_WOO_PASS"]) as woo:
            return woo.page("products" if args.resource == "stock" else args.resource, int(args.cursor or "1"))
    if args.resource == "products":
        raise ValueError("Use stock or orders")
    if args.resource == "orders":
        if not args.since or not args.to:
            raise ValueError("Supply --since and --to")
        since = datetime.fromisoformat(args.since)
        end = datetime.fromisoformat(args.to)
        if not since.tzinfo or not end.tzinfo or not 0 < (end - since).total_seconds() <= 86400 * 7:
            raise ValueError("Use an explicit time zone and a range of at most seven days")
    if args.source == "ozon":
        with Ozon(env["TC_OZON_CLIENT_ID"], env["TC_OZON_KEY"]) as oz:
            if args.resource == "orders":
                return oz.orders(args.since, args.to, int(args.cursor or "0"))
            return oz.stock(args.cursor)
    if args.source == "wb":
        with Wildberries(env["TC_WB_SANDBOX_TOKEN"]) as wb:
            if args.resource == "orders":
                return wb.orders(int(since.timestamp()), int(end.timestamp()), int(args.cursor or "0"))
            return wb.stock(args.warehouse, args.chrt_ids)
    raise ValueError("Unknown adapter")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", choices=["oneC", "moysklad", "ozon", "wb", "woo"])
    parser.add_argument("resource", choices=["products", "orders", "stock"])
    parser.add_argument("--confirm-authorized-read", action="store_true", required=True)
    parser.add_argument("--cursor", default="")
    parser.add_argument("--since")
    parser.add_argument("--to")
    parser.add_argument("--warehouse", type=int, default=0)
    parser.add_argument("--chrt-ids", type=int, nargs="+", default=[])
    parser.add_argument("--mapping", type=Path)
    args = parser.parse_args()
    if os.getenv("APP_MODE", "local") != "local":
        parser.error("Read adapters are disabled outside the local environment")
    try:
        page = read(args)
    except (AdapterError, KeyError, ValueError, TypeError, OSError, AttributeError) as e:
        parser.error(
            f"Read failed ({type(e).__name__}). Check credentials, mapping, quota and approved endpoint."
        )
    print(
        json.dumps(
            {
                "source": args.source,
                "resource": args.resource,
                "rows": len(page.items),
                "more": bool(page.cursor),
                "changes": 0,
                "purpose": "authorized read only",
            }
        )
    )


if __name__ == "__main__":
    main()
