#!/usr/bin/env bash
# Local development stack with hot reload, without rebuilding the compose images.
#
#   scripts/dev.sh                    start Postgres, migrate, run the API and Next.js
#   scripts/dev.sh login EMAIL ...    create/reuse an account and print how to log in
#                                     (options: --admin  --points N  --nick NICK)
#
# Ports match docker-compose (API 8000, web 3000) because OAuth callbacks and PUBLIC_BASE_URL
# assume 3000. If the compose `api`/`web` containers hold those ports they are stopped (they are
# not removed; `podman compose up -d` brings them back). Override with API_PORT / WEB_PORT.
#
# Compatible with the macOS system bash (3.2): no associative arrays, no `wait -n`.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
API_PORT="${API_PORT:-8000}"
WEB_PORT="${WEB_PORT:-3000}"
LOG_DIR="$ROOT/.dev"
COMPOSE="podman compose"

say() { printf '\033[1m==> %s\033[0m\n' "$*"; }
die() { printf '\033[31mError: %s\033[0m\n' "$*" >&2; exit 1; }

# Reads one KEY=VALUE from the git-ignored .env without sourcing it (it is a compose-style file,
# not guaranteed to be valid shell). Prints nothing when the key is absent or empty.
env_value() {
  [ -f "$ROOT/.env" ] || return 0
  grep -E "^$1=" "$ROOT/.env" | tail -n 1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//' || true
}

export_environment() {
  # Postgres published by docker-compose on host port 5433.
  export DATABASE_URL="${DEV_DATABASE_URL:-postgresql+asyncpg://devquiz:devquiz@localhost:5433/devquiz}"
  export ENV=local
  export PUBLIC_BASE_URL="http://localhost:$WEB_PORT"
  export API_URL="http://localhost:$API_PORT"            # next.config.ts rewrites (browser /api/*)
  export API_INTERNAL_URL="http://localhost:$API_PORT"   # Server Components
  local key value
  for key in GOOGLE_CLIENT_ID GOOGLE_CLIENT_SECRET GITHUB_CLIENT_ID GITHUB_CLIENT_SECRET; do
    value="$(env_value "$key")"
    [ -n "$value" ] && export "$key=$value"
  done
  return 0
}

port_busy() { lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1; }

ensure_database() {
  say "Postgres"
  $COMPOSE up -d postgres >/dev/null 2>&1 || die "could not start Postgres (is the podman machine running?)"
  local i
  for i in $(seq 1 30); do
    if $COMPOSE exec -T postgres pg_isready -U devquiz -d devquiz >/dev/null 2>&1; then return 0; fi
    sleep 1
  done
  die "Postgres did not become ready in 30 s"
}

free_ports() {
  local port
  for port in "$API_PORT" "$WEB_PORT"; do
    if port_busy "$port"; then
      say "Port $port is busy; stopping the compose api/web containers"
      $COMPOSE stop api web >/dev/null 2>&1 || true
      sleep 1
      port_busy "$port" && die "port $port is still in use (lsof -nP -iTCP:$port -sTCP:LISTEN); stop that process or set API_PORT/WEB_PORT"
    fi
  done
  return 0
}

cmd_login() {
  [ $# -ge 1 ] || die "usage: scripts/dev.sh login EMAIL [--admin] [--points N] [--nick NICK]"
  export_environment
  ensure_database
  local token
  token="$(cd "$ROOT/backend" && uv run python -m app.cli.dev_login "$@")" || exit 1
  cat <<MSG

Logged in as $1. In the browser, open http://localhost:$WEB_PORT, open the developer console
(Cmd+Option+J in Chrome) and paste:

  document.cookie = "dq_session=$token; path=/; max-age=2592000"

then reload the page. If you had logged in before, delete the old dq_session cookie first
(DevTools > Application > Cookies). The admin panel is at http://localhost:$WEB_PORT/admin.
MSG
}

PIDS=""
cleanup() {
  trap - EXIT INT TERM
  if [ -n "$PIDS" ]; then
    say "Stopping API and web"
    # Each service runs in its own process group (set -m), so the whole tree is stopped.
    for pid in $PIDS; do kill -TERM -- "-$pid" 2>/dev/null || true; done
    sleep 1
    for pid in $PIDS; do kill -KILL -- "-$pid" 2>/dev/null || true; done
  fi
  echo "Postgres keeps running (stop it with: $COMPOSE stop postgres)."
}

wait_for() { # url, label, seconds
  local i
  for i in $(seq 1 "$3"); do
    if curl -s -o /dev/null --max-time 2 "$1"; then return 0; fi
    sleep 1
  done
  echo "--- last lines of the $2 log ---" >&2
  tail -n 20 "$LOG_DIR/$2.log" >&2 || true
  die "$2 did not start in $3 s (log: $LOG_DIR/$2.log)"
}

cmd_up() {
  for tool in uv npm podman curl lsof; do
    command -v "$tool" >/dev/null 2>&1 || die "'$tool' is required but not installed"
  done
  export_environment
  mkdir -p "$LOG_DIR"
  ensure_database
  free_ports

  say "Migrations"
  (cd "$ROOT/backend" && uv run alembic upgrade head 2>&1 | tail -n 3)

  if [ ! -d "$ROOT/frontend/node_modules" ]; then
    say "Installing frontend dependencies"
    (cd "$ROOT/frontend" && npm ci)
  fi

  set -m # job control: every background service gets its own process group
  trap cleanup EXIT INT TERM

  say "API on :$API_PORT"
  (cd "$ROOT/backend" && exec uv run uvicorn app.main:app --reload --port "$API_PORT") >"$LOG_DIR/api.log" 2>&1 &
  PIDS="$!"
  say "Web on :$WEB_PORT"
  (cd "$ROOT/frontend" && exec npx next dev -p "$WEB_PORT") >"$LOG_DIR/web.log" 2>&1 &
  PIDS="$PIDS $!"

  wait_for "http://localhost:$API_PORT/api/health" api 40
  wait_for "http://localhost:$WEB_PORT/" web 90

  cat <<MSG

Ready:
  site         http://localhost:$WEB_PORT
  admin panel  http://localhost:$WEB_PORT/admin
  API docs     http://localhost:$API_PORT/docs
  logs         $LOG_DIR/api.log, $LOG_DIR/web.log (shown below)

Log in (no OAuth locally), in another terminal:
  scripts/dev.sh login you@example.com --admin --points 3000

Ctrl-C stops the API and the web server.

MSG
  # Follow both logs until Ctrl-C. `tail` runs in the background and we `wait` for it: bash runs
  # a trap only after the current foreground command ends, but `wait` is interrupted by it, so
  # Ctrl-C and a plain `kill` of this script both stop everything immediately.
  tail -n 0 -f "$LOG_DIR/api.log" "$LOG_DIR/web.log" &
  PIDS="$PIDS $!"
  wait "$!" || true
}

case "${1:-up}" in
  up) cmd_up ;;
  login) shift; cmd_login "$@" ;;
  -h|--help|help) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//' ;;
  *) die "unknown command '$1' (try: scripts/dev.sh --help)" ;;
esac
