"""Run against a fresh LOCAL demo. Does not accept arbitrary hosts or send data off the loopback network."""

import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Page, expect, sync_playwright

BASE = "http://localhost:3044/"
ROOT = Path(__file__).resolve().parents[1]


def click(page: Page, name: str):
    page.get_by_role("button", name=name, exact=True).click()


def close(page: Page):
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)


def go(page: Page, name: str):
    if page.viewport_size and page.viewport_size["width"] < 950:
        click(page, "Меню")
    page.get_by_role("navigation").get_by_role("link", name=name, exact=True).click()
    expect(page.get_by_role("heading", level=1, name=name, exact=True)).to_be_visible()


def assert_layout(page: Page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url


def smoke(page: Page, save: bool):
    def capture(name: str):
        if save:
            expect(page.locator(".notice")).to_have_count(0, timeout=15000)
            page.evaluate("document.fonts.ready")
            page.screenshot(path=ROOT / "docs" / "images" / (name + ".png"), animations="disabled")

    page.goto(BASE)
    expect(page.get_by_text("Вход в TradeCore")).to_be_visible()
    click(page, "Открыть демо")
    expect(page.locator(".metric").nth(2).locator("strong")).to_have_text("500")
    assert_layout(page)
    capture("overview")
    page.set_viewport_size({"width": 375, "height": 812})
    assert_layout(page)
    expect(page.locator(".recent .table-wrap")).to_be_visible()
    assert page.locator(".recent .table-wrap").evaluate("node=>node.scrollWidth <= node.clientWidth")
    capture("mobile")
    page.set_viewport_size({"width": 1440, "height": 960})
    click(page, "WEB-0500")
    click(page, "Резерв")
    expect(page.get_by_role("dialog").get_by_text("В резерве", exact=True)).to_be_visible()
    close(page)
    click(page, "WEB-0499")
    click(page, "Резерв")
    expect(page.locator("dialog .warning")).to_contain_text("Не хватает: VT-001")
    click(page, "Сравнить поставщиков")
    expect(page.locator("dialog .offer")).to_have_count(5)
    expect(page.locator("dialog .summary-grid")).to_contain_text("6 шт.")
    capture("purchase")
    page.locator("dialog .offer.best").get_by_text("Выбрать").click()
    first = page.get_by_role("row").filter(has_text="VT-001").first
    first.get_by_role("button", name="Согласовать").click()
    first.get_by_role("button", name="Принять").click()
    expect(first).to_contain_text("Принято")
    print("PASS: last unit, exception, compare 5 offers, approve and receive")
    go(page, "Заказы")
    click(page, "WEB-0499")
    sheet = page.get_by_role("dialog")
    sheet.get_by_role("button", name="Резерв", exact=True).click()
    expect(sheet.get_by_text("В резерве", exact=True)).to_be_visible()
    click(page, "Отменить заказ")
    expect(sheet.get_by_text("Отменён", exact=True)).to_be_visible()
    close(page)
    click(page, "WEB-0500")
    click(page, "Проверить неверную сумму")
    expect(sheet.get_by_text("Расхождение", exact=True)).to_be_visible()
    expect(sheet.get_by_text("Ожидается", exact=True)).to_be_visible()
    click(page, "Тестовая оплата")
    click(page, "Отгрузить")
    expect(sheet.locator(".breakdown")).to_contain_text("256,2")
    capture("margin")
    close(page)
    go(page, "Склады")
    page.get_by_placeholder("SKU или название").fill("VT-001")
    expect(page.locator("tbody tr")).to_have_count(2)
    page.locator("tbody tr").first.get_by_text("VT-001", exact=True).click()
    expect(sheet.locator("table")).to_contain_text("Отгрузка")
    close(page)
    page.locator("tbody tr").filter(has_text="Южный").get_by_role("button", name="Движение").click()
    click(page, "Перемещение")
    expect(sheet.get_by_role("textbox", name="Куда", exact=True)).to_have_value("Северный")
    units = sheet.get_by_label("Переместить, шт.")
    units.fill("8")
    expect(sheet.get_by_role("button", name="Переместить товар")).to_be_disabled()
    expect(sheet.locator(".warning")).to_contain_text("Доступно: 7 шт.")
    units.fill("1")
    expect(sheet.locator(".callout")).to_contain_text("Южный — 6 шт.")
    page.set_viewport_size({"width": 375, "height": 812})
    assert_layout(page)
    click(page, "Переместить товар")
    expect(sheet.locator("table")).to_contain_text("Перемещение · приход")
    expect(sheet.locator("table")).to_contain_text("Перемещение · расход")
    expect(sheet.locator(".stock-grid")).to_contain_text("6 шт. доступно")
    page.set_viewport_size({"width": 1440, "height": 960})
    capture("transfer")
    close(page)
    print("PASS: transfer with free-stock guard, mobile confirmation and two ledger entries")
    go(page, "Заказы")
    click(page, "WEB-0500")
    click(page, "Принять возврат")
    click(page, "Вернуть деньги в демо")
    expect(sheet.locator(".badge.refunded")).to_be_visible()
    expect(sheet.locator(".breakdown")).to_contain_text("-149,7")
    close(page)
    print("PASS: cancellation, mismatch, payment, FIFO, return and refund")
    go(page, "Закупки")
    click(page, "Загрузить прайс")
    page.locator("input[type=file]").set_input_files(ROOT / "examples" / "prices.csv")
    click(page, "Проверить и добавить")
    expect(sheet).to_have_count(0)
    expect(page.get_by_role("status")).to_contain_text("Добавлено предложений: 3")
    go(page, "Товары")
    click(page, "Карточка VT-001")
    click(page, "Внешние ID")
    expect(sheet.get_by_text("store-001", exact=True).first).to_be_visible()
    click(page, "История цены")
    expect(sheet.get_by_text("990 ₽", exact=True)).to_be_visible()
    close(page)
    go(page, "Интеграции")
    click(page, "Предпросмотр")
    click(page, "Выполнить")
    expect(page.locator(".job-info")).to_contain_text("курсор 4/4", timeout=15000)
    expect(page.locator(".job-info")).to_contain_text("429: 1")
    expect(page.locator(".job")).to_contain_text("Конфликт версии")
    capture("sync")
    go(page, "Сверка")
    expect(page.get_by_text("Остатки, активные резервы", exact=False)).to_be_visible()
    page.get_by_role("button", name="Конфликты", exact=False).click()
    click(page, "Связать SKU")
    page.get_by_placeholder("VT-001").fill("VT-010")
    click(page, "Сохранить соответствие")
    expect(sheet.get_by_text("VT-010", exact=False).first).to_be_visible()
    close(page)
    go(page, "Финансы")
    page.get_by_placeholder("SKU или название").fill("VT-001")
    expect(page.locator("table")).to_contain_text("-149,7")
    with page.expect_download() as info:
        page.get_by_role("link", name="Скачать отчёт JSON").click()
    report = json.loads(info.value.path().read_bytes())
    assert len(report["sales"]) == 501 and "password_hash" not in str(report)
    print("PASS: CSV upload, catalog, async 429, mapping, reconciliation, export")
    go(page, "Заказы")
    click(page, "Новый заказ")
    page.locator("input[name=external_id]").fill("DIGITAL-E2E")
    page.locator("input[name=product]").fill("store-196")
    click(page, "Импортировать заказ")
    expect(sheet.get_by_text("Цифровой заказ")).to_be_visible()
    sheet.get_by_role("button", name="Резерв", exact=True).click()
    expect(sheet.get_by_text("В резерве", exact=True)).to_be_visible()
    close(page)
    click(page, "Выйти")
    page.set_viewport_size({"width": 375, "height": 812})
    click(page, "Оператор")
    click(page, "Открыть демо")
    go(page, "Обзор")
    expect(page.locator(".metric").nth(2).locator("strong")).to_have_text("502")
    assert_layout(page)
    for title in ["Товары", "Склады", "Заказы", "Закупки", "Интеграции", "Финансы", "Сверка", "Обзор"]:
        go(page, title)
        assert_layout(page)
        expect(page.get_by_role("link", name="Скачать отчёт JSON")).to_have_count(0)
    click(page, "DIGITAL-E2E")
    expect(sheet.get_by_text("Цифровой заказ")).to_be_visible()
    assert_layout(page)
    close(page)
    click(page, "Меню")
    click(page, "Выйти")
    click(page, "Наблюдатель")
    click(page, "Открыть демо")
    expect(page.locator(".metrics")).to_be_visible()
    expect(page.get_by_role("button", name="Новый заказ")).to_have_count(0)
    print("PASS: digital order, all 8 sections at 375 px, operator + viewer controls")


def main(save: bool):
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("TC_BROWSER") or None)
        page = browser.new_page(viewport={"width": 1440, "height": 960}, locale="ru-RU")
        page.set_default_timeout(9000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on(
            "response",
            lambda r: errors.append(f"{r.status} {urlparse(r.url).path}") if r.status >= 400 else None,
        )
        page.on("dialog", lambda d: d.accept())
        try:
            smoke(page, save)
            assert not errors, errors
            print("PASS: no failed responses or unhandled browser errors, Chromium", browser.version)
        except Exception:
            print(errors)
            print(page.locator("body").inner_text()[-1000:])
            page.screenshot(path="e2e-failure.png")
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--screenshots", action="store_true")
    main(p.parse_args().screenshots)
