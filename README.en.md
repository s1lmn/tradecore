# TradeCore · Commerce operations lab

A single-tenant inventory and purchasing demo for a fictional seller. **Two orders race for the last unit.** One acquires a PostgreSQL-backed reservation; the other enters an exception queue. Compare landed supplier quotes, approve a purchase, receive stock, verify a simulated payment and inspect the FIFO contribution of each line.

[Watch the walkthrough](docs/video/tradecore.mp4) · [Local WooCommerce exchange](docs/video/woocommerce.mp4) · [Verification](VERIFICATION.md) · [Русский](README.md)

Run **docker compose up --build** and open <http://localhost:3044>. Select the local administrator role, click **Открыть демо**, then reserve orders **WEB-0500** and **WEB-0499**. The seeded database contains 500 orders, 200 products, two warehouses and five suppliers. All data are synthetic. The interface is Russian, with a shared locale and label module.

Native Linux x86-64 alternative: **./scripts/local.sh** with Python 3.12 and Node 24. This startup path and the full Chromium journey were run locally. Compose configuration was validated, not launched on the original host.

Stack: Next.js, TypeScript, FastAPI, PostgreSQL, Redis. No live merchant keys or purchases required. A separate **real local** WordPress/WooCommerce lab verified 10 product imports, 3 orders, one permitted price update and read-back. Remote ERP, marketplace and payment APIs have read adapters and fixture-level contract tests only. Do not expose the local role selector or use this as production accounting software.
