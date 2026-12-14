-- Allocate rounding residuals to the first SKU; line totals always reconcile to the order.
CREATE OR REPLACE VIEW margins AS
WITH base AS (
 SELECT o.id AS order_id,o.external_id,o.channel,o.status,o.shipped_at,l.sku,l.qty,
    CASE WHEN o.status='shipped' THEN l.price*l.qty ELSE 0 END AS revenue,
    CASE WHEN o.status='shipped' THEN l.cost ELSE 0 END AS cogs,
    CASE WHEN o.status='returned' THEN l.price*l.qty ELSE 0 END AS returned,
    CASE WHEN o.status='shipped' THEN round(l.price*l.qty*o.tax_rate,2) ELSE 0 END AS tax_piece,
    CASE WHEN o.status='shipped' THEN round(o.amount*o.tax_rate,2) ELSE 0 END AS tax_due,
    round(o.fee*l.price*l.qty/o.amount,2) AS fee_piece, o.fee AS fee_due,
    round(o.shipping*l.price*l.qty/o.amount,2) AS shipping_piece,o.shipping AS shipping_due,
    row_number() OVER (PARTITION BY o.id ORDER BY l.sku) AS n
 FROM order_line l JOIN sales_order o ON o.id=l.order_id WHERE o.status IN ('shipped','returned')
)
SELECT order_id,external_id,channel,status,shipped_at,sku,qty,revenue,cogs,returned,
       tax_piece+CASE WHEN n=1 THEN tax_due-sum(tax_piece) OVER w ELSE 0 END AS tax,
       fee_piece+CASE WHEN n=1 THEN fee_due-sum(fee_piece) OVER w ELSE 0 END AS fee,
       shipping_piece+CASE WHEN n=1 THEN shipping_due-sum(shipping_piece) OVER w ELSE 0 END AS shipping
FROM base WINDOW w AS (PARTITION BY order_id);
