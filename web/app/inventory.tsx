"use client";
import { useState } from "react";
import { ArrowRight, Box, Link2, PackagePlus, ScanLine } from "lucide-react";
import type { Details, Movement, Product, Sheet, Stock } from "./model";
import { channel, eventName, fmt, num, rub, wh } from "./i18n";
import {
  ChannelTag,
  Empty,
  freshKey,
  Metric,
  PageTitle,
  Pager,
  SearchBox,
  Table,
  Tabs,
  useData,
  useOps,
  WarehouseOptions,
} from "./ui";

export function Catalog() {
  const { open, admin } = useOps();
  const [query, setQuery] = useState("");
  const [type, setType] = useState("all");
  const [page, setPage] = useState(0);
  const { data, fallback } = useData<Product[]>("/products");
  if (!data) return fallback;
  const matches = data.filter(
    (i) =>
      (type === "all" || i.digital === (type === "digital")) &&
      [i.sku, i.name, i.barcode, i.variant]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  return (
    <>
      <PageTitle
        title="Товары"
        sub={num(data.length) + " SKU · физические товары и цифровые лицензии"}
      >
        {admin && (
          <button className="primary" onClick={() => open({ kind: "map" })}>
            <Link2 size={16} />
            Связать SKU
          </button>
        )}
      </PageTitle>
      <section className="panel">
        <div className="filters">
          <Tabs
            value={type}
            items={{
              all: "Все товары",
              physical: "Складские",
              digital: "Цифровые",
            }}
            set={(v) => {
              setType(v);
              setPage(0);
            }}
          />
          <SearchBox
            value={query}
            onChange={(v) => {
              setQuery(v);
              setPage(0);
            }}
            placeholder="Товар, SKU, штрихкод"
          />
        </div>
        {matches.length ? (
          <Table
            label="Каталог"
            headers={[
              "Товар",
              "SKU",
              "Штрихкод",
              "Цена",
              "Доступно",
              "Связи",
              "Источник",
              "",
            ]}
          >
            {matches.slice(page * 20, page * 20 + 20).map((p) => (
              <tr key={p.sku}>
                <td>
                  <button
                    className="link"
                    onClick={() => open({ kind: "sku", sku: p.sku })}
                  >
                    {p.name}
                  </button>
                  <small>{p.variant}</small>
                </td>
                <td className="mono">{p.sku}</td>
                <td>{p.barcode ?? "—"}</td>
                <td className="amount">{rub(p.price)}</td>
                <td>{p.digital ? "Без склада" : p.available + " " + p.unit}</td>
                <td>{p.mappings}</td>
                <td>
                  {channel(p.source)}
                  <small>{fmt(p.updated_at)}</small>
                </td>
                <td>
                  <button
                    aria-label={"Карточка " + p.sku}
                    className="icon"
                    onClick={() => open({ kind: "sku", sku: p.sku })}
                  >
                    <ArrowRight size={16} />
                  </button>
                </td>
              </tr>
            ))}
          </Table>
        ) : (
          <Empty />
        )}
        <Pager
          page={page}
          total={matches.length}
          size={20}
          onChange={setPage}
        />
      </section>
    </>
  );
}

function StockTable({ items }: { items: Stock[] }) {
  const { open, canEdit } = useOps();
  return (
    <Table
      label="Остатки"
      headers={[
        "Товар",
        "Склад",
        "В наличии",
        "Резерв",
        "Доступно",
        "Мин.",
        "Стоимость FIFO",
        "",
      ]}
    >
      {items.map((s) => (
        <tr key={s.sku + s.warehouse}>
          <td>
            <button
              className="link"
              onClick={() => open({ kind: "sku", sku: s.sku })}
            >
              {s.sku}
            </button>
            <small>{s.name}</small>
          </td>
          <td>{wh(s.warehouse)}</td>
          <td>{s.stock}</td>
          <td>{s.reserved}</td>
          <td>
            <span
              className={"count " + (s.available < s.min_stock ? "low" : "")}
            >
              {s.available} шт.
            </span>
          </td>
          <td>{s.min_stock}</td>
          <td>{rub(s.book_cost)}</td>
          <td>
            {canEdit && (
              <button
                className="small"
                onClick={() =>
                  open({ kind: "intake", sku: s.sku, warehouse: s.warehouse })
                }
              >
                Движение
              </button>
            )}
          </td>
        </tr>
      ))}
    </Table>
  );
}
export function Stockroom() {
  const { open, canEdit } = useOps();
  const { data, fallback } = useData<Stock[]>("/stock");
  const [filter, select] = useState(() =>
    window.location.hash.endsWith("/low") ? "low" : "all",
  );
  const [warehouse, setWarehouse] = useState("");
  const [query, search] = useState("");
  const [page, setPage] = useState(0);
  if (!data) return fallback;
  const rows = data.filter((s) => !warehouse || warehouse === s.warehouse);
  const low = rows.filter((s) => s.available < s.min_stock);
  const matches = (filter === "low" ? low : rows).filter((s) =>
    (s.sku + " " + s.name).toLowerCase().includes(query.toLowerCase()),
  );
  const sum = (key: "stock" | "reserved" | "available") =>
    num(rows.reduce((n, i) => n + i[key], 0));
  return (
    <>
      <PageTitle
        title="Склады"
        sub="Доступно = остаток по движениям − активный резерв"
      >
        {canEdit && (
          <button
            className="primary"
            onClick={() =>
              open({ kind: "intake", warehouse: warehouse || "N" })
            }
          >
            <PackagePlus size={16} />
            Движение
          </button>
        )}
      </PageTitle>
      <div className="metrics">
        <Metric title="Доступно" value={sum("available") + " шт."} />
        <Metric title="На складах" value={sum("stock") + " шт."} />
        <Metric title="В резерве" value={sum("reserved") + " шт."} />
        <Metric title="Ниже минимума" value={num(low.length) + " поз."} />
      </div>
      <section className="panel">
        <div className="filters">
          <Tabs
            value={filter}
            set={(v) => {
              select(v);
              setPage(0);
            }}
            items={{ all: "Все", low: "Ниже минимума" }}
          />
          <div className="actions">
            <select
              aria-label="Склад"
              value={warehouse}
              onChange={(e) => {
                setWarehouse(e.target.value);
                setPage(0);
              }}
            >
              <option value="">Оба склада</option>
              <WarehouseOptions />
            </select>
            <SearchBox
              value={query}
              onChange={(v) => {
                search(v);
                setPage(0);
              }}
              placeholder="SKU или название"
            />
          </div>
        </div>
        {matches.length ? (
          <StockTable items={matches.slice(page * 20, page * 20 + 20)} />
        ) : (
          <Empty />
        )}
        <Pager
          page={page}
          onChange={setPage}
          total={matches.length}
          size={20}
        />
      </section>
    </>
  );
}
const sign = (n: number) => (n > 0 ? "+" + n : String(n));
export function Ledger({ entries }: { entries: Movement[] }) {
  const { open } = useOps();
  if (!entries.length) return <p>Нет складских движений.</p>;
  return (
    <Table
      label="Движения"
      headers={[
        "Действие",
        "Склад",
        "Остаток Δ",
        "Резерв Δ",
        "FIFO Δ",
        "Заказ",
      ]}
    >
      {entries.map((e) => (
        <tr key={e.id}>
          <td>
            {eventName(e.kind)}
            <small>{fmt(e.created_at)}</small>
          </td>
          <td>{wh(e.warehouse)}</td>
          <td>{sign(e.stock_delta)}</td>
          <td>{sign(e.reserved_delta)}</td>
          <td>{rub(e.cost_delta)}</td>
          <td>
            {e.order_id ? (
              <button
                className="link"
                onClick={() => open({ kind: "order", id: e.order_id! })}
              >
                #{e.order_id}
              </button>
            ) : (
              e.source
            )}
          </td>
        </tr>
      ))}
    </Table>
  );
}
export function SkuSheet({ sku }: { sku: string }) {
  const { admin, canEdit, open } = useOps();
  const { data, fallback } = useData<Details>(
    "/products/" + encodeURIComponent(sku),
  );
  const [tab, set] = useState("ledger");
  if (!data) return fallback;
  const p = data.product;
  return (
    <>
      <div className="eyebrow">
        <Box size={15} />
        {sku} · {p.variant}
      </div>
      <h2>{p.name}</h2>
      <p>
        {rub(p.price)} за {p.unit} · {channel(p.source)} · версия {p.version} ·{" "}
        {fmt(p.updated_at)} МСК
      </p>
      {p.digital ? (
        <div className="callout">
          Цифровая поставка без физических остатков. Себестоимость лицензии:{" "}
          {rub(p.digital_cost)}.
        </div>
      ) : (
        <div className="stock-grid">
          {data.stock.map((s) => (
            <div key={s.warehouse} className="panel">
              <small>{wh(s.warehouse)} склад</small>
              <strong>{s.available} шт. доступно</strong>
              <small>
                Всего {s.stock} · в резерве {s.reserved}
              </small>
              {canEdit && (
                <div className="actions">
                  <button
                    className="small"
                    onClick={() =>
                      open({ kind: "intake", sku, warehouse: s.warehouse })
                    }
                  >
                    Движение
                  </button>
                  {s.available < s.min_stock && (
                    <button
                      className="link"
                      onClick={() =>
                        open({ kind: "purchase", sku, warehouse: s.warehouse })
                      }
                    >
                      Закупка
                    </button>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      <Tabs
        value={tab}
        set={set}
        items={{ ledger: "Движения", map: "Внешние ID", price: "История цены" }}
      />
      {tab === "ledger" && <Ledger entries={data.ledger} />}
      {tab === "price" && (
        <>
          {data.prices.map((h) => (
            <div className="line" key={h.changed_at + h.price}>
              <span>{fmt(h.changed_at)}</span>
              <span>{h.source}</span>
              <b>{rub(h.price)}</b>
            </div>
          ))}
        </>
      )}
      {tab === "map" && (
        <>
          {admin && (
            <button onClick={() => open({ kind: "map", sku })}>
              <Link2 size={15} />
              Связать артикул
            </button>
          )}
          {data.mappings.map((m) => (
            <div className="line" key={m.channel + m.external_id}>
              <ChannelTag code={m.channel} />
              <code>{m.external_id}</code>
              <small>{fmt(m.changed_at)}</small>
            </div>
          ))}
          <h3>Изменения соответствий</h3>
          {data.history.map((m, k) => (
            <div className="line" key={k}>
              <span>{m.external_id}</span>
              <span>
                {m.old_sku ?? "—"} → {m.sku}
              </span>
              <small>
                {m.actor} · {fmt(m.changed_at)}
              </small>
            </div>
          ))}
        </>
      )}
    </>
  );
}
function TransferSheet({
  initial,
}: {
  initial: Extract<Sheet, { kind: "intake" }>;
}) {
  const { mutate, busy, open } = useOps();
  const [key] = useState(freshKey);
  const [sku, setSku] = useState(initial.sku ?? "VT-001");
  const [warehouse, setWarehouse] = useState(initial.warehouse ?? "N");
  const [units, setUnits] = useState("1");
  const destination = warehouse === "N" ? "S" : "N";
  const { data, fallback } = useData<Stock[]>("/stock");
  if (!data) return fallback;
  const source = data.find((s) => s.sku === sku && s.warehouse === warehouse);
  const target = data.find((s) => s.sku === sku && s.warehouse === destination);
  const quantity = Number(units);
  const valid =
    source &&
    target &&
    Number.isInteger(quantity) &&
    quantity > 0 &&
    quantity <= Math.min(10000, source.available);
  async function submit() {
    if (
      !valid ||
      busy ||
      !window.confirm(
        `Переместить ${sku}, ${quantity} шт.: ${wh(warehouse)} → ${wh(destination)}?`,
      )
    )
      return;
    const result = await mutate(
      "/stock/transfers",
      { sku, warehouse, destination, quantity, request_key: key },
      "Перемещение проведено",
    );
    if (result) open({ kind: "sku", sku });
  }
  return (
    <>
      <p>
        Оба склада изменятся одновременно. Стоимость каждой партии сохранится,
        резервы останутся на месте.
      </p>
      <form
        className="form-grid"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <label>
          Артикул
          <input
            required
            value={sku}
            maxLength={40}
            onChange={(e) => setSku(e.target.value.trim().toUpperCase())}
          />
        </label>
        <label>
          Переместить, шт.
          <input
            type="number"
            required
            min={1}
            max={Math.min(10000, source?.available ?? 0)}
            value={units}
            onChange={(e) => setUnits(e.target.value)}
          />
        </label>
        <label>
          Откуда
          <select
            value={warehouse}
            onChange={(e) => setWarehouse(e.target.value)}
          >
            <WarehouseOptions />
          </select>
        </label>
        <label>
          Куда
          <input readOnly value={wh(destination)} />
        </label>
        <div
          className={valid ? "callout full" : "callout warning full"}
          aria-live="polite"
        >
          {!source || !target
            ? "Нужен артикул складского товара."
            : !valid
              ? `Доступно: ${source.available} шт. В резерве: ${source.reserved} шт.`
              : `Свободно после операции: ${wh(warehouse)} — ${source.available - quantity} шт., ${wh(destination)} — ${target.available + quantity} шт.`}
        </div>
        <button className="primary full" disabled={!valid || busy}>
          Переместить товар
        </button>
      </form>
    </>
  );
}

export function IntakeSheet({
  initial,
}: {
  initial: Extract<Sheet, { kind: "intake" }>;
}) {
  const { mutate, busy, open } = useOps();
  const [kind, set] = useState("receipt");
  const [key] = useState(freshKey);
  async function submit(f: FormData) {
    const sku = String(f.get("sku")).toUpperCase();
    if (
      kind === "inventory" &&
      !window.confirm(
        "Привести фактический остаток " +
          sku +
          " к " +
          f.get("quantity") +
          " шт.?",
      )
    )
      return;
    const result = await mutate(
      "/stock/movements",
      {
        kind,
        sku,
        warehouse: f.get("warehouse"),
        quantity: Number(f.get("quantity")),
        unit_cost: f.get("cost"),
        request_key: key,
      },
      "Движение проведено",
    );
    if (result) open({ kind: "sku", sku });
  }
  return (
    <>
      <h2>Движение товара</h2>
      <Tabs
        value={kind}
        set={set}
        items={{
          receipt: "Приход",
          transfer: "Перемещение",
          inventory: "Инвентаризация",
        }}
      />
      {kind === "transfer" ? (
        <TransferSheet initial={initial} />
      ) : (
        <>
          <p>
            {kind === "receipt"
              ? "Приход открывает новую партию FIFO."
              : "Введите итоговое количество на складе, включая резерв. Убыль спишется из старейших партий; для излишка нужна стоимость единицы."}
          </p>
          <form
            className="form-grid"
            onSubmit={(e) => {
              e.preventDefault();
              void submit(new FormData(e.currentTarget));
            }}
          >
            <label>
              Артикул
              <input
                name="sku"
                required
                defaultValue={initial.sku ?? "VT-001"}
              />
            </label>
            <label>
              Склад
              <select name="warehouse" defaultValue={initial.warehouse}>
                <WarehouseOptions />
              </select>
            </label>
            <label>
              {kind === "receipt" ? "Поступило, шт." : "Насчитано, шт."}
              <input
                name="quantity"
                type="number"
                min={kind === "receipt" ? 1 : 0}
                max={10000}
                required
                defaultValue="5"
              />
            </label>
            <label>
              Цена единицы, ₽
              <input
                name="cost"
                type="number"
                min={kind === "receipt" ? 0.01 : 0}
                step="0.01"
                required
                defaultValue="500"
              />
            </label>
            <button className="primary full" disabled={busy}>
              <ScanLine size={16} />
              Провести движение
            </button>
          </form>
        </>
      )}
    </>
  );
}
export function MapSheet({
  initial,
}: {
  initial: Extract<Sheet, { kind: "map" }>;
}) {
  const { mutate, busy, open } = useOps();
  async function submit(f: FormData) {
    const sku = String(f.get("sku")).toUpperCase();
    if (
      !window.confirm(
        "Связать " +
          f.get("external") +
          " с " +
          sku +
          " для будущих импортов? Старая связь будет заменена.",
      )
    )
      return;
    const result = await mutate(
      "/products/mapping",
      { sku, external_id: f.get("external"), channel: f.get("channel") },
      "Связь сохранена",
    );
    if (result) open({ kind: "sku", sku });
  }
  return (
    <>
      <h2>Связать SKU</h2>
      <p>
        Это не создаёт товар или заказ. После настройки повторите импорт
        исходного заказа.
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
          <select name="channel" defaultValue={initial.channel}>
            {["store", "ozon", "wb", "woo", "erp", "moysklad", "oneC"].map(
              (k) => (
                <option key={k} value={k}>
                  {channel(k)}
                </option>
              ),
            )}
          </select>
        </label>
        <label>
          Внешний ID
          <input
            name="external"
            required
            maxLength={76}
            defaultValue={initial.external}
          />
        </label>
        <label className="full">
          Внутренний SKU
          <input
            name="sku"
            required
            maxLength={40}
            defaultValue={initial.sku}
            placeholder="VT-001"
          />
        </label>
        <button className="primary full" disabled={busy}>
          Сохранить соответствие
        </button>
      </form>
    </>
  );
}
