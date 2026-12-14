"use client";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  CircleAlert,
  Inbox,
  LoaderCircle,
  Search,
  X,
} from "lucide-react";
import type { Session, Sheet } from "./model";
import { channel, statusName } from "./i18n";

type WriteResult = {
  id?: number;
  status?: string;
  state?: string;
  duplicate?: boolean;
  problem?: string;
  imported?: number;
  results?: { state: string; id?: number }[];
};
type Operations = {
  session: Session;
  admin: boolean;
  canEdit: boolean;
  busy: boolean;
  version: number;
  open: (sheet: Sheet | null) => void;
  refresh: () => void;
  mutate: (
    path: string,
    body: unknown,
    message: string,
  ) => Promise<WriteResult | null>;
};
export const OperationsContext = createContext<Operations | null>(null);
export const useOps = () => useContext(OperationsContext)!;
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

export async function request<T>(
  path: string,
  body?: unknown,
  csrf?: string,
): Promise<T> {
  const headers = new Headers();
  if (csrf) headers.set("X-CSRF-Token", csrf);
  const multipart = body instanceof FormData;
  if (body !== undefined && !multipart)
    headers.set("Content-Type", "application/json");
  const response = await fetch("/api" + path, {
    method: body === undefined ? "GET" : "POST",
    headers,
    credentials: "same-origin",
    cache: "no-store",
    body:
      body === undefined ? undefined : multipart ? body : JSON.stringify(body),
    signal: AbortSignal.timeout(18000),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) {
    if (response.status === 401 && path !== "/session/login")
      window.dispatchEvent(new Event("tradecore:expired"));
    throw new ApiError(
      data?.detail ||
        "Нет ответа от сервера. Обновите данные и сверьте операцию.",
      response.status,
    );
  }
  return data as T;
}
export function useData<T>(path: string, poll = false) {
  const { version } = useOps();
  const [state, setState] = useState<{
    path: string;
    data?: T;
    error?: string;
  }>({ path: "" });
  const [retry, bump] = useState(0);
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function read() {
      try {
        const data = await request<T>(path);
        if (active) setState({ path, data });
      } catch (e) {
        if (active)
          setState({
            path,
            error: e instanceof Error ? e.message : "Ошибка загрузки",
          });
      } finally {
        if (poll && active) timer = setTimeout(read, 900);
      }
    }
    void read();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [path, version, retry, poll]);
  const data = state.path === path ? state.data : undefined;
  const fallback =
    state.path === path && state.error ? (
      <div role="alert" className="empty">
        <CircleAlert />
        {state.error}
        <button onClick={() => bump((n) => n + 1)}>Повторить</button>
      </div>
    ) : (
      <Loading />
    );
  return { data, fallback };
}
export function Loading() {
  return (
    <div role="status" className="empty">
      <LoaderCircle className="spin" />
      Загрузка данных…
    </div>
  );
}
export function Empty({ text = "Ничего не найдено" }: { text?: string }) {
  return (
    <div className="empty">
      <Inbox />
      {text}
    </div>
  );
}
export function Status({ value }: { value: string }) {
  return <span className={"badge " + value}>{statusName(value)}</span>;
}
export function ChannelTag({ code }: { code: string }) {
  return <span className="channel">{channel(code)}</span>;
}
export function PageTitle({
  title,
  children,
  sub,
}: {
  title: string;
  children?: React.ReactNode;
  sub?: string;
}) {
  return (
    <div className="page-title">
      <div>
        <h1>{title}</h1>
        {sub && <p>{sub}</p>}
      </div>
      <div className="actions">{children}</div>
    </div>
  );
}
export function SearchBox({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
}) {
  return (
    <label className="search">
      <Search size={17} />
      <input
        type="search"
        value={value}
        placeholder={placeholder}
        aria-label={placeholder}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}
export function Table({
  headers,
  children,
  label,
}: {
  headers: string[];
  children: React.ReactNode;
  label: string;
}) {
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label={label}>
      <table
        style={Object.fromEntries(
          headers.map((h, i) => ["--tc-col-" + (i + 1), JSON.stringify(h)]),
        )}
      >
        <thead>
          <tr>
            {headers.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
export function Pager({
  page,
  total,
  size,
  onChange,
}: {
  page: number;
  total: number;
  size: number;
  onChange: (i: number) => void;
}) {
  if (total <= size) return null;
  return (
    <div className="pager">
      <span>
        {page * size + 1}–{Math.min(total, (page + 1) * size)} из {total}
      </span>
      <div>
        <button
          aria-label="Назад"
          disabled={page === 0}
          onClick={() => onChange(page - 1)}
        >
          <ArrowLeft size={16} />
        </button>
        <button
          aria-label="Вперёд"
          disabled={(page + 1) * size >= total}
          onClick={() => onChange(page + 1)}
        >
          <ArrowRight size={16} />
        </button>
      </div>
    </div>
  );
}
export function Tabs({
  items,
  value,
  set,
}: {
  items: Record<string, string>;
  value: string;
  set: (v: string) => void;
}) {
  return (
    <div className="tabs">
      {Object.entries(items).map(([k, n]) => (
        <button key={k} aria-pressed={value === k} onClick={() => set(k)}>
          {n}
        </button>
      ))}
    </div>
  );
}
export function Modal({ children }: { children: React.ReactNode }) {
  const dlg = useRef<HTMLDialogElement>(null);
  const { open } = useOps();
  useEffect(() => {
    const el = dlg.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog ref={dlg} aria-label="Подробности" onCancel={() => open(null)}>
      <button
        autoFocus
        className="close"
        aria-label="Закрыть"
        onClick={() => open(null)}
      >
        <X size={19} />
      </button>
      <div className="sheet">{children}</div>
    </dialog>
  );
}
export function Notice({
  message,
  error,
}: {
  message: string;
  error?: boolean;
}) {
  if (!message) return null;
  return (
    <div
      className={"notice " + (error ? "error" : "")}
      role={error ? "alert" : "status"}
    >
      {error ? <CircleAlert size={18} /> : <CheckCircle2 size={18} />}
      {message}
    </div>
  );
}
export function Metric({
  title,
  value,
  note,
}: {
  title: string;
  value: string;
  note?: string;
}) {
  return (
    <div className="metric">
      <div className="metric-title">{title}</div>
      <strong>{value}</strong>
      {note && <small>{note}</small>}
    </div>
  );
}
export function WarehouseOptions() {
  return (
    <>
      <option value="N">Северный</option>
      <option value="S">Южный</option>
    </>
  );
}
export const freshKey = () => "ui-" + crypto.randomUUID();
