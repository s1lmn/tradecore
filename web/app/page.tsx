"use client";
import { useEffect, useRef, useState } from "react";
import {
  Boxes,
  ChartNoAxesCombined,
  ChevronRight,
  ClipboardCheck,
  Download,
  FileCheck2,
  LayoutDashboard,
  LogOut,
  Menu,
  PackagePlus,
  Plug,
  RefreshCw,
  ShoppingBag,
  Warehouse,
  X,
} from "lucide-react";
import type { Role, Screen, Session, Sheet } from "./model";
import { strings } from "./i18n";
import {
  ApiError,
  Loading,
  Modal,
  Notice,
  OperationsContext,
  request,
  useOps,
} from "./ui";
import { Overview, OrderSheet, Orders, NewOrder, Finance } from "./sales";
import {
  Catalog,
  SkuSheet,
  Stockroom,
  IntakeSheet,
  MapSheet,
} from "./inventory";
import { Buy, PurchaseSheet, UploadSheet, RatesSheet } from "./procurement";
import { Integrations, Reconcile } from "./integrations";

const screens = {
  overview: Overview,
  products: Catalog,
  stock: Stockroom,
  orders: Orders,
  purchases: Buy,
  sync: Integrations,
  finance: Finance,
  reconcile: Reconcile,
};
const links = {
  overview: LayoutDashboard,
  products: Boxes,
  stock: Warehouse,
  orders: ShoppingBag,
  purchases: PackagePlus,
  sync: Plug,
  finance: ChartNoAxesCombined,
  reconcile: ClipboardCheck,
};
function Logo() {
  return (
    <div className="logo">
      <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
        <path
          fill="currentColor"
          d="m1 9 15-8 15 8-15 8zM1 13l13 7v11L1 24zM18 20l13-7v11l-13 7z"
        />
      </svg>
      TradeCore
    </div>
  );
}
function Login({ signed }: { signed: (s: Session) => void }) {
  const [role, setRole] = useState<Role>("admin");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function enter() {
    setBusy(true);
    setError("");
    try {
      signed(
        await request<Session>("/session/login", {
          username: role,
          password: "demo-" + role,
        }),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Ошибка входа");
      setBusy(false);
    }
  }
  return (
    <main className="login">
      <section className="signin" aria-labelledby="sign-title">
        <div className="sign-brand">
          <Logo />
          <span>Учебная база</span>
        </div>
        <div className="sign-body">
          <h1 id="sign-title">Вход в TradeCore</h1>
          <p>Vector Trade · локальная база</p>
          <fieldset>
            <legend>Войти как</legend>
            {(Object.keys(strings.roles) as Role[]).map((r) => (
              <button
                key={r}
                type="button"
                aria-label={strings.roles[r]}
                aria-pressed={role === r}
                onClick={() => setRole(r)}
              >
                <span aria-hidden="true" />
                <span>
                  {strings.roles[r]}
                  <small>
                    {r === "admin"
                      ? "Все операции, согласование закупок и экспорт"
                      : r === "operator"
                        ? "Заказы, склад, прайсы и заявки на закупку"
                        : "Просмотр документов и отчётов"}
                  </small>
                </span>
              </button>
            ))}
          </fieldset>
          <button className="primary enter" disabled={busy} onClick={enter}>
            {busy ? "Открываем…" : "Открыть демо"}
          </button>
          {error && (
            <p role="alert" className="danger">
              {error}
            </p>
          )}
          <p className="micro">
            Данные учебные. Платежи и отгрузки остаются в этой базе.
          </p>
        </div>
      </section>
    </main>
  );
}
function Guide() {
  const { open, admin, busy, mutate } = useOps();
  async function reset() {
    const confirmation = window.prompt(
      "Все локальные изменения TradeCore и сеансы будут удалены. Для сброса введите СБРОС ДЕМО",
    );
    if (confirmation !== "СБРОС ДЕМО") return;
    if (
      await mutate(
        "/demo/reset",
        { confirmation },
        "Учебный набор восстановлен",
      )
    )
      window.dispatchEvent(new Event("tradecore:expired"));
  }
  return (
    <>
      <h2>Проверка резерва по VT-001</h2>
      <p>
        Сценарий для администратора после чистого запуска. Все действия меняют
        только локальные данные.
      </p>
      <ol className="guide">
        <li>
          Откройте{" "}
          <button
            className="link"
            onClick={() => open({ kind: "order", id: 500 })}
          >
            WEB-0500
          </button>{" "}
          и нажмите «Резерв». Остаток хаба VT-001 на Северном складе станет
          недоступен другим заказам.
        </li>
        <li>
          Повторите резерв для{" "}
          <button
            className="link"
            onClick={() => open({ kind: "order", id: 499 })}
          >
            WEB-0499
          </button>
          . В карточке появится дефицит, доступный остаток не уйдёт в минус.
        </li>
        <li>
          Перейдите в{" "}
          <button
            className="link"
            onClick={() =>
              open({ kind: "purchase", sku: "VT-001", warehouse: "N" })
            }
          >
            сравнение предложений
          </button>
          . Выберите поставщика, в «Закупках» согласуйте и примите партию.
        </li>
        <li>
          В WEB-0500 подтвердите тестовую оплату и отгрузите заказ. Вклад в
          прибыль появится под списком позиций. Для WEB-0499 повторите резерв.
        </li>
        <li>
          Проверьте{" "}
          <button
            className="link"
            onClick={() => open({ kind: "sku", sku: "VT-001" })}
          >
            движения VT-001
          </button>
          . В «Сверке» сравните склад с партиями FIFO.
        </li>
      </ol>
      {admin && (
        <button className="danger" disabled={busy} onClick={reset}>
          {busy ? "Восстановление…" : "Сбросить локальное демо"}
        </button>
      )}
    </>
  );
}
function Content({ sheet }: { sheet: Sheet }) {
  switch (sheet.kind) {
    case "order":
      return <OrderSheet id={sheet.id} />;
    case "newOrder":
      return <NewOrder />;
    case "sku":
      return <SkuSheet sku={sheet.sku} />;
    case "purchase":
      return <PurchaseSheet sku={sheet.sku} warehouse={sheet.warehouse} />;
    case "intake":
      return <IntakeSheet initial={sheet} />;
    case "map":
      return <MapSheet initial={sheet} />;
    case "rates":
      return <RatesSheet />;
    case "upload":
      return <UploadSheet />;
    case "guide":
      return <Guide />;
  }
}
function Workspace({
  session,
  leave,
}: {
  session: Session;
  leave: () => void;
}) {
  const [page, setPage] = useState<Screen>("overview");
  const [routeKey, setRouteKey] = useState("");
  const [sheet, open] = useState<Sheet | null>(null);
  const [mobile, setMobile] = useState(false);
  const [version, setVersion] = useState(0);
  const [notice, show] = useState({ message: "", error: false });
  const [busy, setBusy] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const refresh = () => setVersion((v) => v + 1);
  function notify(message: string, error = false) {
    show({ message, error });
    clearTimeout(timer.current);
    timer.current = setTimeout(() => show({ message: "", error: false }), 4000);
  }
  useEffect(() => {
    function route() {
      const hash = window.location.hash.slice(1).split("/")[0] as Screen;
      setRouteKey(window.location.hash);
      setPage(Object.hasOwn(screens, hash) ? hash : "overview");
      setMobile(false);
      open(null);
      window.scrollTo({ top: 0, behavior: "instant" });
    }
    function dismiss(e: KeyboardEvent) {
      if (e.key === "Escape") setMobile(false);
    }
    window.addEventListener("hashchange", route);
    document.addEventListener("keydown", dismiss);
    route();
    return () => {
      clearTimeout(timer.current);
      window.removeEventListener("hashchange", route);
      document.removeEventListener("keydown", dismiss);
    };
  }, []);
  async function mutate(path: string, body: unknown, message: string) {
    if (busy) return null;
    setBusy(true);
    try {
      const data = await request<{
        problem?: string;
        duplicate?: boolean;
        status?: string;
        results?: { state: string; id?: number }[];
        imported?: number;
      }>(path, body, session.csrf);
      const state = data.results?.[0]?.state;
      if (data.problem) notify(data.problem, true);
      else if (data.status === "mismatch")
        notify("Расхождение. Заказ не отмечен оплаченным.", true);
      else if (state === "unmapped" || state === "conflict")
        notify("Заказ не импортирован. Проверьте раздел «Сверка».", true);
      else if (data.duplicate || state === "duplicate")
        notify("Повтор. Новая запись не создана.");
      else
        notify(
          data.imported === undefined
            ? message
            : "Добавлено предложений: " + data.imported,
        );
      refresh();
      return data;
    } catch (e) {
      notify(e instanceof Error ? e.message : "Операция не выполнена", true);
      return null;
    } finally {
      setBusy(false);
    }
  }
  const ScreenComponent = screens[page];
  const admin = session.role === "admin";
  const canEdit = session.role !== "viewer";
  const popup = <Notice {...notice} />;
  return (
    <OperationsContext.Provider
      value={{ session, admin, canEdit, busy, version, open, refresh, mutate }}
    >
      <div className="layout">
        {mobile && (
          <button
            className="scrim"
            aria-label="Закрыть меню"
            onClick={() => setMobile(false)}
          />
        )}
        <aside className={mobile ? "visible" : ""}>
          <div className="brand">
            <Logo />
            <button
              aria-label="Закрыть"
              className="mobile-only"
              onClick={() => setMobile(false)}
            >
              <X />
            </button>
          </div>
          <nav aria-label="Разделы">
            {(Object.keys(links) as Screen[]).map((key) => {
              const Icon = links[key];
              return (
                <div key={key}>
                  {key === "overview" && <small>Операции</small>}
                  {key === "finance" && <small>Контроль</small>}
                  <a
                    href={"#" + key}
                    onClick={() => setMobile(false)}
                    aria-current={page === key ? "page" : undefined}
                  >
                    <Icon size={19} />
                    {strings.screens[key]}
                  </a>
                </div>
              );
            })}
          </nav>
          <div className="aside-footer">
            {canEdit && (
              <button
                className="guide-btn"
                onClick={() => {
                  setMobile(false);
                  open({ kind: "guide" });
                }}
              >
                <FileCheck2 size={18} /> Демо-сценарий
                <ChevronRight size={15} />
              </button>
            )}
            <div className="account">
              <span className="avatar">
                {session.username.slice(0, 1).toUpperCase()}
              </span>
              <div>
                <b>{strings.roles[session.role]}</b>
                <small>
                  {session.public ? "Только чтение" : session.username}
                </small>
              </div>
              {!session.public && (
                <button
                  aria-label="Выйти"
                  title="Выйти"
                  onClick={async () => {
                    if (await mutate("/session/logout", {}, "Вы вышли"))
                      leave();
                  }}
                >
                  <LogOut size={16} />
                </button>
              )}
            </div>
          </div>
        </aside>
        <div className="workspace">
          <header>
            <button
              className="mobile-only icon"
              aria-label="Меню"
              onClick={() => setMobile(true)}
            >
              <Menu size={20} />
            </button>
            <div className="crumb">
              Vector Trade <ChevronRight size={14} />
              <span>{strings.screens[page]}</span>
            </div>
            <div className="header-tools">
              <span className="sandbox">Учебная база</span>
              <button
                title="Обновить данные"
                aria-label="Обновить данные"
                className="icon"
                onClick={() => {
                  refresh();
                  notify("Запрошены свежие данные");
                }}
              >
                <RefreshCw size={17} />
              </button>
              {admin && (
                <a
                  aria-label="Скачать отчёт JSON"
                  title="Скачать отчёт JSON"
                  className="icon"
                  href="/api/export"
                  download
                >
                  <Download size={17} />
                </a>
              )}
            </div>
          </header>
          <main aria-busy={busy} className="content">
            <ScreenComponent key={routeKey} />
          </main>
        </div>
        {sheet ? (
          <Modal key={sheet.kind}>
            <Content sheet={sheet} />
            {popup}
          </Modal>
        ) : (
          popup
        )}
      </div>
    </OperationsContext.Provider>
  );
}
export default function Page() {
  const [session, setSession] = useState<Session | null | undefined>();
  const [error, setError] = useState(false);
  useEffect(() => {
    const expire = () => setSession(null);
    window.addEventListener("tradecore:expired", expire);
    request<Session>("/session/bootstrap")
      .then((data) => setSession(data.role ? data : null))
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) expire();
        else setError(true);
      });
    return () => window.removeEventListener("tradecore:expired", expire);
  }, []);
  if (error)
    return (
      <div role="alert" className="empty">
        Нет связи с API. Проверьте запуск сервера.
        <button onClick={() => location.reload()}>Повторить</button>
      </div>
    );
  if (session === undefined) return <Loading />;
  if (!session) return <Login signed={setSession} />;
  return <Workspace session={session} leave={() => setSession(null)} />;
}
