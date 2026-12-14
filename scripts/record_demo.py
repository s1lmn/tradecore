"""Record an uncut walkthrough from a *fresh* local sandbox. Optional; no external services."""

import os
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Page, expect, sync_playwright

from scripts.e2e import BASE, click, close, go

TEMP = Path("test-results")
OUT = Path("docs/video")
POINTER = """
window.addEventListener('pointerdown', event=>{
 const dot=document.createElement('span');
 Object.assign(dot.style,{position:'fixed',left:event.clientX-14+'px',top:event.clientY-14+'px',
     width:'28px',height:'28px',border:'3px solid #b64616',background:'#ffa75470',borderRadius:'50%',
     zIndex:'2147483000',pointerEvents:'none'});
 (document.querySelector('dialog[open]')||document.body).appendChild(dot);
 dot.animate([{opacity:1,transform:'scale(.6)'},{opacity:0,transform:'scale(1.65)'}],{duration:500});
 setTimeout(()=>dot.remove(),480);
},true);
"""


class Clip:
    def __init__(self, name: str, page: Page):
        self.name = name
        self.page = page
        self.start = time.monotonic()
        self.cues: list[tuple[float, str]] = []

    def mark(self, text: str):
        self.cues.append((time.monotonic() - self.start, text))

    def hold(self, seconds: float):
        self.page.wait_for_timeout(seconds * 1000)

    def render(self):
        assert self.page.video
        raw = self.page.video.path()
        length = float(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=nw=1:nk=1",
                    str(raw),
                ]
            )
        )
        fonts = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        filters = [
            "fps=24",
            "pad=1440:900:0:0:color=0x123450",
            "drawbox=x=34:y=839:w=6:h=31:color=0xffa754:t=fill",
        ]
        for index, (start, text) in enumerate(self.cues):
            path = TEMP / f"{self.name}-{index}.txt"
            path.write_text(text)
            end = self.cues[index + 1][0] if index < len(self.cues) - 1 else length + 1
            filters.append(
                f"drawtext=fontfile={fonts}:textfile={path}:expansion=none:fontsize=23:fontcolor=white:x=58:y=842:enable='between(t,{start:.2f},{end:.2f})'"
            )
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(raw),
                "-vf",
                ",".join(filters),
                "-c:v",
                "libx264",
                "-threads",
                "3",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-an",
                "-movflags",
                "+faststart",
                str(OUT / f"{self.name}.mp4"),
            ],
            check=True,
        )
        print(self.name, round(length, 1), "seconds", len(self.cues), "captions")


def trade(clip: Clip):
    p = clip.page
    clip.mark("TradeCore   /   Учебная компания Vector Trade. Внешние продажи и платежи отключены.")
    p.goto(BASE)
    p.get_by_text("Вход в TradeCore").wait_for()
    clip.hold(2.4)
    click(p, "Открыть демо")
    expect(p.locator(".metric").nth(2).locator("strong")).to_have_text("500")
    clip.mark("01   /   Два склада, 200 SKU, 500 заказов. Все показатели считаются по базе.")
    clip.hold(4.0)
    go(p, "Заказы")
    clip.mark("02   /   Последний хаб VT-001 на Северном складе нужен сразу двум заказам.")
    clip.hold(2)
    click(p, "WEB-0500")
    clip.hold(2.4)
    p.locator("dialog").get_by_role("button", name="Резерв", exact=True).click()
    expect(p.locator("dialog .badge.reserved")).to_be_visible()
    clip.mark("03   /   WEB-0500 получает резерв. Единица ещё на складе, но больше недоступна.")
    clip.hold(3.4)
    close(p)
    click(p, "WEB-0499")
    clip.hold(1.2)
    p.locator("dialog").get_by_role("button", name="Резерв", exact=True).click()
    expect(p.locator("dialog .warning")).to_be_visible()
    clip.mark("04   /   WEB-0499 попадает в дефицит. Отрицательного остатка нет.")
    clip.hold(3.8)
    click(p, "Сравнить поставщиков")
    expect(p.locator(".offer")).to_have_count(5)
    clip.mark("05   /   Закупщик сравнивает курс, доставку и минимальную партию у пяти поставщиков.")
    clip.hold(4.6)
    p.locator(".offer.best").get_by_text("Выбрать").click()
    first = p.get_by_role("row").filter(has_text="VT-001").first
    expect(first).to_contain_text("На согласовании")
    clip.mark("06   /   В черновике шесть штук. Руководитель согласует закупку, оператор проводит приёмку.")
    clip.hold(2.9)
    first.get_by_text("Согласовать").click()
    clip.hold(2.6)
    first.get_by_text("Принять").click()
    expect(first).to_contain_text("Принято")
    clip.hold(1.8)
    go(p, "Заказы")
    click(p, "WEB-0499")
    clip.mark("07   /   Новая партия уже в журнале. Для WEB-0499 повторяем резерв.")
    clip.hold(1.4)
    p.locator("dialog").get_by_role("button", name="Резерв", exact=True).click()
    expect(p.locator("dialog .badge.reserved")).to_be_visible()
    clip.hold(2.9)
    close(p)
    click(p, "WEB-0500")
    clip.mark("08   /   Платёж на неправильную сумму не переводит WEB-0500 в статус «Оплачен».")
    clip.hold(1.6)
    click(p, "Проверить неверную сумму")
    expect(p.locator("dialog .badge.mismatch")).to_be_visible()
    clip.hold(4.1)
    click(p, "Тестовая оплата")
    clip.mark("09   /   Симулятор подтверждает 990 ₽. Только теперь доступна отгрузка.")
    clip.hold(3.3)
    click(p, "Отгрузить")
    expect(p.locator(".breakdown")).to_contain_text("256,2")
    clip.mark("10   /   FIFO: 524,70 ₽. После комиссии, доставки и оценки налога остаётся 256,20 ₽.")
    clip.hold(5.4)
    p.locator("dialog").get_by_text("VT-001", exact=True).click()
    expect(p.locator("dialog table")).to_contain_text("Отгрузка")
    clip.mark("11   /   В карточке товара видны приход, резервы, списание и стоимость партии.")
    clip.hold(4.9)
    close(p)
    go(p, "Интеграции")
    clip.mark("12   /   Отдельный тест: симулятор Ozon отдаёт 429, устаревшую версию и неизвестный SKU.")
    click(p, "Предпросмотр")
    clip.hold(3.1)
    click(p, "Выполнить")
    expect(p.locator(".job-info")).to_contain_text("курсор 4/4", timeout=15000)
    clip.mark("13   /   Обмен дошёл до 4/4. Пропуски не скрыты, чужой остаток не перезаписан.")
    clip.hold(3.7)
    go(p, "Сверка")
    p.get_by_role("button", name="Конфликты", exact=False).click()
    clip.mark("14   /   Оператор видит причины конфликтов. Журнал и открытые партии FIFO совпадают.")
    clip.hold(4.5)


def record(name, story):
    TEMP.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("TC_BROWSER") or None)
        context = browser.new_context(
            viewport={"width": 1440, "height": 810},
            record_video_dir=TEMP,
            record_video_size={"width": 1440, "height": 810},
            locale="ru-RU",
        )
        context.route(
            "**/*",
            lambda route: (
                route.continue_()
                if urlparse(route.request.url).hostname in ("localhost", "127.0.0.1")
                else route.abort()
            ),
        )
        context.add_init_script(POINTER)
        page = context.new_page()
        page.on("dialog", lambda d: d.accept())
        page.set_default_timeout(10000)
        clip = Clip(name, page)
        try:
            story(clip)
        finally:
            context.close()
            browser.close()
        clip.render()


if __name__ == "__main__":
    record("tradecore", trade)
