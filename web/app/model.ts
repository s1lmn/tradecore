export type Role = "admin" | "operator" | "viewer";
export type Session = {
  username: string;
  role: Role;
  csrf: string;
  public: boolean;
};
export type Screen =
  | "overview"
  | "products"
  | "stock"
  | "orders"
  | "purchases"
  | "sync"
  | "finance"
  | "reconcile";
export type Sheet =
  | { kind: "order"; id: number }
  | { kind: "sku"; sku: string }
  | { kind: "map"; channel?: string; external?: string; sku?: string }
  | { kind: "purchase"; sku: string; warehouse: string }
  | { kind: "intake"; sku?: string; warehouse?: string }
  | { kind: "newOrder" | "rates" | "upload" | "guide" };
export type Money = {
  revenue: number;
  cogs: number;
  returned: number;
  tax: number;
  fee: number;
  shipping: number;
  margin: number;
};
export type Total = Money & {
  orders: number;
  exceptions: number;
  fulfilled: number;
  open_orders: number;
  low_stock: number;
  stock: number;
  reserved: number;
  available: number;
  products: number;
  purchases: number;
  mismatches: number;
  conflicts: number;
  as_of: string;
};
export type Daily = { day: string; orders: number; fulfilled: number };
export type Channel = { channel: string; orders: number; revenue: number };
export type Stock = {
  sku: string;
  name: string;
  variant: string;
  min_stock: number;
  warehouse: string;
  stock: number;
  reserved: number;
  available: number;
  book_cost: number;
};
export type Product = {
  sku: string;
  name: string;
  variant: string;
  price: number;
  currency: string;
  digital: boolean;
  digital_cost: number;
  unit: string;
  barcode: string | null;
  available: number;
  mappings: number;
  source: string;
  updated_at: string;
  version: number;
};
export type Order = {
  id: number;
  channel: string;
  external_id: string;
  warehouse: string;
  status: string;
  pay_status: string;
  problem: string | null;
  amount: number;
  created_at: string;
  name: string;
  sku: string;
  digital: boolean;
  qty: number;
  lines: number;
  fee: number;
  shipping: number;
  tax_rate: number;
};
export type Line = {
  sku: string;
  name: string;
  variant: string;
  digital: boolean;
  price: number;
  qty: number;
  cost: number;
};
export type Movement = {
  id: number;
  warehouse: string;
  kind: string;
  stock_delta: number;
  reserved_delta: number;
  cost_delta: number;
  created_at: string;
  order_id: number | null;
  source: string;
};
export type Payment = {
  id: number;
  provider: string;
  kind: string;
  object_id: string;
  order_id: number;
  external_id: string;
  amount: number;
  currency: string;
  status: string;
  detail: string;
  created_at: string;
  reviewed_by: string | null;
};
export type History = {
  id: number;
  actor: string;
  kind: string;
  created_at: string;
  detail: Record<string, string | number>;
};
export type Trace = {
  order: Order;
  lines: Line[];
  movements: Movement[];
  timeline: History[];
  payments: Payment[];
  margin: Money;
};
export type Mapping = {
  channel: string;
  external_id: string;
  sku: string;
  old_sku?: string;
  actor?: string;
  changed_at: string;
};
export type Details = {
  product: Product;
  mappings: Mapping[];
  history: Mapping[];
  prices: { price: number; source: string; changed_at: string }[];
  stock: Stock[];
  ledger: Movement[];
};
export type Dashboard = {
  totals: Total;
  daily: Daily[];
  channels: Channel[];
  recent: Order[];
  low: Stock[];
};
export type Offer = {
  id: number;
  name: string;
  price: number;
  freight: number;
  currency: string;
  moq: number;
  lead_days: number;
  rate: number;
  unit_cost: number;
  qty: number;
  total: number;
};
export type Quote = {
  balance: Stock;
  incoming: number;
  need: number;
  offers: Offer[];
};
export type Purchase = {
  id: number;
  name: string;
  warehouse: string;
  sku: string;
  qty: number;
  unit_cost: number;
  total: number;
  status: string;
  created_at: string;
  created_by: string;
  approved_by: string | null;
};
export type Purchases = {
  items: Purchase[];
  needs: Stock[];
  rates: { as_of: string; rate: number; currency: string }[];
};
export type Conflict = {
  id: number;
  source: string;
  external_id: string;
  reason: string;
  detail: string;
  resolved_by: string | null;
  created_at: string;
};
export type Reconciliation = {
  issues: Conflict[];
  balances: Stock[];
  payments: Payment[];
  pending_refunds: Order[];
};
export type Diff = {
  sku: string | null;
  external_id: string;
  field: string;
  before: string | null;
  after: string | null;
  owner: string;
  allowed: boolean;
  outcome?: string;
};
export type Job = {
  id: number;
  source: string;
  state: string;
  cursor: number;
  rows: Diff[];
  attempts: number;
  failures: number;
  applied: number;
  skipped: number;
  last_error: string | null;
  updated_at: string;
};
export type Settings = {
  owner_price: string;
  owner_stock: string;
  tax_rate: number;
  version: number;
};
export type SyncState = { settings: Settings; jobs: Job[]; log: History[] };
export type Finance = {
  summary: Money;
  items: (Money & { sku: string; name: string; orders: number })[];
  settings: { tax_rate: number };
};
