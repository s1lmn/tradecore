"use client";
import { useState } from "react";
import { ArrowRight, ArrowUpRight, ChevronRight, Plus } from "lucide-react";
import type {
  Channel,
  Daily,
  Dashboard,
  Finance as FinanceReport,
  Money,
  Order,
  Trace,
} from "./model";
import { channel, eventName, fmt, num, rub, wh } from "./i18n";
import {
  ChannelTag,
  Empty,
  Metric,
  PageTitle,
  Pager,
  SearchBox,
  Status,
  Table,
  Tabs,
  useData,
  useOps,
  WarehouseOptions,
} from "./ui";
import { Ledger } from "./inventory";

function FlowChart({ daily }: { daily: Daily[] }) {
  const [mode, setMode] = useState<"orders" | "fulfilled">("orders");
  const [active, hover] = useState<number | null>(null);
  const max = Math.max(
    4,
    Math.ceil(Math.max(...daily.map((d) => d[mode])) / 8) * 8,
  );
  return (
    <section className="panel chart">
      <div className="panel-head">
        <h2>Поток заказов</h2>
        <Tabs
          value={mode}
          items={{ orders: "Все", fulfilled: "Отгружено" }}
          set={(v) => setMode(v as "orders" | "fulfilled")}
        />
      </div>
      <div className="plot">
        {[0, 1, 2, 3, 4].map((i) => (
          <div key={i} className="axis" style={{ bottom: i * 25 + "%" }}>
            <span>{(max * i) / 4}</span>
          </div>
        ))}
        <div className="bars">
          {daily.map((d, i) => (
            <div
              key={d.day}
              tabIndex={0}
              className="bar-col"
              aria-label={fmt(d.day, false) + ": " + d[mode]}
              onMouseEnter={() => hover(i)}
              onMouseLeave={() => hover(null)}
              onFocus={() => hover(i)}
              onBlur={() => hover(null)}
            >
              <span
                className={
                  "bar " +
                  (i === (active ?? daily.length - 1) ? "selected" : "")
                }
                style={{ height: (100 * d[mode]) / max + "%" }}
              >
                {i === (active ?? daily.length - 1) && <b>{d[mode]}</b>}
              </span>
              <small>{d.day.slice(-2)}</small>
            </div>
          ))}
        </div>
      </div>
      <p className="caption">
        {daily.length > 0
          ? fmt(daily[0].day, false) +
            " – " +
            fmt(daily[daily.length - 1].day, false)
          : "Нет данных"}{" "}
        · по дате создания, UTC
      </p>
    </section>
  );
}
function Channels({ items, total }: { items: Channel[]; total: number }) {
  return (
    <section className="panel channels">
      <div className="panel-head">
        <h2>Продажи по каналам</h2>
      </div>
      <Table label="Каналы продаж" headers={["Канал", "Заказы", "Выручка"]}>
        {items.map((c) => (
          <tr key={c.channel}>
            <td>{channel(c.channel)}</td>
            <td>
              {num(c.orders)}{" "}
              <small>{num((c.orders / Math.max(total, 1)) * 100)}%</small>
            </td>
            <td className="amount">{rub(c.revenue)}</td>
          </tr>
        ))}
      </Table>
    </section>
  );
}
function OrderRows({
  orders,
  compact = false,
}: {
  orders: Order[];
  compact?: boolean;
}) {
  const { open } = useOps();
  if (!orders.length) return <Empty text="Заказов по этим условиям нет" />;
  return (
    <Table
      label="Заказы"
      headers={
        compact
          ? ["Заказ", "Канал", "Позиции", "Склад", "Сумма", "Оплата", "Статус"]
          : [
              "Заказ",
              "Канал",
              "Позиции",
              "Склад",
              "Сумма",
              "Оплата",
              "Статус",
              "",
            ]
      }
    >
      {orders.map((o) => (
        <tr key={o.id}>
          <td>
            <button
              className="link mono"
              onClick={() => open({ kind: "order", id: o.id })}
            >
              {o.external_id}
            </button>
            <small>
              {fmt(o.created_at)}
              {compact && (
                <span className="compact-channel"> · {channel(o.channel)}</span>
              )}
            </small>
          </td>
          <td>
            <ChannelTag code={o.channel} />
          </td>
          <td>
            {o.name} × {o.qty}
            {o.lines > 1 ? " +" + (o.lines - 1) : ""}
            <small>{o.sku}</small>
          </td>
          <td>{o.digital ? "Без склада" : wh(o.warehouse)}</td>
          <td className="amount">{rub(o.amount)}</td>
          <td>
            <Status value={o.pay_status} />
          </td>
          <td>
            <Status value={o.status} />
          </td>
          {!compact && (
            <td>
              <button
                className="icon"
                aria-label={"Открыть " + o.external_id}
                onClick={() => open({ kind: "order", id: o.id })}
              >
                <ChevronRight size={16} />
              </button>
            </td>
          )}
        </tr>
      ))}
    </Table>
  );
}
export function Overview() {
  const { open, canEdit } = useOps();
  const { data, fallback } = useData<Dashboard>("/dashboard");
  if (!data) return fallback;
  const t = data.totals;
  return (
    <>
      <PageTitle title="Обзор" sub={"Обновлено " + fmt(t.as_of) + " МСК"}>
        {canEdit && (
          <button
            className="primary"
            onClick={() => open({ kind: "newOrder" })}
          >
            <Plus size={17} />
            Новый заказ
          </button>
        )}
      </PageTitle>
      <div className="metrics">
        <Metric
          title="Выручка"
          value={rub(t.revenue)}
          note={"Отгружено заказов: " + t.fulfilled}
        />
        <Metric
          title="Маржа"
          value={rub(t.margin)}
          note={
            (t.revenue ? num((t.margin / t.revenue) * 100) : "0") +
            "% от выручки"
          }
        />
        <Metric
          title="Заказы"
          value={num(t.orders)}
          note={num(t.open_orders) + " в работе"}
        />
        <Metric
          title="Свободный остаток"
          value={num(t.available) + " шт."}
          note={num(t.reserved) + " шт. в резерве"}
        />
      </div>
      <div className="worklist">
        <section className="panel recent">
          <div className="panel-head">
            <h2>Последние заказы</h2>
            <a href="#orders" className="link">
              Все заказы
              <ArrowUpRight size={15} />
            </a>
          </div>
          <OrderRows orders={data.recent} compact />
        </section>
        <div className="rail">
          <section className="panel attention">
            <div className="panel-head">
              <h2>К обработке</h2>
            </div>
            {(
              [
                ["#orders/exception", "Заказы с дефицитом", t.exceptions],
                ["#stock/low", "Остатки ниже минимума", t.low_stock],
                ["#purchases/drafts", "Открытые закупки", t.purchases],
                [
                  "#reconcile",
                  "Платежи и конфликты",
                  t.mismatches + t.conflicts,
                ],
              ] as const
            ).map(([href, label, count]) => (
              <a key={href} href={href}>
                {label}
                <b>{num(count)}</b>
                <ChevronRight size={15} />
              </a>
            ))}
          </section>
          <Channels items={data.channels} total={t.orders} />
        </div>
      </div>
      <div className="split charts">
        <FlowChart daily={data.daily} />
        <section className="panel shortages">
          <div className="panel-head">
            <h2>Минимальные остатки</h2>
            <a href="#stock/low" className="link">
              Все позиции
              <ArrowUpRight size={15} />
            </a>
          </div>
          {data.low.length ? (
            <Table
              label="Позиции ниже минимума"
              headers={["SKU", "Склад", "Доступно", "Минимум"]}
            >
              {data.low.map((s) => (
                <tr key={s.sku + s.warehouse}>
                  <td>
                    <button
                      className="link mono"
                      onClick={() => open({ kind: "sku", sku: s.sku })}
                    >
                      {s.sku}
                    </button>
                  </td>
                  <td>{wh(s.warehouse)}</td>
                  <td className="danger">{s.available}</td>
                  <td>{s.min_stock}</td>
                </tr>
              ))}
            </Table>
          ) : (
            <Empty text="Все позиции выше минимума" />
          )}
        </section>
      </div>
    </>
  );
}
export function Orders() {
  const { canEdit, open } = useOps();
  const [query, search] = useState("");
  const [status, setStatus] = useState(() =>
    window.location.hash.endsWith("/exception") ? "exception" : "",
  );
  const [page, setPage] = useState(0);
  const { data, fallback } = useData<{ items: Order[]; total: number }>(
    "/orders?limit=20&offset=" +
      page * 20 +
      "&status=" +
      status +
      "&query=" +
      encodeURIComponent(query),
  );
  return (
    <>
      <PageTitle title="Заказы" sub="По дате поступления, от новых к старым">
        {canEdit && (
          <button
            className="primary"
            onClick={() => open({ kind: "newOrder" })}
          >
            <Plus size={17} />
            Новый заказ
          </button>
        )}
      </PageTitle>
      <section className="panel">
        <div className="filters">
          <Tabs
            value={status}
            set={(v) => {
              setStatus(v);
              setPage(0);
            }}
            items={{
              "": "Все",
              new: "Новые",
              reserved: "Резерв",
              exception: "Дефицит",
              shipped: "Отгрузки",
              returned: "Возвраты",
              cancelled: "Отмены",
            }}
          />
          <SearchBox
            value={query}
            onChange={(v) => {
              search(v);
              setPage(0);
            }}
            placeholder="Номер или SKU"
          />
        </div>
        {data ? (
          <>
            <OrderRows orders={data.items} />
            <Pager
              page={page}
              size={20}
              total={data.total}
              onChange={setPage}
            />
          </>
        ) : (
          fallback
        )}
      </section>
    </>
  );
}
export function NewOrder() {
  const { busy, mutate, open } = useOps();
  const [ch, setCh] = useState("store");
  const [oid] = useState(() => "TEST-" + String(Date.now()).slice(-8));
  async function submit(form: FormData) {
    const line = {
      external_product_id: form.get("product"),
      price: form.get("price"),
      qty: Number(form.get("qty")),
    };
    const order = {
      external_id: form.get("external_id"),
      channel: ch,
      warehouse: form.get("warehouse"),
      fee: form.get("fee"),
      shipping: form.get("shipping"),
      lines: [line],
    };
    const result = await mutate(
      "/orders/import",
      { orders: [order] },
      "Заказ импортирован",
    );
    const id = result?.results?.[0]?.id;
    if (id) open({ kind: "order", id });
    else if (result) open(null);
  }
  return (
    <>
      <h2>Новый заказ</h2>
      <p>
        Локальный импорт из выбранного канала. Внешний ID товара берётся из его
        карточки. Для цифровых товаров выберите ID с номером 196–200.
      </p>
      <form
        className="form-grid"
        onSubmit={(e) => {
          e.preventDefault();
          void submit(new FormData(e.currentTarget));
        }}
      >
        <label>
          Канал
          <select value={ch} onChange={(e) => setCh(e.target.value)}>
            {["store", "wb", "ozon", "woo"].map((k) => (
              <option key={k} value={k}>
                {channel(k)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Номер заказа
          <input
            required
            name="external_id"
            defaultValue={oid}
            maxLength={76}
          />
        </label>
        <label>
          Внешний ID товара
          <input
            key={ch}
            name="product"
            required
            maxLength={76}
            defaultValue={ch + "-001"}
          />
        </label>
        <label>
          Склад
          <select name="warehouse">
            <WarehouseOptions />
          </select>
        </label>
        <label>
          Цена за единицу, ₽
          <input
            name="price"
            type="number"
            min="0.01"
            step="0.01"
            required
            defaultValue="990"
          />
        </label>
        <label>
          Количество
          <input
            name="qty"
            type="number"
            min="1"
            max="10000"
            defaultValue="1"
            required
          />
        </label>
        <label>
          Комиссия, ₽
          <input
            name="fee"
            type="number"
            min="0"
            step="0.01"
            defaultValue="29.70"
            required
          />
        </label>
        <label>
          Доставка, ₽
          <input
            name="shipping"
            type="number"
            min="0"
            step="0.01"
            defaultValue="120"
            required
          />
        </label>
        <button className="primary full" disabled={busy}>
          Импортировать заказ
          <ArrowRight size={16} />
        </button>
      </form>
    </>
  );
}
export function Breakdown({ data }: { data: Money }) {
  return (
    <div className="breakdown">
      {(
        [
          ["Выручка", data.revenue],
          ["Себестоимость FIFO", -data.cogs],
          ["Комиссии", -data.fee],
          ["Доставка", -data.shipping],
          ["Оценка налога", -data.tax],
          ["Маржа", data.margin],
        ] as [string, number][]
      ).map(([label, x]) => (
        <div key={label}>
          <span>{label}</span>
          <b>{rub(x)}</b>
        </div>
      ))}
    </div>
  );
}
export function OrderSheet({ id }: { id: number }) {
  const { canEdit, busy, mutate, open } = useOps();
  const { data, fallback } = useData<Trace>("/orders/" + id);
  if (!data) return fallback;
  const { order: o, lines } = data;
  const pending = o.pay_status === "pending";
  const active = ["new", "reserved", "exception"].includes(o.status);
  async function act(action: string, label: string, ask = false) {
    if (ask && !window.confirm(label + " · " + o.external_id + "?")) return;
    await mutate("/orders/" + id + "/" + action, {}, label + ": готово");
  }
  function simulate(outcome: string) {
    if (
      outcome === "refund" &&
      !window.confirm("Вернуть всю сумму в симуляторе?")
    )
      return;
    void mutate(
      "/simulator",
      { order_id: id, outcome },
      "Статус проверен у симулятора",
    );
  }
  return (
    <>
      <div className="eyebrow">
        {channel(o.channel)} · {fmt(o.created_at)} МСК
      </div>
      <h2>{o.external_id}</h2>
      <div className="actions">
        <Status value={o.status} />
        <Status value={o.pay_status} />
        <span>
          {lines.every((l) => l.digital)
            ? "Цифровой заказ"
            : wh(o.warehouse) + " склад"}
        </span>
      </div>
      {o.problem && (
        <div className="callout warning">
          {o.problem}
          {canEdit && (
            <button
              className="link"
              onClick={() =>
                open({
                  kind: "purchase",
                  sku:
                    lines.find((l) => o.problem?.includes(l.sku))?.sku ??
                    lines[0].sku,
                  warehouse: o.warehouse,
                })
              }
            >
              Сравнить поставщиков
              <ArrowRight size={15} />
            </button>
          )}
        </div>
      )}
      <div className="lines">
        {lines.map((l) => (
          <div key={l.sku}>
            <div>
              <b>
                {l.name} · {l.variant}
              </b>
              <small>
                <button
                  className="link"
                  onClick={() => open({ kind: "sku", sku: l.sku })}
                >
                  {l.sku}
                </button>{" "}
                · {l.qty} × {rub(l.price)}
              </small>
            </div>
            <strong>{rub(l.qty * l.price)}</strong>
          </div>
        ))}
      </div>
      {canEdit && (
        <div className="actions">
          {["new", "exception"].includes(o.status) && (
            <button
              disabled={busy}
              className="primary"
              onClick={() => act("reserve", "Резерв")}
            >
              Резерв
            </button>
          )}
          {pending && active && (
            <button
              disabled={busy}
              className={o.status === "reserved" ? "primary" : ""}
              onClick={() => simulate("pay")}
            >
              Тестовая оплата
            </button>
          )}
          {o.status === "reserved" && !pending && (
            <button
              disabled={busy}
              className="primary"
              onClick={() => act("ship", "Отгрузка", true)}
            >
              Отгрузить
            </button>
          )}
          {active && (
            <button
              disabled={busy}
              onClick={() => act("cancel", "Отмена заказа", true)}
            >
              Отменить заказ
            </button>
          )}
          {pending && active && (
            <button disabled={busy} onClick={() => simulate("wrong_amount")}>
              Проверить неверную сумму
            </button>
          )}
          {o.status === "shipped" && (
            <button
              disabled={busy}
              onClick={() => act("return", "Возврат товара", true)}
            >
              Принять возврат
            </button>
          )}
          {["returned", "cancelled"].includes(o.status) &&
            o.pay_status === "paid" && (
              <button
                className="primary"
                disabled={busy}
                onClick={() => simulate("refund")}
              >
                Вернуть деньги в демо
              </button>
            )}
        </div>
      )}
      {["shipped", "returned"].includes(o.status) && (
        <>
          <h3>Результат заказа</h3>
          <Breakdown data={data.margin} />
        </>
      )}
      <h3>История заказа</h3>
      <ol className="timeline">
        {data.timeline.map((e) => (
          <li key={e.id}>
            <b>
              {e.detail.result === "mismatch"
                ? "Расхождение суммы или валюты"
                : eventName(e.kind)}
            </b>
            <span>{e.actor}</span>
            <small>{fmt(e.created_at)}</small>
          </li>
        ))}
      </ol>
      <h3>Движения</h3>
      <Ledger entries={data.movements} />
      <h3>Платежи</h3>
      {!data.payments.length ? (
        <p>Событий пока нет.</p>
      ) : (
        data.payments.map((p) => (
          <div className="line" key={p.id}>
            <div>
              <b>{p.object_id}</b>
              <small>{p.detail}</small>
            </div>
            <span>
              {num(p.amount)} {p.currency}
            </span>
            <Status value={p.status} />
          </div>
        ))
      )}
    </>
  );
}
export function Finance() {
  const { data, fallback } = useData<FinanceReport>("/reports/margin");
  const { open } = useOps();
  const [query, set] = useState("");
  if (!data) return fallback;
  const s = data.summary;
  const items = data.items.filter((i) =>
    (i.sku + " " + i.name).toLowerCase().includes(query.toLowerCase()),
  );
  return (
    <>
      <PageTitle
        title="Финансы"
        sub="Отгрузки за всё время · себестоимость по FIFO"
      />
      <div className="metrics">
        <Metric
          title="Вклад в прибыль"
          value={rub(s.margin)}
          note="До постоянных расходов"
        />
        <Metric
          title="Выручка"
          value={rub(s.revenue)}
          note={"Возвраты исключены: " + rub(s.returned)}
        />
        <Metric
          title="Себестоимость"
          value={rub(s.cogs)}
          note="Партии + цифровые лицензии"
        />
        <Metric
          title="Расходы"
          value={rub(s.shipping + s.fee + s.tax)}
          note="Комиссии, доставка и налог"
        />
      </div>
      <div className="callout">
        Оценка налога для новых заказов: {num(data.settings.tax_rate * 100)}%.
        При возврате выручка и себестоимость сторнируются, комиссия и доставка
        остаются расходами. Это управленческая оценка, не бухгалтерский расчёт.
      </div>
      <section className="panel">
        <div className="panel-head">
          <h2>Маржа по SKU</h2>
          <SearchBox
            placeholder="SKU или название"
            value={query}
            onChange={set}
          />
        </div>
        {items.length ? (
          <Table
            label="Маржа по позициям"
            headers={[
              "Товар",
              "Заказы",
              "Выручка",
              "FIFO",
              "Комиссии",
              "Доставка",
              "Налог",
              "Возвраты",
              "Маржа",
            ]}
          >
            {items.map((i) => (
              <tr key={i.sku}>
                <td>
                  <button
                    className="link"
                    onClick={() => open({ kind: "sku", sku: i.sku })}
                  >
                    {i.sku}
                  </button>
                  <small>{i.name}</small>
                </td>
                <td>{i.orders}</td>
                {[i.revenue, i.cogs, i.fee, i.shipping, i.tax, i.returned].map(
                  (x, k) => (
                    <td key={k}>{rub(x)}</td>
                  ),
                )}
                <td className={i.margin >= 0 ? "profit" : "danger"}>
                  {rub(i.margin)}
                </td>
              </tr>
            ))}
          </Table>
        ) : (
          <Empty />
        )}
      </section>
    </>
  );
}
