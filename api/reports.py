"""Read models over the immutable stock journal and the sales subledger."""

from .db import DB, record, records

SUMMARY = """SELECT coalesce(sum(revenue),0) AS revenue,coalesce(sum(cogs),0) AS cogs,
 coalesce(sum(returned),0) AS returned,coalesce(sum(tax),0) AS tax,coalesce(sum(fee),0) AS fee,
 coalesce(sum(shipping),0) AS shipping,coalesce(sum(revenue-cogs-tax-fee-shipping),0) AS margin FROM margins"""

ORDERS = """SELECT o.id,o.channel,o.external_id,o.warehouse,o.status,o.pay_status,o.problem,o.amount,o.created_at,
        p.name,p.sku,p.digital,l.qty,
        (SELECT count(*) FROM order_line z WHERE z.order_id=o.id) AS lines
 FROM sales_order o JOIN LATERAL (SELECT sku,qty FROM order_line WHERE order_id=o.id ORDER BY sku LIMIT 1) l ON true
 JOIN product p ON p.sku=l.sku"""

RECONCILE = """WITH cost AS (SELECT sku,warehouse,sum(qty_left) AS units,sum(unit_cost*qty_left) AS amount FROM cost_layer GROUP BY sku,warehouse),
 res AS (SELECT sku,warehouse,sum(qty) AS held FROM stock_reservation WHERE status='active' GROUP BY sku,warehouse)
 SELECT b.*,coalesce(c.units,0) AS layer_units,coalesce(c.amount,0) AS layer_value,coalesce(r.held,0) AS active_units
 FROM balances b LEFT JOIN cost c USING(sku,warehouse) LEFT JOIN res r USING(sku,warehouse)
 WHERE b.stock<>coalesce(c.units,0) OR b.reserved<>coalesce(r.held,0) OR b.book_cost<>coalesce(c.amount,0)
    OR b.available<0 OR b.reserved<0"""


def dashboard(db: DB) -> dict:
    totals = record(db, SUMMARY)
    totals.update(
        record(
            db,
            """SELECT count(*) AS orders,
            count(*) FILTER (WHERE status='exception') AS exceptions,
            count(*) FILTER (WHERE status='shipped') AS fulfilled,
            count(*) FILTER (WHERE status IN ('new','reserved')) AS open_orders FROM sales_order""",
        )
    )
    totals.update(
        record(
            db,
            """SELECT count(*) FILTER (WHERE available<min_stock) AS low_stock,
        coalesce(sum(stock),0) AS stock,coalesce(sum(reserved),0) AS reserved,coalesce(sum(available),0) AS available FROM balances""",
        )
    )
    totals.update(
        record(
            db,
            """SELECT
        (SELECT count(*) FROM product) AS products,
        (SELECT count(*) FROM purchase_order WHERE status IN ('approved','draft')) AS purchases,
        (SELECT count(*) FROM payment_event WHERE status='mismatch' AND reviewed_by IS NULL) AS mismatches,
        (SELECT count(*) FROM conflict WHERE resolved_by IS NULL) AS conflicts, now() AS as_of""",
        )
    )
    series = records(
        db,
        """SELECT created_at::date AS day,count(*) AS orders,count(*) FILTER(WHERE channel='store') AS store,
           count(*) FILTER(WHERE channel='wb') AS wb,count(*) FILTER(WHERE channel='ozon') AS ozon,
           count(*) FILTER(WHERE status='shipped') AS fulfilled
           FROM sales_order GROUP BY 1 ORDER BY 1 DESC LIMIT 14""",
    )
    chart = records(
        db,
        """SELECT channel,count(*) AS orders,coalesce(sum(amount) FILTER (WHERE status='shipped'),0) AS revenue
                   FROM sales_order GROUP BY channel ORDER BY orders DESC,channel""",
    )
    return {
        "totals": totals,
        "daily": list(reversed(series)),
        "channels": chart,
        "recent": records(db, ORDERS + " ORDER BY o.id DESC LIMIT 6"),
        "low": records(
            db, "SELECT * FROM balances WHERE available<min_stock ORDER BY available,sku,warehouse LIMIT 5"
        ),
    }


def trace(db: DB, oid: int) -> dict:
    return {
        "order": record(db, "SELECT * FROM sales_order WHERE id=%s", (oid,)),
        "lines": records(
            db,
            """SELECT l.*,p.name,p.variant,p.digital FROM order_line l JOIN product p USING(sku)
                WHERE order_id=%s ORDER BY sku""",
            (oid,),
        ),
        "movements": records(db, "SELECT * FROM stock_movement WHERE order_id=%s ORDER BY id", (oid,)),
        "timeline": records(db, "SELECT * FROM audit_event WHERE subject=%s ORDER BY id", (f"order:{oid}",)),
        "payments": records(db, "SELECT * FROM payment_event WHERE order_id=%s ORDER BY id", (oid,)),
        "margin": record(db, SUMMARY + " WHERE order_id=%s", (oid,)),
    }


def finance(db: DB) -> dict:
    return {
        "summary": record(db, SUMMARY),
        "items": records(
            db,
            """SELECT m.sku,p.name,count(*) AS orders,
                  sum(m.revenue) AS revenue,sum(m.cogs) AS cogs,sum(m.returned) AS returned,
                  sum(m.tax) AS tax,sum(m.fee) AS fee,sum(m.shipping) AS shipping,
                  sum(m.revenue-m.cogs-m.tax-m.fee-m.shipping) AS margin
               FROM margins m JOIN product p USING(sku) GROUP BY m.sku,p.name ORDER BY margin DESC,m.sku""",
        ),
        "settings": record(db, "SELECT tax_rate FROM settings"),
    }


def reconciliation(db: DB) -> dict:
    return {
        "issues": records(db, "SELECT * FROM conflict ORDER BY resolved_by IS NULL DESC,id DESC LIMIT 100"),
        "balances": records(db, RECONCILE),
        "payments": records(
            db,
            """SELECT e.*,o.external_id FROM payment_event e LEFT JOIN sales_order o ON o.id=e.order_id
                           ORDER BY (e.status='mismatch' AND e.reviewed_by IS NULL) DESC,e.id DESC LIMIT 500""",
        ),
        "pending_refunds": records(
            db,
            "SELECT id,external_id,amount FROM sales_order WHERE status IN ('returned','cancelled') AND pay_status='paid' ORDER BY id DESC",
        ),
    }
