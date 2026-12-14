"""Film a real change to the one approved synthetic product on the isolated loopback lab."""

import argparse
import json
import os

from playwright.sync_api import expect

from api.connectors import LocalWoo
from api.db import money
from scripts.e2e import BASE, click, close, go
from scripts.record_demo import TEMP, Clip, record
from scripts.woo_exchange import run


def exchange(clip: Clip):
    p = clip.page
    base = os.environ["TC_WOO_URL"]
    with LocalWoo(base, os.environ["TC_WOO_USER"], os.environ["TC_WOO_PASS"]) as client:
        client.verify()
        original = next(x for x in client.page("products").items if x["sku"] == "WC-001")
        before = str(money(original["regular_price"]))
        price = money("469.90" if before != "469.90" else "449.90")
        clip.mark(
            "WooCommerce   /   Настоящий локальный магазин, товар WC-001. Исходная цена: " + before + " ₽."
        )
        p.goto(base + "/?product=vector-cable-01", wait_until="domcontentloaded")
        expect(p.locator("body")).to_contain_text(before)
        clip.hold(4.2)
        clip.mark(
            "REST v3   /   Читаем каталог, остатки и заказы. Разрешено менять только regular_price одной фикстуры."
        )
        result = run(client, price)
        assert result["write"] and money(result["read_back"]) == price
        assert result["inserted_products"] == 10 and result["inserted_orders"] == 3
        (TEMP / "woo-result.json").write_text(json.dumps(result, indent=2))
        clip.mark(
            "Проверка   /   Повторный GET подтвердил " + str(price) + " ₽. Обновляем витрину WooCommerce."
        )
        p.reload(wait_until="domcontentloaded")
        expect(p.locator("body")).to_contain_text(str(price))
        clip.hold(4.2)
        p.goto(BASE)
        click(p, "Открыть демо")
        go(p, "Товары")
        clip.mark("TradeCore   /   Десять новых SKU. Карточка хранит историю цены и источник синхронизации.")
        p.get_by_placeholder("Товар, SKU, штрихкод").fill("WC-")
        expect(p.locator("tbody tr")).to_have_count(10)
        clip.hold(3.2)
        click(p, "Карточка WC-001")
        click(p, "История цены")
        clip.hold(3.7)
        close(p)
        go(p, "Заказы")
        p.get_by_placeholder("Номер или SKU").fill("WOO-")
        expect(p.locator("tbody tr")).to_have_count(3)
        clip.mark("Заказы   /   Три заказа WooCommerce. Состояние «Новый» не означает оплату.")
        clip.hold(4)
        go(p, "Интеграции")
        p.get_by_text("WooCommerce · Local real", exact=True).scroll_into_view_if_needed()
        clip.mark(
            "Журнал   /   Импорт и подтверждение новой цены записаны. Повторим обмен с тем же значением."
        )
        replay = run(client, price)
        assert not replay["write"] and replay["inserted_products"] == 0 and replay["inserted_orders"] == 0
        (TEMP / "woo-replay.json").write_text(json.dumps(replay, indent=2))
        clip.hold(2)
        p.reload()
        p.get_by_text("WooCommerce · Local real", exact=True).scroll_into_view_if_needed()
        clip.mark(
            "Повтор   /   Ноль новых товаров, ноль новых заказов. Повторная запись цены не потребовалась."
        )
        clip.hold(5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm-local", action="store_true", required=True)
    parser.parse_args()
    record("woocommerce", exchange)
