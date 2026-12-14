"use client";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileSearch,
  Play,
  SlidersHorizontal,
} from "lucide-react";
import type { Job, Reconciliation, Settings, SyncState } from "./model";
import { channel, fmt, lookup, num, rub } from "./i18n";
import {
  Empty,
  PageTitle,
  Pager,
  Status,
  Table,
  Tabs,
  useData,
  useOps,
} from "./ui";

function Ownership({ settings }: { settings: Settings }) {
  const { admin, busy, mutate } = useOps();
  async function submit(data: FormData) {
    if (
      !window.confirm(
        "Сохранить владельцев данных и налоговую оценку для новых заказов? Пересоздайте старые предпросмотры.",
      )
    )
      return;
    await mutate(
      "/settings",
      {
        owner_price: data.get("price"),
        owner_stock: data.get("stock"),
        tax_rate: (Number(data.get("tax")) / 100).toFixed(4),
      },
      "Настройки сохранены",
    );
  }
  return (
    <section className="panel settings">
      <div className="panel-head">
        <h2>Владельцы данных</h2>
        <small>Версия {settings.version}</small>
      </div>
      <form
        className="config-form"
        onSubmit={(e) => {
          e.preventDefault();
          void submit(new FormData(e.currentTarget));
        }}
      >
        <label>
          Цена товара
          <select
            name="price"
            disabled={!admin}
            defaultValue={settings.owner_price}
          >
            <option>TradeCore</option>
            <option value="erp">ERP</option>
          </select>
        </label>
        <label>
          Остаток
          <select
            name="stock"
            disabled={!admin}
            defaultValue={settings.owner_stock}
          >
            <option>TradeCore</option>
            <option value="erp">ERP</option>
          </select>
        </label>
        <label>
          Оценка налога, %
          <input
            name="tax"
            type="number"
            required
            disabled={!admin}
            defaultValue={Number((settings.tax_rate * 100).toFixed(2))}
            min={0}
            max={100}
            step="0.01"
          />
        </label>
        {admin && (
          <button disabled={busy}>
            <SlidersHorizontal size={15} />
            Сохранить
          </button>
        )}
      </form>
      <p>
        Заказ приходит из канала. Оплату подтверждает провайдер. Себестоимость
        ведёт TradeCore. При владельце ERP ручной приход и приёмка в TradeCore
        блокируются.
      </p>
    </section>
  );
}
const pending = (j: Job) => ["queued", "running", "retry"].includes(j.state);
function JobDetails({ job }: { job: Job }) {
  const { admin, busy, mutate } = useOps();
  const fields = {
    catalog: "Карточка",
    price: "Цена",
    stock: "Остаток",
    order: "Заказ",
  };
  async function act(action: string) {
    if (
      !window.confirm(
        action === "execute"
          ? "Выполнить обмен в локальной песочнице?"
          : "Остановить задачу? Проведённые строки останутся.",
      )
    )
      return;
    await mutate(
      "/sync/" + job.id + "/" + action,
      {},
      action === "execute" ? "Задача отправлена в очередь" : "Отменено",
    );
  }
  return (
    <section className="panel job">
      <div className="panel-head">
        <h2>
          #{job.id} · {channel(job.source)}
        </h2>
        <Status value={job.state} />
      </div>
      <div className="job-info">
        <small>
          {fmt(job.updated_at)} МСК · курсор {job.cursor}/{job.rows.length} ·
          применено {job.applied} · пропущено {job.skipped} · 429:{" "}
          {job.attempts}
        </small>
        <progress
          max={job.rows.length}
          value={job.cursor}
          aria-label="Прогресс синхронизации"
        />
        {job.last_error && <span className="danger">{job.last_error}</span>}
      </div>
      <Table
        label="Изменения"
        headers={["Связь", "Поле", "До", "После", "Результат"]}
      >
        {job.rows.map((r) => (
          <tr key={r.external_id}>
            <td>
              {r.external_id}
              <small>{r.sku ?? "Не сопоставлено"}</small>
            </td>
            <td>{lookup(fields, r.field)}</td>
            <td>{r.before ?? "—"}</td>
            <td>{r.after ?? "—"}</td>
            <td>
              {r.outcome ? (
                <Status value={r.outcome} />
              ) : job.source === "woo-local" ? (
                "Снимок"
              ) : !r.sku ? (
                "Нет связи"
              ) : r.allowed ? (
                "Разрешено"
              ) : (
                "Пропустить"
              )}
            </td>
          </tr>
        ))}
      </Table>
      <div className="job-actions">
        {admin && ["preview", "failed"].includes(job.state) && (
          <button
            disabled={busy}
            className="primary"
            onClick={() => act("execute")}
          >
            <Play size={15} />
            Выполнить
          </button>
        )}
        {admin && (job.state === "preview" || pending(job)) && (
          <button disabled={busy} onClick={() => act("cancel")}>
            Отменить
          </button>
        )}
        {job.state === "issues" && (
          <a className="link" href="#reconcile">
            Перейти к сверке
          </a>
        )}
      </div>
    </section>
  );
}
export function Integrations() {
  const { canEdit, busy, mutate } = useOps();
  const [poll, setPoll] = useState(false);
  const [selected, select] = useState<number | null>(null);
  const { data, fallback } = useData<SyncState>("/sync", poll);
  const shouldPoll = !!data?.jobs.some(pending);
  useEffect(() => {
    const id = setTimeout(() => setPoll(shouldPoll), 50);
    return () => clearTimeout(id);
  }, [shouldPoll]);
  async function preview(f: FormData) {
    const result = await mutate(
      "/sync/preview",
      Object.fromEntries(f),
      "Предпросмотр создан. Изменений пока нет.",
    );
    if (result?.id) select(result.id);
  }
  if (!data) return fallback;
  const current = data.jobs.find((j) => j.id === selected) ?? data.jobs[0];
  return (
    <>
      <PageTitle
        title="Интеграции"
        sub="Предпросмотр, права записи и журнал обмена"
      />
      {canEdit && (
        <section className="panel settings">
          <div className="panel-head">
            <h2>Симулятор обмена</h2>
            <span className="badge reserved">Simulator</span>
          </div>
          <form
            className="config-form"
            onSubmit={(e) => {
              e.preventDefault();
              void preview(new FormData(e.currentTarget));
            }}
          >
            <label>
              Источник
              <select name="source" defaultValue="ozon">
                {["ozon", "wb", "woo", "moysklad", "oneC", "erp"].map((k) => (
                  <option value={k} key={k}>
                    {channel(k)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Сценарий
              <select name="scenario" defaultValue="all">
                <option value="all">429, конфликт и неизвестный SKU</option>
                <option value="normal">Обычный</option>
                <option value="rate_limit">Лимит 429</option>
                <option value="version">Конфликт версии</option>
                <option value="missing">Нет связи SKU</option>
              </select>
            </label>
            <button disabled={busy} className="primary">
              <FileSearch size={16} />
              Предпросмотр
            </button>
          </form>
          <p>
            Никаких внешних запросов. Реальный обмен WooCommerce доступен только
            через отдельную локальную лабораторию.
          </p>
        </section>
      )}
      {current ? (
        <div className="jobs">
          <section className="panel job-list">
            <div className="panel-head">
              <h2>Журнал</h2>
            </div>
            {data.jobs.map((j) => (
              <button
                key={j.id}
                className={j.id === current.id ? "chosen" : ""}
                onClick={() => select(j.id)}
              >
                <span>
                  #{j.id} · {channel(j.source)}
                  <small>{fmt(j.updated_at)}</small>
                </span>
                <Status value={j.state} />
              </button>
            ))}
          </section>
          <JobDetails job={current} />
        </div>
      ) : (
        <section className="panel">
          <Empty text="В журнале пока нет задач" />
        </section>
      )}
      {data.log.length > 0 && (
        <section className="panel settings">
          <div className="panel-head">
            <h2>WooCommerce · Local real</h2>
          </div>
          {data.log.map((l) => (
            <div className="line" key={l.id}>
              <span>{l.kind}</span>
              <span>
                {l.kind === "woo_import"
                  ? l.detail.products +
                    " товаров · " +
                    l.detail.orders +
                    " заказа"
                  : l.detail.before || l.detail.old}{" "}
                {l.kind !== "woo_import" && "→ " + l.detail.target}
              </span>
              <small>{fmt(l.created_at)}</small>
            </div>
          ))}
        </section>
      )}
      <Ownership key={data.settings.version} settings={data.settings} />
    </>
  );
}

export function Reconcile() {
  const { admin, open, busy, mutate } = useOps();
  const { data, fallback } = useData<Reconciliation>("/reconciliation");
  const [tab, set] = useState("events");
  const [page, setPage] = useState(0);
  if (!data) return fallback;
  const unreviewed = data.payments.filter(
    (p) => p.status === "mismatch" && !p.reviewed_by,
  );
  const active = data.issues.filter((c) => !c.resolved_by);
  const clean = data.balances.length === 0;
  async function resolve(url: string, question: string) {
    if (window.confirm(question))
      await mutate(url, {}, "Решение записано в журнале");
  }
  return (
    <>
      <PageTitle
        title="Сверка"
        sub="Проверка по объекту у провайдера, а не по содержимому вебхука"
      />
      <div className={"callout " + (clean ? "" : "warning")}>
        {clean ? <CheckCircle2 size={18} /> : <AlertTriangle size={18} />}
        {clean
          ? "Остатки, активные резервы и партии FIFO совпадают с журналом движений."
          : "Расхождения остатков: " +
            data.balances.map((b) => b.sku + " / " + b.warehouse).join(", ")}
      </div>
      <section className="panel">
        <div className="filters">
          <Tabs
            value={tab}
            set={(v) => {
              set(v);
              setPage(0);
            }}
            items={{
              events: "Платежи · " + unreviewed.length + " на проверку",
              conflicts: "Конфликты · " + active.length,
              refunds: "К возврату · " + data.pending_refunds.length,
            }}
          />
        </div>
        {tab === "events" && (
          <>
            <Table
              label="Платежи"
              headers={["Объект", "Заказ", "Сумма", "Проверка", "Статус", ""]}
            >
              {data.payments.slice(page * 15, page * 15 + 15).map((p) => (
                <tr key={p.id}>
                  <td>
                    {p.object_id}
                    <small>
                      {p.provider === "sim" ? "Симулятор" : "ЮKassa test"} ·{" "}
                      {fmt(p.created_at)}
                    </small>
                  </td>
                  <td>
                    <button
                      className="link"
                      onClick={() => open({ kind: "order", id: p.order_id })}
                    >
                      {p.external_id}
                    </button>
                  </td>
                  <td>
                    {num(p.amount)} {p.currency}
                  </td>
                  <td>{p.detail}</td>
                  <td>
                    <Status value={p.reviewed_by ? "reviewed" : p.status} />
                  </td>
                  <td>
                    {admin && !p.reviewed_by && p.status === "mismatch" && (
                      <button
                        disabled={busy}
                        className="small"
                        onClick={() =>
                          resolve(
                            "/payments/" + p.id + "/review",
                            "Отметить как проверенное? Это не меняет факт оплаты.",
                          )
                        }
                      >
                        Проверено вручную
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
            <Pager
              page={page}
              total={data.payments.length}
              size={15}
              onChange={setPage}
            />
          </>
        )}
        {tab === "conflicts" &&
          (data.issues.length ? (
            <Table
              label="Конфликты"
              headers={["Источник", "Тип", "Что проверить", "Решение"]}
            >
              {data.issues.map((c) => (
                <tr key={c.id}>
                  <td>
                    {channel(c.source)} · {c.external_id}
                    <small>{fmt(c.created_at)}</small>
                  </td>
                  <td>
                    <Status value={c.reason} />
                  </td>
                  <td>{c.detail}</td>
                  <td>
                    {c.resolved_by ? (
                      <Status value="closed" />
                    ) : !admin ? (
                      <Status value="open" />
                    ) : c.reason === "unknown_sku" ? (
                      <button
                        className="small"
                        onClick={() =>
                          open({
                            kind: "map",
                            channel: c.source,
                            external: c.external_id,
                          })
                        }
                      >
                        Связать SKU
                      </button>
                    ) : (
                      <button
                        className="small"
                        disabled={busy}
                        onClick={() =>
                          resolve(
                            "/conflicts/" + c.id + "/dismiss",
                            "Оставить локальную версию без изменений?",
                          )
                        }
                      >
                        Оставить локальную
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
          ) : (
            <Empty text="Конфликтов пока нет" />
          ))}
        {tab === "refunds" &&
          (data.pending_refunds.length ? (
            <Table label="К возврату" headers={["Заказ", "К возврату"]}>
              {data.pending_refunds.map((o) => (
                <tr key={o.id}>
                  <td>
                    <button
                      className="link"
                      onClick={() => open({ kind: "order", id: o.id })}
                    >
                      {o.external_id}
                    </button>
                  </td>
                  <td>{rub(o.amount)}</td>
                </tr>
              ))}
            </Table>
          ) : (
            <Empty text="Все возвраты проведены" />
          ))}
      </section>
    </>
  );
}
