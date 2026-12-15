# Матрица требований

Измерения и фактические границы указаны в [протоколе](VERIFICATION.md). Ни локальный эмулятор, ни тест транспорта не приравниваются к работе с удалённым кабинетом.

| ID | Где реализовано | Проверка |
|---|---|---|
| TC-01 | api/orders.py: map_product; product, channel_product, mapping_history, price_history; web/app/inventory.tsx | test_sku_mapping_digital_and_atomic_multiline_order, scripts/e2e.py |
| TC-02 | stock_movement, balances, cost_layer, allocation; receipt / transition | A1, A3, test_two_fifo_layers_stocktake_and_idempotent_receipt |
| TC-03 | import_order; FROM / TO; sales_order + order_line | A1–A3; многопозиционный заказ, повтор и запрещённые переходы |
| TC-04 | api/procurement.py; web/app/procurement.tsx; examples/prices.csv | A4 и браузерная приёмка |
| TC-05 | api/connectors.py, scripts/adapter_preview.py, scripts/woo_exchange.py, examples/one-c-map.json | A5; тесты маршрутов МойСклад и конфигурации 1С без удалённых ключей |
| TC-06 | Ozon.orders / stock, Wildberries.orders / stock; simulator sync | tests/test_adapters.py: методы чтения, chrtIds и курсор; браузерный цикл симулятора |
| TC-07 | api/sync.py, api/worker.py, migrations/002_sync.sql | A7 + test_actual_optimistic_conflict_after_preview; e2e с живым worker |
| TC-08 | api/payments.py: simulate, process, yookassa_test | A2, A6, mock-проверка test=true и отклонение non-test объекта |
| TC-09 | SQL margins, allocation, режим цифровых товаров | A3; test_rounding_reconciliation_across_sku, FIFO двух партий |
| TC-10 | api/reports.py и web/app: обзор, 7 рабочих разделов, трассировка | scripts/e2e.py, реальные снимки docs/images |
| Общие | api/auth.py, api/main.py, scripts/local.sh, compose.yaml, workflow verify.yml | серверные роли, CSRF, публичный режим, подтверждённый сброс, сборка, Chromium 375/1440 |

Основные pytest-сценарии: [tests/test_acceptance.py](tests/test_acceptance.py) и [tests/test_adapters.py](tests/test_adapters.py). Реальный A5 запускается отдельно: [инструкция](docs/WOOCOMMERCE.md). Остальные проверки не ходят во внешние магазины.

## Дополнительная проверка от 15 декабря

TC-04: отпечаток команды закупки и конкурирующие повторы — [pytest](tests/test_acceptance.py). TC-05/07: [повтор WooCommerce](docs/evidence/woo-fresh-replay.json) и [защита от устаревшей цены](tests/test_adapters.py). Безопасная витрина: [три статических файла](public-demo/) и [тест Playwright](tests/public_demo.py).
