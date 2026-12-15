# TradeCore · Commerce operations lab

**[Open the public demo](https://egor-ivanov-demo-lab.s1lm3n.chatgpt.site/tradecore/index.html)** · Synthetic data, browser-local reset, no connection to production systems.

A single-tenant inventory and purchasing demo for a fictional seller. **Two orders race for the last unit.** One acquires a PostgreSQL-backed reservation; the other enters an exception queue. Compare landed supplier quotes, approve a purchase, receive stock, verify a simulated payment and inspect the FIFO contribution of each line.

**[Try the browser-only model](public-demo/)** · [Desktop](docs/images/interactive.png) · [Mobile](docs/images/interactive-mobile.png) · [Website materials](docs/portfolio.md)

Open `public-demo/index.html` from the downloaded repo, switch to EN and choose a transfer or a purchase. Ship the first order, then return it. In this example the contribution moves from **₽256.20 to −₽149.70** because delivery and fees remain. The three-file exercise uses temporary browser memory only, not the underlying database.

[73-second walkthrough](https://github.com/s1lmn/tradecore/raw/refs/heads/main/docs/video/tradecore.mp4) · [Warehouse transfer](docs/images/transfer.png) · [Local WooCommerce exchange](https://github.com/s1lmn/tradecore/raw/refs/heads/main/docs/video/woocommerce.mp4) · [Verification](VERIFICATION.md) · [Русский](README.md)

**Can you fulfill the second order without buying more stock?** Transfer one free unit from South to North in **Склады → Движение → Перемещение**. Both warehouse entries commit together. The original FIFO costs survive, and restricted stock stays put. [Tests](tests/test_transfers.py) race a reservation against a transfer, replay the request, inject an interruption after the first debit and sell from mixed lots. The video covers the purchase route; the transfer is a separate, newer flow.

**Measured in a disposable lab:** 27 passing tests and 8 browser sections. Eight concurrent submissions of one purchase request produced one purchase order. A changed quantity under the same key was rejected even when both requests implied the same 12-unit minimum. A [real local WooCommerce replay](docs/evidence/woo-fresh-replay.json) left the product version unchanged.

For a similar integration, start with two redacted orders, a stock export and the source of truth for inventory. Accept the pilot only if a replay changes no quantity and the item ledger, reservations and costs reconcile. In-transit stock and split fulfillment are outside this demo.

Run **docker compose up --build** and open <http://localhost:3044>. Select the local administrator role, click **Открыть демо**, then reserve orders **WEB-0500** and **WEB-0499**. The seeded database contains 500 orders, 200 products, two warehouses and five suppliers. All data are synthetic. The interface is Russian, with a shared locale and label module.

Native Linux x86-64 alternative: **./scripts/local.sh** with Python 3.12 and Node 24. This startup path and the Chromium journey were run locally. [GitHub Actions](https://github.com/s1lmn/tradecore/actions/workflows/verify.yml) runs the full Compose stack.

Stack: Next.js, TypeScript, FastAPI, PostgreSQL, Redis. No live merchant keys or purchases required. A separate **real local** WordPress/WooCommerce lab verified 10 product imports, 3 orders, one permitted price update and read-back. Remote ERP, marketplace and payment APIs have read adapters and fixture-level contract tests only. Do not expose the local role selector or use this as production accounting software.
