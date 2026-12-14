# Состав и лицензии зависимостей

Версии Python зафиксированы в [runtime](../requirements.txt), [инструментах проверки](../requirements-dev.txt) и [локальном профиле](../requirements-local.txt); JavaScript — в [package-lock](../web/package-lock.json). [Таблица зависимостей](dependencies.csv) содержит версии, группы и сведения о лицензиях по метаданным установленных пакетов и lock-файла. В ней есть транзитивные, опциональные и платформенные пакеты; это не перечень одновременно загруженных библиотек.

| Компонент | Условия стороннего компонента |
|---|---|
| FastAPI, HTTPX, redis-py, openpyxl, Next.js, React | MIT; подробности и версии в таблице. |
| psycopg и psycopg-binary | LGPL-3.0-only по метаданным поставки. |
| Onest Variable | SIL Open Font License 1.1, [текст](licenses/Onest-OFL.txt). Файлы шрифта обслуживаются локально, без сторонней CDN. |
| Lucide React | ISC и включённое уведомление о заимствованных значках, [текст](licenses/Lucide.txt). |
| PostgreSQL 16 | [PostgreSQL License](https://www.postgresql.org/about/licence/). В нативном варианте используется пакет pgserver 0.1.4 с отдельной Apache-2.0 для обёртки. |
| Redis | Сервер 6.2 в нативной лаборатории — BSD-3-Clause; в Compose выбран 7.4 с выбором RSALv2 или SSPLv1. Не смешивать сервер и MIT-клиент. См. [лицензирование Redis](https://redis.io/legal/licenses/). |
| WordPress, WooCommerce, MariaDB, PHP | Независимые установки для проверки, не входят в поставку репозитория. См. [WordPress](https://wordpress.org/about/license/), [WooCommerce](https://github.com/woocommerce/woocommerce/blob/trunk/LICENSE), [MariaDB](https://mariadb.com/kb/en/licensing-faq/), [PHP](https://www.php.net/license/). |
| Playwright, Chromium, FFmpeg | Внешние инструменты теста и записи. Использованные браузер, бинарные файлы и кодеки в репозиторий не входят. Условия FFmpeg зависят от состава сборки. |

Чтобы обновить таблицу и [OpenAPI](openapi.json), установите одновременно оба профиля в отдельное окружение Python 3.12 и выполните:

~~~bash
python -m pip install -r requirements-dev.txt -r requirements-local.txt
python -m scripts.inventory
~~~

Перечень описывает сторонние компоненты, не заменяет проверку условий конкретного дистрибутива и не предоставляет лицензию на собственный код проекта.
