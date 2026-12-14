# TradeCore · Commerce operations lab

A single-tenant inventory and purchasing demo for a fictional seller. **Two orders race for the last unit.** One acquires a PostgreSQL-backed reservation; the other enters an exception queue. Compare landed supplier quotes, approve a purchase, receive stock, verify a simulated payment and inspect the FIFO contribution of each line.

[73-second walkthrough](https://github.com/s1lmn/tradecore/raw/refs/heads/main/docs/video/tradecore.mp4) · [Warehouse transfer](docs/images/transfer.png) · [Local WooCommerce exchange](https://github.com/s1lmn/tradecore/raw/refs/heads/main/docs/video/woocommerce.mp4) · [Verification](VERIFICATION.md) · [Русский](README.md)

**Can you fulfill the second order without buying more stock?** Transfer one free unit from South to North in **Склады → Движение → Перемещение**. Both warehouse entries commit together. The original FIFO costs survive, and restricted stock stays put. [Tests](tests/test_transfers.py) race a reservation against a transfer, replay the request, inject an interruption after the first debit and sell from mixed lots. The video covers the purchase route; the transfer is a separate, newer flow.

For a similar integration, start with two redacted orders, a stock export and the source of truth for inventory. Accept the pilot only if a replay changes no quantity and the item ledger, reservations and costs reconcile. In-transit stock and split fulfillment are outside this demo.

Run **docker compose up --build** and open <http://localhost:3044>. Select the local administrator role, click **Открыть демо**, then reserve orders **WEB-0500** and **WEB-0499**. The seeded database contains 500 orders, 200 products, two warehouses and five suppliers. All data are synthetic. The interface is Russian, with a shared locale and label module.

Native Linux x86-64 alternative: **./scripts/local.sh** with Python 3.12 and Node 24. This startup path and the Chromium journey were run locally. [GitHub Actions](https://github.com/s1lmn/tradecore/actions/workflows/verify.yml) runs the full Compose stack.

Stack: Next.js, TypeScript, FastAPI, PostgreSQL, Redis. No live merchant keys or purchases required. A separate **real local** WordPress/WooCommerce lab verified 10 product imports, 3 orders, one permitted price update and read-back. Remote ERP, marketplace and payment APIs have read adapters and fixture-level contract tests only. Do not expose the local role selector or use this as production accounting software.
