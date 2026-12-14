import json
import os
import time
from typing import Annotated, Literal

import psycopg
import redis
from fastapi import FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from . import procurement, reports, sync
from .auth import COOKIE, Admin, Operator, Unit, Viewer, public, role, signin
from .db import audit, digest, record, records, require
from .orders import import_order, map_product, receipt, transfer, transition
from .payments import process, simulate
from .schemas import (
    Batch,
    Config,
    Login,
    Mapping,
    Move,
    Notification,
    Purchase,
    Quote,
    Rate,
    ResetDemo,
    Simulator,
    Sync,
    Transfer,
)
from .seed import reset, seed

app = FastAPI(
    title="TradeCore · Vector Trade",
    version="1.1.0",
    description="Single-tenant commerce operations. Local demo uses synthetic data only. Use /session/login and X-CSRF-Token for writes.",
)


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, err: RequestValidationError):
    fields = [str(item["loc"][-1]) for item in err.errors() if item["loc"]]
    return JSONResponse({"detail": "Проверьте поля: " + ", ".join(fields[:5])}, status_code=422)


@app.exception_handler(psycopg.Error)
async def database_error(request: Request, err: psycopg.Error):
    return JSONResponse(
        {"detail": "Изменение не применено. Обновите данные и сверьте операцию."}, status_code=409
    )


@app.middleware("http")
async def boundary(request: Request, call_next):
    if request.method not in ("GET", "HEAD"):
        if public():
            return JSONResponse({"detail": "Только чтение"}, status_code=403)
        origin = request.headers.get("origin")
        allowed = os.getenv("APP_ORIGIN", "http://localhost:3044")
        if origin and origin != allowed:
            return JSONResponse({"detail": "Недопустимый источник"}, status_code=403)
        length = request.headers.get("content-length", "0")
        if "transfer-encoding" in request.headers or not length.isdigit() or int(length) > 1_200_000:
            return JSONResponse({"detail": "Лимит запроса 1,2 МБ"}, status_code=413)
    if request.url.path != "/health":
        # Rate key does not retain a client address. No untrusted forwarded headers.
        ip = digest(request.client.host if request.client else "unknown")[:16]
        login = request.url.path == "/session/login"
        key = f"tc:rate:{ip}:{int(login)}:{int(time.time()) // 60}"
        try:

            def hit():
                pipeline = sync.queue().pipeline()
                pipeline.incr(key)
                pipeline.expire(key, 65)
                return pipeline.execute()[0]

            count = await run_in_threadpool(hit)
            if count > (16 if login else 300):
                return JSONResponse(
                    {"detail": "Слишком много запросов"}, status_code=429, headers={"Retry-After": "60"}
                )
        except redis.RedisError:
            return JSONResponse({"detail": "Сервис готовится. Повторите позже"}, status_code=503)
    result = await call_next(request)
    result.headers["Cache-Control"] = "no-store"
    result.headers["X-Content-Type-Options"] = "nosniff"
    return result


@app.get("/health", tags=["System"])
def health(db: Unit):
    record(db, "SELECT 1 FROM settings")
    try:
        sync.queue().ping()
    except redis.RedisError as error:
        raise HTTPException(503, "Redis unavailable") from error
    return {"status": "ok", "public": public()}


@app.post("/session/login", tags=["Session"])
def login(body: Login, response: Response, db: Unit):
    return signin(db, body, response)


@app.get("/session/bootstrap", tags=["Session"])
def bootstrap(request: Request, db: Unit):
    if public() or request.cookies.get(COOKIE):
        try:
            return role("viewer")(request, db)
        except HTTPException as err:
            if err.status_code != 401:
                raise
    return {"signed_in": False}


@app.get("/session", tags=["Session"])
def session(user: Viewer):
    return user


@app.post("/session/logout", tags=["Session"])
def logout(request: Request, response: Response, user: Viewer, db: Unit):
    db.execute("DELETE FROM auth_session WHERE session_hash=%s", (digest(request.cookies.get(COOKIE, "")),))
    response.delete_cookie(COOKIE, path="/")
    audit(db, user["username"], "logout", "session")
    return {"ok": True}


@app.get("/dashboard", tags=["Analytics"])
def dashboard(db: Unit, user: Viewer):
    return reports.dashboard(db)


@app.get("/products", tags=["Catalog"])
def products(db: Unit, user: Viewer):
    return records(
        db,
        """SELECT p.*,coalesce(sum(b.available),0) AS available,
            (SELECT count(*) FROM channel_product c WHERE c.sku=p.sku) AS mappings
            FROM product p LEFT JOIN balances b ON b.sku=p.sku GROUP BY p.sku ORDER BY p.sku LIMIT 2000""",
    )


@app.get("/products/{sku}", tags=["Catalog"])
def product(sku: str, db: Unit, user: Viewer):
    return {
        "product": record(db, "SELECT * FROM product WHERE sku=%s", (sku,)),
        "mappings": records(db, "SELECT * FROM channel_product WHERE sku=%s ORDER BY channel", (sku,)),
        "history": records(
            db,
            "SELECT * FROM mapping_history WHERE sku=%s OR old_sku=%s ORDER BY id DESC LIMIT 50",
            (sku, sku),
        ),
        "prices": records(db, "SELECT * FROM price_history WHERE sku=%s ORDER BY id DESC LIMIT 50", (sku,)),
        "stock": records(db, "SELECT * FROM balances WHERE sku=%s ORDER BY warehouse", (sku,)),
        "ledger": records(db, "SELECT * FROM stock_movement WHERE sku=%s ORDER BY id DESC LIMIT 100", (sku,)),
    }


@app.post("/products/mapping", tags=["Catalog"])
def remap(item: Mapping, db: Unit, user: Admin):
    return map_product(db, user["username"], item)


@app.get("/stock", tags=["Warehouse"])
def stock(db: Unit, user: Viewer):
    return records(db, "SELECT * FROM balances ORDER BY sku,warehouse LIMIT 4000")


@app.post("/stock/movements", tags=["Warehouse"])
def movement(item: Move, db: Unit, user: Operator):
    require(
        record(db, "SELECT owner_stock FROM settings FOR SHARE")["owner_stock"] == "TradeCore",
        "Остатком владеет ERP",
    )
    require(item.request_key.startswith("ui-"), "Префикс ключа: ui-", 422)
    return receipt(db, user["username"], item)


@app.post("/stock/transfers", tags=["Warehouse"])
def transfer_stock(item: Transfer, db: Unit, user: Operator):
    require(
        record(db, "SELECT owner_stock FROM settings FOR SHARE")["owner_stock"] == "TradeCore",
        "Остатком владеет ERP",
    )
    require(item.request_key.startswith("ui-"), "Префикс ключа: ui-", 422)
    return transfer(db, user["username"], item)


@app.get("/orders", tags=["Sales"])
def orders(
    db: Unit,
    user: Viewer,
    query: Annotated[str, Query(max_length=64)] = "",
    status: Annotated[str, Query(max_length=16)] = "",
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
):
    where = """ WHERE (%s='' OR o.status=%s) AND (o.external_id ILIKE %s OR EXISTS (
          SELECT 1 FROM order_line item WHERE item.order_id=o.id AND item.sku ILIKE %s))"""
    params = (status, status, "%" + query + "%", "%" + query + "%")
    return {
        "items": records(
            db, reports.ORDERS + where + " ORDER BY o.id DESC OFFSET %s LIMIT %s", (*params, offset, limit)
        ),
        "total": record(db, "SELECT count(*) AS count FROM sales_order o" + where, params)["count"],
    }


@app.get("/orders/{oid}", tags=["Sales"])
def order_trace(oid: int, db: Unit, user: Viewer):
    return reports.trace(db, oid)


@app.post("/orders/import", tags=["Sales"])
def import_sales(body: Batch, db: Unit, user: Operator):
    result = [import_order(db, user["username"], item) for item in body.orders]
    return {"results": result, "inserted": sum(item["state"] == "imported" for item in result)}


def register_transitions() -> None:
    def endpoint(action: str):
        def update(oid: int, db: Unit, user: Operator):
            return transition(db, user["username"], oid, action)

        return update

    for action in ("reserve", "cancel", "ship", "return"):
        app.add_api_route(
            "/orders/{oid}/" + action, endpoint(action), methods=["POST"], name=action, tags=["Sales"]
        )


register_transitions()


@app.get("/purchase-orders", tags=["Procurement"])
def purchases(db: Unit, user: Viewer):
    return {
        "items": records(
            db,
            """SELECT p.*,l.sku,l.qty,l.unit_cost,l.unit_cost*l.qty AS total,s.name
          FROM purchase_order p JOIN purchase_line l ON l.purchase_id=p.id JOIN supplier s ON s.id=p.supplier_id
          ORDER BY p.id DESC LIMIT 100""",
        ),
        "needs": records(
            db, "SELECT * FROM balances WHERE available<min_stock ORDER BY sku,warehouse LIMIT 500"
        ),
        "rates": records(db, "SELECT * FROM exchange_rate ORDER BY as_of DESC,currency LIMIT 100"),
    }


@app.post("/supplier-prices/import", tags=["Procurement"])
def prices(file: Annotated[UploadFile, File()], db: Unit, user: Operator):
    offers = procurement.parse_prices(file.filename or "", file.file.read(1_048_577))
    return procurement.store_prices(db, user["username"], offers)


@app.post("/exchange-rates", tags=["Procurement"])
def rates(rate: Rate, db: Unit, user: Admin):
    inserted = db.execute(
        "INSERT INTO exchange_rate VALUES(%s,%s,%s) ON CONFLICT DO NOTHING RETURNING *",
        (rate.as_of, rate.currency, rate.rate),
    ).fetchone()
    require(inserted, "Зафиксированный курс менять нельзя")
    audit(db, user["username"], "fx", rate.currency, rate=rate.rate, as_of=rate.as_of)
    return inserted


@app.post("/purchase-orders/preview", tags=["Procurement"])
def estimate(quote: Quote, db: Unit, user: Viewer):
    return procurement.preview(db, quote)


@app.get("/offers", tags=["Procurement"])
def offers(db: Unit, user: Viewer, sku: str, warehouse: Literal["N", "S"], as_of: str):
    try:
        quote = Quote.model_validate({"sku": sku, "warehouse": warehouse, "as_of": as_of})
    except ValueError as e:
        raise HTTPException(422, "Некорректная дата или артикул") from e
    return procurement.preview(db, quote)


@app.post("/purchase-orders", tags=["Procurement"])
def draft(body: Purchase, db: Unit, user: Operator):
    return procurement.create_purchase(db, user["username"], body)


@app.post("/purchase-orders/{pid}/approve", tags=["Procurement"])
def approve(pid: int, db: Unit, user: Admin):
    return procurement.change_purchase(db, user["username"], pid, "approve")


@app.post("/purchase-orders/{pid}/cancel", tags=["Procurement"])
def cancel(pid: int, db: Unit, user: Admin):
    return procurement.change_purchase(db, user["username"], pid, "cancel")


@app.post("/purchase-orders/{pid}/receive", tags=["Procurement"])
def receive(pid: int, db: Unit, user: Operator):
    require(
        record(db, "SELECT owner_stock FROM settings FOR SHARE")["owner_stock"] == "TradeCore",
        "Остатком владеет ERP",
    )
    return procurement.change_purchase(db, user["username"], pid, "receive")


@app.post("/simulator", tags=["Payments"])
def simulator(body: Simulator, db: Unit, user: Operator):
    return simulate(db, user["username"], body)


@app.post("/payment-events/{provider}", tags=["Payments"])
def payment_event(provider: Literal["sim", "yookassa"], body: Notification, db: Unit):
    # No cookie authority: this route can only look up a pre-existing provider object.
    return process(db, "provider", provider, body)


@app.post("/payments/{eid}/review", tags=["Payments"])
def review(eid: int, db: Unit, user: Admin):
    event = record(
        db,
        """UPDATE payment_event SET reviewed_by=%s WHERE id=%s AND status='mismatch' AND reviewed_by IS NULL RETURNING id""",
        (user["username"], eid),
    )
    audit(db, user["username"], "review", f"payment_event:{eid}")
    return event


@app.get("/sync", tags=["Sync"])
def sync_list(db: Unit, user: Viewer):
    return {
        "settings": record(db, "SELECT owner_price,owner_stock,tax_rate,version FROM settings"),
        "jobs": records(db, "SELECT * FROM sync_job ORDER BY id DESC LIMIT 30"),
        "log": records(db, "SELECT * FROM audit_event WHERE left(kind,4)='woo_' ORDER BY id DESC LIMIT 5"),
    }


@app.post("/settings", tags=["Sync"])
def change_settings(body: Config, db: Unit, user: Admin):
    item = record(
        db,
        """UPDATE settings SET tax_rate=%s,owner_price=%s,owner_stock=%s,version=version+1
                 RETURNING tax_rate,owner_price,owner_stock,version""",
        (body.tax_rate, body.owner_price, body.owner_stock),
    )
    audit(db, user["username"], "settings", "ownership", **item)
    return item


@app.post("/sync/preview", tags=["Sync"])
def preview(body: Sync, db: Unit, user: Operator):
    return sync.preview_sync(db, user["username"], body)


@app.post("/sync/{jid}/execute", tags=["Sync"])
def execute(jid: int, db: Unit, user: Admin):
    job = sync.schedule(db, user["username"], jid, "execute")
    sync.wake(jid)
    return job


@app.post("/sync/{jid}/cancel", tags=["Sync"])
def abort(jid: int, db: Unit, user: Admin):
    return sync.schedule(db, user["username"], jid, "cancel")


@app.get("/sync/{jid}", tags=["Sync"])
def sync_detail(jid: int, db: Unit, user: Viewer):
    return record(db, "SELECT * FROM sync_job WHERE id=%s", (jid,))


@app.get("/reconciliation", tags=["Analytics"])
def reconcile(db: Unit, user: Viewer):
    return reports.reconciliation(db)


@app.post("/conflicts/{cid}/dismiss", tags=["Sync"])
def dismiss(cid: int, db: Unit, user: Admin):
    result = record(
        db,
        """UPDATE conflict SET resolved_by=%s WHERE id=%s AND resolved_by IS NULL AND reason<>'unknown_sku'
                      RETURNING id""",
        (user["username"], cid),
    )
    audit(db, user["username"], "keep_local", f"conflict:{cid}")
    return result


@app.get("/reports/margin", tags=["Analytics"])
def margin(db: Unit, user: Viewer):
    return reports.finance(db)


@app.get("/export", tags=["Analytics"])
def export(db: Unit, user: Admin):
    audit(db, user["username"], "export", "reports")
    dataset = {
        "finance": reports.finance(db),
        "balances": records(db, "SELECT * FROM balances ORDER BY sku,warehouse"),
        "sales": records(db, reports.ORDERS + " ORDER BY o.id"),
        "audit": records(db, "SELECT * FROM audit_event ORDER BY id DESC LIMIT 1000"),
    }
    return Response(
        json.dumps(dataset, ensure_ascii=False, default=str),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=tradecore-report.json"},
    )


@app.post("/demo/reset", tags=["System"])
def reset_demo(body: ResetDemo, db: Unit, user: Admin, response: Response):
    require(
        db.info.dbname in ("tradecore_demo", "tradecore_test") and not public(),
        "Только локальная учебная база",
        403,
    )
    busy = db.execute("SELECT id FROM sync_job WHERE state IN ('queued','running','retry') LIMIT 1").fetchone()
    require(not busy, "Сначала завершите или отмените активный обмен")
    reset(db)
    seed(db)
    audit(db, user["username"], "demo_reset", "sandbox")
    response.delete_cookie(COOKIE, path="/")
    return {"reset": True}
