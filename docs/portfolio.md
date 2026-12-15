# TradeCore · материалы для eloshkarev.ru

**RU / Автоматизация торговли.** Два заказа на последний хаб. Система резервирует одну штуку и показывает, где взять вторую. Менеджер выбирает между перемещением и закупкой, а после отгрузки видит, сколько осталось после себестоимости, доставки, комиссии и оценки налога.

**EN / Commerce automation.** Two orders compete for one unit. TradeCore reserves it once and gives the operator a choice: move stock or replenish it. A FIFO ledger explains each shipment's contribution and the impact of a return.

**Подпись к доказательству / Evidence.** Нативный учебный стенд, 500 заказов, 200 SKU. В тесте повторной подачи восемь запросов создали одну закупку. Локальный WooCommerce: 10 товаров и 3 заказа, при повторе 0 вставок. / Local synthetic lab: 500 orders, 200 SKUs. Eight concurrent submissions yielded one purchase. Local WooCommerce: 10 items and 3 orders, zero duplicate inserts on replay.

- Страница: [кейс](index.html). Обложки: [1280 px](images/interactive.png), [375 px](images/interactive-mobile.png). Alt: «Северный склад пуст для второго заказа, на Южном семь свободных штук».
- Видео приложения: [73 с](video/tradecore.mp4), [WooCommerce, 30 с](video/woocommerce.mp4). [Отчёт](../VERIFICATION.md) · [Репозиторий](https://github.com/s1lmn/tradecore).
- Кнопка: «Решить дефицит» / “Resolve the shortage”. Скопировать только содержимое [public-demo](../public-demo/) на отдельный статический адрес. Не указывать URL до публикации и проверки. Витрина в браузере и серверная лаборатория отличаются.
- Next.js, FastAPI, PostgreSQL, Redis, WooCommerce. Без живых платежей и удалённых кабинетов. Это личная демонстрация, не результат клиента.
