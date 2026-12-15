// A deliberately small exercise, not an API client. Values are synthetic kopecks
// from api/seed.py, VT-001. No browser storage, user payloads, timers or I/O.
(() => {
  "use strict";
  const el = (id) => document.getElementById(id);
  let english = false;
  const t = (ru, en) => english ? en : ru;
  const set = (id, value) => { el(id).textContent = value; };
  const make = (name, value = "", css = "") => {
    const n = document.createElement(name);
    n.className = css;
    n.textContent = value;
    return n;
  };
  const money = (amount) => new Intl.NumberFormat(english ? "en-US" : "ru-RU", {
    minimumFractionDigits: amount % 100 ? 2 : 0,
    maximumFractionDigits: 2,
  }).format(amount / 100) + " ₽";
  const initial = () => ({
    phase: 0, stock: 1, south: 7, held: 0, route: "", failed: false,
    paid: false, replay: false, shipped: false, returned: false,
    events: [["Два заказа по 990 ₽ поступили в очередь.", "Two orders at ₽990 each entered the queue."]],
  });
  let state = initial();
  // Each transition consumes a one-time action. Stock can only move through
  // a fixed set of phases; a session has at most nine ledger entries.
  function act(id) {
    const s = state;
    if (id === "again") {
      state = initial();
    } else if (id === "start" && s.phase === 0) {
      s.phase = 1;
      s.held++;
      s.events.push(["WEB-0500: резерв 1. WEB-0499: на Северном больше нет свободных хабов.",
        "WEB-0500: one reserved. WEB-0499: no more free units in North."]);
    } else if (s.phase === 1 && (id === "transfer" || id === "buy")) {
      s.phase = 2;
      s.route = id;
      if (id === "transfer") {
        s.stock++;
        s.south--;
        s.events.push(["Южный −1 → Северный +1. Стоимость партии сохранилась: 524,70 ₽.",
          "South −1 → North +1. The original cost travelled with the unit: ₽524.70."]);
      } else {
        s.stock += 6;
        s.events.push(["«Контур»: принято 6 × 521,10 ₽. Партия на 3 126,60 ₽ встала в конец очереди FIFO.",
          "Kontur: received 6 × ₽521.10. The ₽3,126.60 lot goes to the back of the FIFO queue."]);
      }
    } else if (id === "reserve" && s.phase === 2 && s.stock > s.held) {
      s.phase = 3;
      s.held++;
      s.events.push(["WEB-0499: повторный резерв успешен. Хватает на оба заказа.",
        "WEB-0499 reserved on retry. Both orders are covered."]);
    } else if (id === "mismatch" && s.phase === 3 && !s.failed) {
      s.failed = true;
      s.events.push(["989 ₽ вместо 990 ₽. Событие отправлено на сверку, отгрузка недоступна.",
        "₽989 instead of ₽990. Held for review. Shipping remains blocked."]);
    } else if (id === "pay" && s.phase === 3) {
      s.phase = 4;
      s.paid = true;
      s.events.push(["WEB-0500: сумма совпала. Учтена одна тестовая оплата 990 ₽.",
        "WEB-0500: exact match. One simulated payment of ₽990 recorded."]);
    } else if (id === "duplicate" && s.phase === 4 && !s.replay) {
      s.replay = true;
      s.events.push(["Повтор события распознан. Платежей по-прежнему один.",
        "Replay ignored. Payment count remains one."]);
    } else if (id === "ship" && s.phase === 4 && s.paid) {
      s.phase = 5;
      s.stock--;
      s.held--;
      s.shipped = true;
      s.events.push(["WEB-0500: отгружена 1 шт. из первой партии. Резерв WEB-0499 сохранён.",
        "WEB-0500 shipped from the oldest lot. WEB-0499 is still reserved."]);
    } else if (id === "return" && s.phase === 5 && s.shipped) {
      s.phase = 6;
      s.stock++;
      s.returned = true;
      s.events.push(["WEB-0500: товар принят обратно за 524,70 ₽. Возврат денег подтверждён в модели.",
        "WEB-0500: item returned at ₽524.70. Refund confirmed in the model."]);
    } else return;
    render();
    el("heading").focus({preventScroll: true});
    if (el("heading").getBoundingClientRect().top < 0) el("heading").scrollIntoView({block: "center"});
  }

  function button(id, ru, en, primary = false) {
    const b = make("button", t(ru, en), primary ? "action" : "");
    b.id = id;
    b.dataset.action = id;
    el("actions").append(b);
  }
  function line(label, value) {
    const row = make("div", "", "summary");
    row.append(make("b", label), make("span", value));
    return row;
  }

  function render() {
    const s = state;
    document.documentElement.lang = english ? "en" : "ru";
    document.title = t("TradeCore · Два заказа, один хаб", "TradeCore · Two orders, one hub");
    set("caption", t("Склад / Хаб USB-C 01", "Stock desk / USB-C hub 01"));
    set("title", t("Два заказа, один хаб", "Two orders, one hub left"));
    set("isolation", t("Учебная модель в этой вкладке. Без подключения к складу или банку.",
      "A browser-only exercise. No warehouse or payment service is connected."));
    el("language").lang = english ? "ru" : "en";
    set("language", t("EN", "RU"));
    set("reset", t("Сбросить", "Reset"));
    set("orders", t("Заказы на Северном", "North orders"));
    set("stock", t("Остатки хабов", "Hub inventory"));
    set("history", t("Журнал операций", "Activity log"));
    set("count", String(s.events.length).padStart(2, "0"));
    set("limit", t("Синтетические данные. Каждый шаг доступен один раз. Сброс или перезагрузка очищает журнал. В локальном приложении резерв проверяет PostgreSQL, а расчёт ведёт сервер.",
      "Synthetic data. Each action can run once. Reset or reload to clear the log. In the full local app, PostgreSQL protects reservations and the server computes costs."));
    const i = Math.min(s.phase + 1, 6);
    set("phase", t("Шаг ", "Step ") + "0" + i + " / 06");
    el("progress").replaceChildren(...Array.from({length: 6}, (_, n) => make("i", "", n < i ? "done" : "")));
    el("actions").replaceChildren();
    function explain(title, description) { set("heading", title); set("status", description); }
    switch (s.phase) {
      case 0:
        explain(t("Кому достанется последняя штука?", "Who gets the last unit?"),
          t("Оба заказа ждут отгрузки с Северного. Проведите резерв по очереди: сначала WEB-0500, следом WEB-0499.",
            "Both orders ship from North. Run the reservations in sequence: WEB-0500 first, then WEB-0499."));
        button("start", "Проверить оба заказа →", "Check both orders →", true);
        break;
      case 1:
        explain(t("WEB-0499 не хватило хаба", "WEB-0499 is short one hub"),
          t("На Южном свободно 7 штук. Перенесите одну без закупки или доведите свободный остаток Северного до 6 штук. У «Контура» партия стоит 3 126,60 ₽. У «Линии» штука дешевле, но придётся взять 12 за 5 551,92 ₽.",
            "South has 7 free. Move one at no purchase cost, or restock North to 6 available units. Kontur costs ₽3,126.60; Liniya offers cheaper units but requires 12 for ₽5,551.92."));
        button("transfer", "Переместить 1 с Южного", "Move 1 from South", true);
        button("buy", "Принять 6 от «Контур»", "Receive 6 from Kontur");
        break;
      case 2:
        explain(t("Теперь товар есть", "The item is now available"), s.route === "buy"
          ? t("Учебная закупка согласована и принята. Новая партия встала после старой: первая отгрузка всё ещё спишет хаб за 524,70 ₽.",
            "Sample purchase approved and received. The new lot follows the original one, so the first shipment still costs ₽524.70.")
          : t("Товар перемещён. Всего на двух складах те же 8 хабов, один из них уже зарезервирован. Второй заказ сам по себе не изменился.",
            "Transfer complete. There are still 8 hubs across both sites, one already reserved. The second order has not changed yet."));
        button("reserve", "Повторить резерв WEB-0499", "Retry WEB-0499", true);
        break;
      case 3:
        explain(s.failed ? t("989 ₽: отгрузка заблокирована", "₽989: shipment blocked")
          : t("Оба заказа в резерве", "Both orders reserved"),
          s.failed ? t("Не хватает 1 ₽. Сумма не совпала, поэтому заказ остался неоплаченным. Проверьте точную сумму.",
            "₽1 short. The amount did not match, so the order is still unpaid. Try the exact amount.")
          : t("WEB-0500 можно отгрузить только после проверки оплаты. Попробуйте сумму на рубль меньше или сразу подтвердите полную.",
            "WEB-0500 cannot ship before payment verification. Try one ruble short or confirm the full amount."));
        button("pay", "Подтвердить 990 ₽", "Confirm ₽990", true);
        if (!s.failed) button("mismatch", "Проверить 989 ₽", "Try ₽989");
        break;
      case 4:
        explain(s.replay ? t("Повтор не удвоил оплату", "No double payment") : t("Оплата WEB-0500 подтверждена", "Payment verified for WEB-0500"),
          s.replay ? t("Зачтено 990 ₽ один раз. Склад пока не списал товар. При отгрузке первой уйдёт самая ранняя партия.",
            "₽990 counted once. No inventory has shipped yet. The oldest lot will ship first.")
          : t("Учтена одна оплата на 990 ₽. Можно проверить повтор того же события до отгрузки.",
            "One ₽990 payment recorded. You can replay the same event before shipping."));
        button("ship", "Отгрузить WEB-0500", "Ship WEB-0500", true);
        if (!s.replay) button("duplicate", "Повторить событие", "Replay event");
        break;
      default:
        explain(s.returned ? t("После возврата: −149,70 ₽", "After return: −₽149.70") : t("Вклад заказа: 256,20 ₽", "Order contribution: ₽256.20"),
          s.returned ? t("Хаб вернулся на Северный по исходной стоимости. Выручка и налоговая оценка обнулились. Комиссия и доставка остались расходами.",
            "The hub returned to North at its original cost. Revenue and estimated tax reversed, but the fee and delivery cost remain.")
          : t("WEB-0500 отгружен. У второго покупателя остался свой резерв. Ниже видно, что осталось от 990 ₽ после переменных затрат.",
            "WEB-0500 shipped. The second reservation is intact. The breakdown below shows what remains of ₽990 after variable costs."));
        if (!s.returned) button("return", "Проверить полный возврат", "Test full return", true);
        button("again", "Начать заново", "Start over", s.returned);
    }

    const orderRow = (id, label, tone) => {
      const row = make("div", "", "row");
      const key = make("strong", id);
      key.append(make("small", t("1 шт. × 990 ₽", "1 unit × ₽990")));
      row.append(key, make("span", label, "tag " + tone), make("span", money(99000), "sum"));
      return row;
    };
    const waiting = t("В очереди", "Queued"), held = t("В резерве", "Reserved");
    const a = s.returned ? t("Возврат", "Returned") : s.shipped ? t("Отгружен", "Shipped")
      : s.paid ? t("Оплачен", "Paid") : s.phase ? held : waiting;
    const b = s.phase > 2 ? held : s.phase ? t("Дефицит", "Shortage") : waiting;
    el("queue").replaceChildren(orderRow("WEB-0500", a, s.phase ? "ok" : ""),
      orderRow("WEB-0499", b, s.phase > 2 ? "ok" : s.phase ? "warn" : ""));
    const details = el("receipt");
    details.hidden = !s.shipped;
    details.replaceChildren();
    if (s.shipped) {
      const items = [[t("Выручка", "Revenue"), s.returned ? 0 : 99000],
        [t("Себестоимость FIFO", "FIFO cost"), s.returned ? 0 : -52470],
        [t("Комиссия", "Fee"), -2970], [t("Доставка", "Delivery"), -12000],
        [t("Оценка налога", "Estimated tax"), s.returned ? 0 : -5940]];
      for (const [label, cents] of items) details.append(line(label, money(cents)));
      details.append(line(t("Вклад WEB-0500", "Contribution"), money(items.reduce((sum, item) => sum + item[1], 0))));
    }

    const balances = el("balances");
    balances.replaceChildren();
    for (const [name, total, reserved] of [[t("Северный", "North"), s.stock, s.held], [t("Южный", "South"), s.south, 0]]) {
      const rack = make("div", "", "rack");
      const free = total - reserved;
      rack.append(line(name, t("Свободно " + free + " из " + total, free + " of " + total + " free")));
      const boxes = make("div", "", "boxes");
      boxes.setAttribute("aria-hidden", "true");
      for (let k = 0; k < Math.max(7, total); k++) boxes.append(make("i", "", k < reserved ? "held" : k >= total ? "out" : ""));
      rack.append(boxes);
      balances.append(rack);
    }
    const swatch = (css, label) => {
      const item = make("span", label);
      item.prepend(make("i", "", "dot " + css));
      return item;
    };
    el("legend").replaceChildren(swatch("", t("Свободно", "Available")), swatch("held", t("В резерве", "Reserved")));
    el("events").replaceChildren(...s.events.slice().reverse().map((entry, n) => {
      const li = make("li", t(...entry));
      li.prepend(make("span", String(s.events.length - n).padStart(2, "0")));
      return li;
    }));
  }
  el("language").addEventListener("click", () => { english = !english; render(); });
  el("reset").addEventListener("click", () => act("again"));
  el("actions").addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (button) act(button.id);
  });
  render();
})();
