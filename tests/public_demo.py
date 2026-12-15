"""Acceptance of the isolated, offline model. Run: python -m tests.public_demo."""

import os
from pathlib import Path

from playwright.sync_api import Browser, expect, sync_playwright

INDEX = Path(__file__).resolve().parents[1] / "public-demo" / "index.html"


def exercise(browser: Browser, width: int) -> None:
    page = browser.new_page(viewport={"width": width, "height": 900}, service_workers="block")
    page.set_default_timeout(4000)
    errors: list[str] = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    allowed = {(INDEX.parent / name).as_uri() for name in ("index.html", "style.css", "app.js")}

    def route_local(route):
        if route.request.url not in allowed:
            errors.append("Unexpected request: " + route.request.url)
            route.abort()
        else:
            route.continue_()

    page.route("**/*", route_local)
    page.goto(INDEX.as_uri())
    assert page.evaluate("document.styleSheets.length === 1")
    assert page.locator("input,textarea,form,iframe").count() == 0

    def press(name: str) -> None:
        button = page.locator("#" + name)
        expect(button).to_be_enabled()
        button.press("Enter")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator("#events li").count() <= 9

    for restock, expected_free in (("transfer", "0 из 2"), ("buy", "5 из 7")):
        press("start")
        expect(page.locator("#queue")).to_contain_text("Дефицит")
        press(restock)
        press("reserve")
        expect(page.locator("#balances")).to_contain_text(expected_free)
        expect(page.locator("#queue .ok")).to_have_count(2)
        press("mismatch")
        expect(page.locator("#heading")).to_contain_text("заблокирована")
        expect(page.locator("#ship, #mismatch")).to_have_count(0)
        press("pay")
        press("duplicate")
        expect(page.locator("#heading")).to_contain_text("не удвоил")
        press("ship")
        expect(page.locator("#receipt")).to_contain_text("256,20")
        expect(page.locator("#queue")).to_contain_text("В резерве")
        press("language")
        expect(page.locator("#receipt")).to_contain_text("256.20")
        press("return")
        expect(page.locator("#receipt")).to_contain_text("-149.70")
        expect(page.locator("#events li")).to_have_count(9)
        press("again")
        expect(page.locator("#events li")).to_have_count(1)
        press("language")
    press("start")
    press("reset")
    expect(page.locator("#balances")).to_contain_text("1 из 1")
    press("start")
    page.reload()
    expect(page.locator("#start")).to_be_visible()
    assert page.evaluate("localStorage.length + sessionStorage.length") == 0
    assert not errors, errors
    page.close()
    print(f"PASS {width}px: 2 branches, mismatch, replay, FIFO, refund, RU/EN, reset, no network")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("TC_BROWSER") or None)
        try:
            for width in (320, 375, 768, 1440):
                exercise(browser, width)
        finally:
            browser.close()
