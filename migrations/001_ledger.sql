-- PostgreSQL 16+. All quantities represent integer sale units.
CREATE TABLE settings (
  singleton boolean PRIMARY KEY CHECK(singleton),
  demo_marker text NOT NULL CHECK(demo_marker = 'vector-trade-sandbox'),
  tax_rate numeric(5,4) NOT NULL CHECK(tax_rate BETWEEN 0 AND 1),
  owner_price text NOT NULL CHECK(owner_price IN ('TradeCore','erp')),
  owner_stock text NOT NULL CHECK(owner_stock IN ('TradeCore','erp')),
  version integer NOT NULL DEFAULT 1
);
INSERT INTO settings VALUES (true, 'vector-trade-sandbox', 0.06, 'TradeCore', 'TradeCore', 1);
CREATE TABLE app_user (
  username text PRIMARY KEY,
  password_hash text NOT NULL,
  role text NOT NULL CHECK(role IN ('admin','operator','viewer'))
);
CREATE TABLE auth_session (
  session_hash text PRIMARY KEY, username text REFERENCES app_user NOT NULL,
  csrf_hash text NOT NULL, expires timestamptz NOT NULL
);
CREATE TABLE product (
  sku text PRIMARY KEY, name text NOT NULL, variant text NOT NULL, unit text NOT NULL,
  barcode text UNIQUE, currency char(3) NOT NULL DEFAULT 'RUB' CHECK(currency='RUB'),
  price numeric(14,2) NOT NULL CHECK(price>0), digital boolean NOT NULL DEFAULT false,
  digital_cost numeric(14,2) NOT NULL DEFAULT 0 CHECK(digital_cost>=0),
  min_stock integer NOT NULL CHECK(min_stock>=0), version integer NOT NULL DEFAULT 1,
  source text NOT NULL, source_version text, updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE channel_product (
  channel text NOT NULL, external_id text NOT NULL, sku text NOT NULL REFERENCES product,
  changed_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(channel,external_id)
);
CREATE INDEX channel_sku ON channel_product(sku);
CREATE TABLE mapping_history (
  id bigserial PRIMARY KEY, channel text NOT NULL, external_id text NOT NULL,
  old_sku text REFERENCES product, sku text NOT NULL REFERENCES product,
  actor text NOT NULL, changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE price_history (
  id bigserial PRIMARY KEY, sku text NOT NULL REFERENCES product, price numeric(14,2) NOT NULL,
  source text NOT NULL, changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE warehouse (id text PRIMARY KEY, name text NOT NULL);
CREATE TABLE sales_order (
  id bigserial PRIMARY KEY, channel text NOT NULL, external_id text NOT NULL, warehouse text REFERENCES warehouse NOT NULL,
  status text NOT NULL DEFAULT 'new' CHECK(status IN ('new','reserved','exception','shipped','returned','cancelled')),
  problem text, amount numeric(14,2) NOT NULL CHECK(amount>0), currency char(3) NOT NULL CHECK(currency='RUB'),
  fee numeric(14,2) NOT NULL CHECK(fee>=0), shipping numeric(14,2) NOT NULL CHECK(shipping>=0),
  tax_rate numeric(5,4) NOT NULL CHECK(tax_rate BETWEEN 0 AND 1), fingerprint text NOT NULL,
  pay_status text NOT NULL DEFAULT 'pending' CHECK(pay_status IN ('pending','paid','refunded')),
  created_at timestamptz NOT NULL DEFAULT now(), shipped_at timestamptz,
  UNIQUE(channel,external_id)
);
CREATE TABLE order_line (
  order_id bigint REFERENCES sales_order, sku text REFERENCES product, qty integer NOT NULL CHECK(qty>0),
  price numeric(14,2) NOT NULL CHECK(price>0), cost numeric(14,2) NOT NULL DEFAULT 0 CHECK(cost>=0),
  PRIMARY KEY(order_id, sku)
);
CREATE TABLE stock_movement (
  id bigserial PRIMARY KEY, warehouse text NOT NULL REFERENCES warehouse, sku text NOT NULL REFERENCES product,
  kind text NOT NULL CHECK(kind IN ('receipt','inventory','reserve','release','ship','return')),
  stock_delta integer NOT NULL, reserved_delta integer NOT NULL, cost_delta numeric(16,2) NOT NULL,
  order_id bigint REFERENCES sales_order, source text NOT NULL,
  event_key text UNIQUE NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
  CHECK((kind='reserve' AND stock_delta=0 AND reserved_delta>0 AND cost_delta=0)
     OR (kind='release' AND stock_delta=0 AND reserved_delta<0 AND cost_delta=0)
     OR (kind='ship' AND stock_delta=reserved_delta AND stock_delta<0 AND cost_delta<=0)
     OR (kind IN ('receipt','return') AND stock_delta>0 AND reserved_delta=0 AND cost_delta>=0)
     OR (kind='inventory' AND reserved_delta=0 AND stock_delta<>0 AND stock_delta*cost_delta>=0))
);
CREATE INDEX ledger_by_sku ON stock_movement (sku,warehouse,id);
CREATE INDEX ledger_by_order ON stock_movement(order_id);
CREATE VIEW balances AS
 SELECT p.sku,p.name,p.variant,p.min_stock,w.id AS warehouse,
        COALESCE(sum(m.stock_delta),0)::int AS stock,
        COALESCE(sum(m.reserved_delta),0)::int AS reserved,
        COALESCE(sum(m.stock_delta-m.reserved_delta),0)::int AS available,
        COALESCE(sum(m.cost_delta),0) AS book_cost
 FROM product p CROSS JOIN warehouse w LEFT JOIN stock_movement m ON (m.sku=p.sku AND m.warehouse=w.id)
 WHERE NOT p.digital GROUP BY p.sku,w.id;
CREATE TABLE stock_reservation (
  order_id bigint, sku text, warehouse text NOT NULL REFERENCES warehouse,
  qty integer NOT NULL CHECK(qty>0), status text NOT NULL CHECK(status IN ('active','shipped','released')),
  PRIMARY KEY(order_id,sku), FOREIGN KEY(order_id,sku) REFERENCES order_line
);
CREATE TABLE cost_layer (
  id bigserial PRIMARY KEY, sku text NOT NULL REFERENCES product, warehouse text NOT NULL REFERENCES warehouse,
  qty_left integer NOT NULL CHECK(qty_left>=0), unit_cost numeric(14,2) NOT NULL CHECK(unit_cost>=0),
  movement_id bigint REFERENCES stock_movement NOT NULL
);
CREATE INDEX fifo_open ON cost_layer (sku, warehouse, id) WHERE qty_left>0;
CREATE TABLE allocation (
  layer_id bigint REFERENCES cost_layer, order_id bigint, sku text, qty integer NOT NULL CHECK(qty>0),
  FOREIGN KEY(order_id,sku) REFERENCES order_line,
  PRIMARY KEY(layer_id,order_id)
);
CREATE TABLE supplier (id text PRIMARY KEY,name text NOT NULL);
CREATE TABLE exchange_rate (
  as_of date, currency char(3), rate numeric(14,6) NOT NULL CHECK(rate>0), PRIMARY KEY(as_of,currency)
);
CREATE TABLE supplier_offer (
  id bigserial PRIMARY KEY, supplier_id text NOT NULL REFERENCES supplier, sku text NOT NULL REFERENCES product,
  price numeric(14,2) NOT NULL CHECK(price>0), freight numeric(14,2) NOT NULL CHECK(freight>=0),
  currency char(3) NOT NULL, moq integer NOT NULL CHECK(moq>0), lead_days integer NOT NULL CHECK(lead_days>=0),
  as_of date NOT NULL, UNIQUE (supplier_id,sku,as_of)
);
CREATE TABLE purchase_order (
  id bigserial PRIMARY KEY, supplier_id text NOT NULL REFERENCES supplier, warehouse text NOT NULL REFERENCES warehouse,
  status text NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','approved','received','cancelled')),
  created_by text NOT NULL, approved_by text, created_at timestamptz NOT NULL DEFAULT now(), request_key text UNIQUE NOT NULL
);
CREATE TABLE purchase_line (
  purchase_id bigint REFERENCES purchase_order, sku text REFERENCES product, qty integer NOT NULL CHECK(qty>0),
  offer_id bigint NOT NULL REFERENCES supplier_offer, exchange_rate numeric(14,6) NOT NULL,
  unit_cost numeric(14,2) NOT NULL CHECK(unit_cost>0), PRIMARY KEY(purchase_id,sku)
);
CREATE TABLE provider_object (
  object_id text PRIMARY KEY, kind text NOT NULL CHECK(kind IN ('payment','refund')), order_id bigint NOT NULL REFERENCES sales_order,
  amount numeric(14,2) NOT NULL, currency char(3) NOT NULL, status text NOT NULL, parent_id text
);
CREATE TABLE payment_event (
  id bigserial PRIMARY KEY, provider text NOT NULL, object_id text NOT NULL,
  kind text NOT NULL, order_id bigint REFERENCES sales_order, amount numeric(14,2) NOT NULL, currency char(3) NOT NULL,
  status text NOT NULL, detail text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), reviewed_by text,
  UNIQUE(provider,kind,object_id)
);
CREATE TABLE payment (
  provider text, object_id text, order_id bigint UNIQUE NOT NULL REFERENCES sales_order,
  amount numeric(14,2) NOT NULL CHECK(amount>0), currency char(3) NOT NULL, PRIMARY KEY(provider,object_id)
);
CREATE TABLE refund (
  provider text, object_id text, order_id bigint UNIQUE NOT NULL REFERENCES sales_order, payment_id text NOT NULL,
  amount numeric(14,2) NOT NULL CHECK(amount>0), currency char(3) NOT NULL, PRIMARY KEY(provider,object_id),
  FOREIGN KEY(provider,payment_id) REFERENCES payment(provider,object_id)
);
CREATE TABLE sync_job (
  id bigserial PRIMARY KEY, source text NOT NULL, state text NOT NULL, cursor integer NOT NULL DEFAULT 0,
  rows jsonb NOT NULL, owner_version int NOT NULL, attempts int NOT NULL DEFAULT 0, inject_429 boolean NOT NULL DEFAULT false,
  applied int NOT NULL DEFAULT 0, skipped int NOT NULL DEFAULT 0, last_error text,
  next_run timestamptz NOT NULL DEFAULT now(), created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE conflict (
  id bigserial PRIMARY KEY, job_id bigint REFERENCES sync_job, source text NOT NULL, external_id text NOT NULL,
  reason text NOT NULL, detail text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), resolved_by text
);
CREATE UNIQUE INDEX one_active_conflict ON conflict (source,external_id,reason) WHERE resolved_by IS NULL;
CREATE TABLE audit_event (
  id bigserial PRIMARY KEY, actor text NOT NULL, kind text NOT NULL, subject text NOT NULL,
  detail jsonb NOT NULL DEFAULT '{}', created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_by_subject ON audit_event(subject, id);
CREATE VIEW margins AS
 SELECT o.id AS order_id, o.external_id,o.channel,o.status,o.shipped_at,l.sku,l.qty,
 CASE WHEN o.status='shipped' THEN l.price*l.qty ELSE 0 END AS revenue,
 CASE WHEN o.status='shipped' THEN l.cost ELSE 0 END AS cogs,
 CASE WHEN o.status='returned' THEN l.price*l.qty ELSE 0 END AS returned,
 CASE WHEN o.status='shipped' THEN round(l.price*l.qty*o.tax_rate,2) ELSE 0 END AS tax,
 round(o.fee*l.price*l.qty/o.amount,2) AS fee, round(o.shipping*l.price*l.qty/o.amount,2) AS shipping
 FROM order_line l JOIN sales_order o ON o.id=l.order_id WHERE o.status IN ('shipped','returned');
