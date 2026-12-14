"use client";
import { useState } from "react";
import { ArrowRight, Check, FileUp, Plus, RefreshCw } from "lucide-react";
import type { Purchases, Quote } from "./model";
import { fmt, num, rub, wh } from "./i18n";
import {
  Empty,
  freshKey,
  PageTitle,
  Status,
  Table,
  Tabs,
  useData,
  useOps,
} from "./ui";

export function Buy() {
  const [tab, set] = useState(() =>
    window.location.hash.endsWith("/drafts") ? "orders" : "needs",
  );
  const { data, fallback } = useData<Purchases>("/purchase-orders");
  const { canEdit, admin, open, busy, mutate } = useOps();
  if (!data) return fallback;
  async function change(id: number, action: string, phrase: string) {
    if (
      !window.confirm(
        phrase + " №" + id + "? Действие только в локальной базе.",
      )
    )
      return;
    await mutate(
      "/purchase-orders/" + id + "/" + action,
      {},
      "Статус закупки обновлён",
    );
  }
  return (
    <>
      <PageTitle
        title="Закупки"
        sub="Сравнение поставщиков по полной стоимости партии"
      >
        {admin && (
          <button onClick={() => open({ kind: "rates" })}>
            <Plus size={16} />
            Курс
          </button>
        )}
        {canEdit && (
          <button className="primary" onClick={() => open({ kind: "upload" })}>
            <FileUp size={16} />
            Загрузить прайс
          </button>
        )}
      </PageTitle>
      <section className="panel procurement">
        <div className="panel-head">
          <Tabs
            value={tab}
            set={set}
            items={{
              needs: "Ниже минимума · " + data.needs.length,
              orders: "Закупки · " + data.items.length,
              rates: "Курсы",
            }}
          />
        </div>
        {tab === "needs" &&
          (data.needs.length ? (
            <Table
              label="К закупке"
              headers={[
                "Товар",
                "Склад",
                "Доступно",
                "Минимум",
                "До минимума",
                "",
              ]}
            >
              {data.needs.map((i) => (
                <tr key={i.sku + i.warehouse}>
                  <td>
                    <button
                      className="link"
                      onClick={() => open({ kind: "sku", sku: i.sku })}
                    >
                      {i.sku}
                    </button>
                    <small>
                      {i.name} · {i.variant}
                    </small>
                  </td>
                  <td>{wh(i.warehouse)}</td>
                  <td>
                    <span className="count low">{i.available} шт.</span>
                  </td>
                  <td>{i.min_stock} шт.</td>
                  <td>{i.min_stock - i.available} шт.</td>
                  <td>
                    <button
                      className="small"
                      aria-label={"Сравнить " + i.sku + " " + i.warehouse}
                      onClick={() =>
                        open({
                          kind: "purchase",
                          sku: i.sku,
                          warehouse: i.warehouse,
                        })
                      }
                    >
                      Сравнить
                      <ArrowRight size={14} />
                    </button>
                  </td>
                </tr>
              ))}
            </Table>
          ) : (
            <Empty text="Остатки выше минимума" />
          ))}
        {tab === "orders" &&
          (data.items.length ? (
            <Table
              label="Закупки"
              headers={[
                "Номер",
                "Поставщик",
                "Позиция",
                "Склад",
                "Итого",
                "Статус",
                "",
              ]}
            >
              {data.items.map((p) => (
                <tr key={p.id}>
                  <td>
                    №{p.id}
                    <small>{fmt(p.created_at)}</small>
                  </td>
                  <td>{p.name}</td>
                  <td>
                    {p.sku}
                    <small>
                      {p.qty} × {rub(p.unit_cost)}
                    </small>
                  </td>
                  <td>{wh(p.warehouse)}</td>
                  <td className="amount">{rub(p.total)}</td>
                  <td>
                    <Status value={p.status} />
                  </td>
                  <td>
                    <div className="actions">
                      {p.status === "draft" && admin && (
                        <>
                          <button
                            disabled={busy}
                            className="small primary"
                            onClick={() =>
                              change(p.id, "approve", "Согласовать закупку")
                            }
                          >
                            Согласовать
                          </button>
                          <button
                            disabled={busy}
                            className="small"
                            onClick={() =>
                              change(p.id, "cancel", "Отменить закупку")
                            }
                          >
                            Отменить
                          </button>
                        </>
                      )}
                      {p.status === "approved" && canEdit && (
                        <button
                          disabled={busy}
                          className="small primary"
                          onClick={() =>
                            change(p.id, "receive", "Оприходовать партию")
                          }
                        >
                          Принять
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </Table>
          ) : (
            <Empty />
          ))}
        {tab === "rates" && (
          <Table
            label="Курсы"
            headers={["Дата фиксации", "Валюта", "За единицу", "Источник"]}
          >
            {data.rates.map((i) => (
              <tr key={i.as_of + i.currency}>
                <td>{i.as_of}</td>
                <td>{i.currency}</td>
                <td>
                  {i.rate.toLocaleString("ru-RU", { maximumFractionDigits: 6 })}{" "}
                  ₽
                </td>
                <td>Учебный реестр</td>
              </tr>
            ))}
          </Table>
        )}
      </section>
      <p className="caption">
        При сравнении потребность уменьшается на открытые закупки. Согласование
        не отправляет заказ поставщику.
      </p>
    </>
  );
}
export function PurchaseSheet({
  sku,
  warehouse,
}: {
  sku: string;
  warehouse: string;
}) {
  const [day, setDay] = useState("2026-12-14");
  const [key] = useState(freshKey);
  const { data, fallback } = useData<Quote>(
    "/offers?sku=" +
      encodeURIComponent(sku) +
      "&warehouse=" +
      warehouse +
      "&as_of=" +
      day,
  );
  const { mutate, open, canEdit, busy } = useOps();
  async function draft(id: number, total: number) {
    if (!window.confirm("Создать черновик на " + rub(total) + "?")) return;
    const result = await mutate(
      "/purchase-orders",
      { sku, warehouse, as_of: day, offer_id: id, request_key: key },
      "Черновик создан.",
    );
    if (result) {
      open(null);
      window.history.pushState(null, "", "#purchases/drafts");
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    }
  }
  return (
    <>
      <div className="eyebrow">
        {sku} · {wh(warehouse)} склад
      </div>
      <h2>Предложения поставщиков</h2>
      <label className="inline-label">
        Дата прайса и курса
        <input
          type="date"
          value={day}
          onChange={(e) => setDay(e.target.value)}
        />
      </label>
      {!data ? (
        fallback
      ) : (
        <>
          <div className="summary-grid">
            {[
              ["Доступно", data.balance.available],
              ["Минимум", data.balance.min_stock],
              ["В закупках", data.incoming],
              ["Нужно", data.need],
            ].map(([k, v]) => (
              <div key={k}>
                <small>{k}</small>
                <b>{v} шт.</b>
              </div>
            ))}
          </div>
          {data.need === 0 && (
            <div className="callout">
              Потребность уже закрыта, в том числе открытыми закупками.
            </div>
          )}
          {data.offers.length ? (
            <>
              <p>
                Сначала минимальный чек. Количество учитывает минимальную партию
                (MOQ), цена включает доставку за единицу.
              </p>
              {data.offers.map((o, index) => (
                <article
                  className={
                    "offer " + (index === 0 && data.need ? "best" : "")
                  }
                  key={o.id}
                >
                  <div className="offer-head">
                    <b>{o.name}</b>
                    {index === 0 && data.need > 0 && (
                      <span className="badge verified">Минимальный чек</span>
                    )}
                    <strong>{rub(o.total)}</strong>
                  </div>
                  <p>
                    ({num(o.price)} + {num(o.freight)}) {o.currency} × {o.rate}{" "}
                    = {rub(o.unit_cost)} / шт.
                  </p>
                  <div className="actions">
                    <span>
                      MOQ {o.moq} · {o.lead_days} дн. · партия {o.qty} шт.
                    </span>
                    {canEdit && data.need > 0 && (
                      <button
                        disabled={busy}
                        className={index === 0 ? "primary small" : "small"}
                        onClick={() => draft(o.id, o.total)}
                      >
                        <Check size={14} />
                        Выбрать
                      </button>
                    )}
                  </div>
                </article>
              ))}
            </>
          ) : (
            <Empty text="Нет прайсов на выбранную дату" />
          )}
        </>
      )}
    </>
  );
}
export function UploadSheet() {
  const { mutate, busy, open } = useOps();
  async function upload(data: FormData) {
    if (await mutate("/supplier-prices/import", data, "Прайс обработан"))
      open(null);
  }
  return (
    <>
      <h2>Загрузить прайс</h2>
      <p>
        CSV в UTF-8 с запятыми или XLSX с одним листом, до 1 МиБ и 1 000 строк.
        Только даты ISO, числовые цены без формул. Стоимость доставки задаётся
        на единицу в валюте предложения.
      </p>
      <a className="link" href="/prices.csv" download>
        Скачать пример CSV · VT-001 от 15.12.2026
      </a>
      <form
        className="form-grid"
        onSubmit={(e) => {
          e.preventDefault();
          void upload(new FormData(e.currentTarget));
        }}
      >
        <label className="full">
          Прайс поставщика
          <input name="file" type="file" accept=".csv,.xlsx" required />
        </label>
        <button disabled={busy} className="primary full">
          <FileUp size={16} />
          Проверить и добавить
        </button>
      </form>
    </>
  );
}
export function RatesSheet() {
  const { mutate, busy, open } = useOps();
  async function save(data: FormData) {
    if (
      !window.confirm(
        "Зафиксировать курс? Повторно записать курс на ту же дату нельзя.",
      )
    )
      return;
    if (
      await mutate("/exchange-rates", Object.fromEntries(data), "Курс добавлен")
    )
      open(null);
  }
  return (
    <>
      <h2>Курс на дату</h2>
      <p>
        Это учебные значения, не данные биржи. Для RUB коэффициент всегда равен
        1.
      </p>
      <form
        className="form-grid"
        onSubmit={(e) => {
          e.preventDefault();
          void save(new FormData(e.currentTarget));
        }}
      >
        <label>
          Валюта
          <select name="currency">
            {["KZT", "USD", "CNY", "EUR"].map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Дата
          <input type="date" name="as_of" required defaultValue="2026-12-15" />
        </label>
        <label className="full">
          Рублей за единицу
          <input
            name="rate"
            required
            min="0.000001"
            step="0.000001"
            type="number"
            placeholder="0,20"
          />
        </label>
        <button disabled={busy} className="primary full">
          <RefreshCw size={16} />
          Зафиксировать
        </button>
      </form>
    </>
  );
}
