#!/usr/bin/env bash
# Linux x86-64 fallback. Only starts disposable local services; no system packages.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
case "${1:-}" in
  ""|--check|--reset-demo) ;;
  *) echo "Usage: $0 [--check|--reset-demo]" >&2; exit 2 ;;
esac
if [[ "$(uname -sm)" != "Linux x86_64" || "$(id -u)" == 0 ]]; then
  echo "Use a non-root Linux x86_64 account or Docker Compose." >&2
  exit 2
fi
command -v python3.12 >/dev/null
command -v node >/dev/null
command -v npm >/dev/null
command -v curl >/dev/null
python3.12 - <<'PY'
import socket
for port in [5544,6344,8044,3044]:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        s.bind(("127.0.0.1",port))
PY
work="$PWD/.local-demo"
mkdir -p "$work"
if command -v uv >/dev/null; then
  [[ -x "$work/env/bin/python" ]] || uv venv "$work/env" --python python3.12
  uv pip install --python "$work/env/bin/python" -r requirements-local.txt
else
  [[ -x "$work/env/bin/python" ]] || python3.12 -m venv "$work/env"
  "$work/env/bin/python" -m pip install -r requirements-local.txt
fi
export PATH="$work/env/bin:$work/env/lib/python3.12/site-packages/pgserver/pginstall/bin:$PATH"
export NEXT_TELEMETRY_DISABLED=1 APP_MODE=local APP_ORIGIN=http://localhost:3044
export TC_API_INTERNAL=http://127.0.0.1:8044 ENABLE_YOOKASSA_TEST=0
export NO_PROXY="localhost,127.0.0.1${NO_PROXY:+,$NO_PROXY}"
# Install and build before starting the database. The default always reflects the checkout.
npm --prefix web ci --no-audit --no-fund
npm --prefix web run build
if [[ ! -s "$work/dbpass" && ! -f "$work/pg/PG_VERSION" ]]; then
  python -c 'import secrets;print(secrets.token_hex(22))' > "$work/dbpass"
fi
export PGHOST=127.0.0.1 PGPORT=5544 PGUSER=tradecore
export PGPASSWORD="$(cat "$work/dbpass")"
export DATABASE_URL="postgresql://tradecore:$PGPASSWORD@127.0.0.1:5544/tradecore_demo"
if [[ ! -f "$work/pg/PG_VERSION" ]]; then
  initdb -D "$work/pg" -U tradecore -A scram-sha-256 --pwfile="$work/dbpass" --locale=C -E UTF8
fi
pg_ctl -D "$work/pg" -o "-k '' -p 5544 -h 127.0.0.1" -l "$work/db.log" start
pids=()
finish() {
  for p in "${pids[@]}"; do kill "$p" 2>/dev/null || :; done
  for p in "${pids[@]}"; do wait "$p" 2>/dev/null || :; done
  pg_ctl -D "$work/pg" stop -m fast
}
trap finish EXIT
trap 'exit 130' INT TERM
if ! psql -d tradecore_demo -c 'SELECT 1' >/dev/null 2>&1; then
  psql -d postgres -v ON_ERROR_STOP=1 -c 'CREATE DATABASE tradecore_demo'
fi
cachepass="$(python -c 'import secrets; print(secrets.token_hex(18))')"
export REDIS_URL="redis://:$cachepass@127.0.0.1:6344/0"
printf 'port 6344\nbind 127.0.0.1\nsave ""\nrequirepass %s\n' "$cachepass" > "$work/redis.conf"
redis-server "$work/redis.conf" > "$work/redis.log" 2>&1 &
pids+=("$!")
if [[ "${1:-}" == "--reset-demo" ]]; then python -m api.seed --reset-demo; else python -m api.seed; fi
python -m uvicorn api.main:app --host 127.0.0.1 --port 8044 --no-access-log --no-proxy-headers > "$work/api.log" 2>&1 &
pids+=("$!")
python -m api.worker > "$work/worker.log" 2>&1 &
pids+=("$!")
(cd web; exec node start.mjs) > "$work/web.log" 2>&1 &
pids+=("$!")
for i in {1..60}; do
  if curl -fs http://localhost:3044/api/health >/dev/null; then break; fi
  sleep .5
done
curl --fail --silent --show-error http://localhost:3044/api/health
echo
echo 'TradeCore: http://localhost:3044 · press Ctrl+C to stop'
if [[ "${1:-}" == "--check" ]]; then
  python - <<'PY'
import httpx
with httpx.Client(base_url="http://localhost:3044/api/",trust_env=False) as client:
    result=client.post("session/login",json={"username":"admin","password":"demo-admin"})
    result.raise_for_status()
    d=client.get("dashboard").json()["totals"]
    assert d["orders"]>=500 and d["products"]>=200
    print(f'PASS frontend proxy + API: {d["orders"]} orders, {d["products"]} products')
PY
else
  wait -n "${pids[@]}"
fi
