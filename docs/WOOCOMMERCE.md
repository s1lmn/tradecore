# Отдельная лаборатория WooCommerce

**Режим: Local real.** Это настоящий WordPress и WooCommerce с синтетическими данными, не запросы к действующему магазину. Результат: [первый обмен](evidence/woo-result.json), [повтор](evidence/woo-replay.json), [запись экрана](video/woocommerce.mp4).

Новая проверка 15.12.2026: [чистый магазин](evidence/woo-fresh-result.json) и [повтор](evidence/woo-fresh-replay.json). На чистой установке исходная цена 410 ₽. Ссылки выше относятся к записи экрана с ранее изменённой ценой 469,90 ₽. Теперь перед PUT адаптер повторно сверяет ожидаемую цену. Даже эта проверка не заменяет блокировку сторонних записей между последним GET и PUT.

## Подготовка

1. Поднимите нативный TradeCore по [инструкции](../RUNBOOK.md). Для опыта нужен исходный набор, владельцы цены и остатков — TradeCore. Не подставляйте адреса рабочих систем.
2. На той же машине подготовьте отдельную одноразовую MariaDB только на 127.0.0.1:3404, пустую БД **trade** в utf8mb4, пользователя tradecore с правами только на эту базу и случайным паролем в переменной LAB_DB_PASS. Это не PostgreSQL TradeCore. Установите PHP с mysqli, JSON, mbstring, curl, XML и zip, WP-CLI и openssl. Стенд проверен на WordPress 7.2, WooCommerce 11.3.2, PHP 8.4, MariaDB 11.8. Для безопасности используйте изолированное окружение и сверяйте подписи дистрибутивов.
3. Откройте отдельный терминал в корне TradeCore. Используйте только новую директорию вне дерева Git. При первой установке необходимы публичные дистрибутивы с wordpress.org; заранее скачанные архивы можно распаковать в те же каталоги. Команды рассчитаны на Bash.

~~~bash
set -eu
: "$LAB_DB_PASS"
umask 077
WP="$(mktemp -d)"
wpc() { wp --path="$WP" "$@"; }
wpc core download --version=7.2
wpc config create --dbname=trade --dbhost=127.0.0.1:3404 \
  --dbuser=tradecore --dbpass="$LAB_DB_PASS" --skip-salts --extra-php <<'PHP'
define('WP_ENVIRONMENT_TYPE', 'local');
define('DISABLE_WP_CRON', true);
define('AUTOMATIC_UPDATER_DISABLED', true);
PHP
for key in AUTH_KEY SECURE_AUTH_KEY LOGGED_IN_KEY NONCE_KEY AUTH_SALT SECURE_AUTH_SALT LOGGED_IN_SALT NONCE_SALT; do
  wpc config set "$key" "$(openssl rand -hex 48)"
done
wpc core install --url=http://127.0.0.1:8404 --title='TradeCore Local Lab' \
  --admin_user=tcadmin --admin_password="$(openssl rand -hex 24)" \
  --admin_email=qa@example.invalid --skip-email
wpc plugin install woocommerce --version=11.3.2
wpc config set WP_HTTP_BLOCK_EXTERNAL true --raw
wpc plugin activate woocommerce
wpc eval-file "$PWD/scripts/woo-fixtures.php"
export TC_WOO_URL=http://127.0.0.1:8404 TC_WOO_USER=tcadmin
export TC_WOO_PASS="$(wpc user application-password create tcadmin 'TradeCore loopback' --porcelain)"
php -S 127.0.0.1:8404 -t "$WP" >"$WP/../$(basename "$WP").log" 2>&1 &
WP_PID=$!
~~~

Используется WordPress Application Password по loopback в WP_ENVIRONMENT_TYPE=local, а не пароль администратора. Не отключайте обязательный HTTPS на обычных установках. Если нужен снимок товара с иллюстрацией, установите GD либо Imagick и импортируйте изображение:

~~~bash
wpc media import "$PWD/examples/vector-cable.png" \
  --post_id="$(wpc eval 'echo wc_get_product_id_by_sku("WC-001");')" --featured_image
~~~

## Обмен и контроль

Продолжите в том же терминале, без вывода переменных. Нативный TradeCore должен оставаться запущенным.

~~~bash
export APP_MODE=local
export DATABASE_URL="postgresql://tradecore:$(cat .local-demo/dbpass)@127.0.0.1:5544/tradecore_demo"
.local-demo/env/bin/python -m scripts.woo_exchange --confirm-local --price 449.90
.local-demo/env/bin/python -m scripts.woo_exchange --confirm-local --price 449.90
~~~

- Первый вызов читает WC REST v3, 10 SKU WC-001…010, их остаток 11…20 шт., три неоплаченных заказа. Для начальной партии принята учебная стоимость 250 ₽. Сумма среза — 155 шт.; это не команда безусловно заменять остаток на каждом последующем прогоне.
- Поле для записи одно: regular_price у Vector Cable 01 на этой установке. Цена после создания фикстуры — 410 ₽, а в записи экрана использована повторная сессия лаборатории. Скрипт проверяет SKU, имя, базу, состояние и цену до изменения. В ответе **read_back** должен совпасть с целью. Проверяется отдельный GET, не только результат PUT.
- Второй вызов: inserted_products=0, inserted_orders=0, write=false. Ищите WC- в каталоге и WOO- в заказах. В «Интеграциях» отобразится «WooCommerce · Local real». В audit_event фиксируются woo_import, woo_intent и woo_read_back.
- Для повторения ролика вместо этих вызовов используйте на чистом TradeCore `python -m scripts.record_woo --confirm-local` в dev-окружении из [сценария](../DEMO.md). Для чтения сайта применяется адрес /?product=vector-cable-01, то есть стандартные постоянные ссылки WordPress без перезаписи путей. Фактический номер товара назначает WordPress.
- При неизвестном результате записи сначала перечитайте цену, проверьте журнал. Версионной блокировки WordPress на весь интервал GET → PUT здесь нет. Не допускайте параллельных редакторов. Если состояние лаборатории непонятно, безопаснее начать с новых пустых баз, чем перезаписывать неизвестные данные.

## Завершение

В одноразовом WordPress с единственным созданным пользователем тестовой интеграции отзовите пароль, остановите PHP и отключите отдельную тестовую БД. Не применяйте команды к чужой установке.

~~~bash
wpc user application-password list tcadmin --fields=uuid,name
# Возьмите UUID только из строки TradeCore loopback:
wpc user application-password delete tcadmin "$LAB_APPLICATION_UUID"
kill "$WP_PID"
unset LAB_DB_PASS DATABASE_URL TC_WOO_PASS TC_WOO_USER TC_WOO_URL
~~~

Проверенные контракты: [WooCommerce REST API](https://developer.woocommerce.com/docs/apis/rest-api/) и [WP-CLI Application Password](https://developer.wordpress.org/cli/commands/user/application-password/).
