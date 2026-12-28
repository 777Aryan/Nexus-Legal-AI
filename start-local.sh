#!/bin/bash
set -euo pipefail

project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$project_dir"
python_bin="$project_dir/.venv/bin/python"
next_cli="$project_dir/frontend/node_modules/next/dist/bin/next"
node_bin="${LEGAL_AID_NODE:-$HOME/.nvm/versions/node/v20.19.3/bin/node}"
backend_pid=""
frontend_pid=""

die() {
  printf '%s\n' "$*" >&2
  exit 1
}

if [[ ! -x "$node_bin" && -z "${LEGAL_AID_NODE:-}" ]]; then
  node_bin="$(command -v node || true)"
fi

[[ -x "$python_bin" ]] || die "Python virtual environment missing. See the local setup notes."
[[ -x "$node_bin" && -f "$next_cli" ]] || die "Node or frontend dependencies missing. See the local setup notes."

if curl --noproxy '*' --fail --silent --max-time 3 http://127.0.0.1:8000/ |
    grep -Fq 'Legal AI Assistant API is running' &&
   curl --noproxy '*' --fail --silent --max-time 3 http://127.0.0.1:3000/ |
    grep -F 'Nexus Legal AI' >/dev/null; then
  printf 'Legal Aid is already running at http://127.0.0.1:3000/\n'
  exit 0
fi

"$python_bin" - <<'PY'
import os
import socket
from dotenv import load_dotenv
from src.api.services.public_judgments import INDEX_PATH, MODEL_PATH

load_dotenv(".env")
key = os.getenv("GROQ_API_KEY", "").strip()
if not key or key == "your_groq_api_key_here":
    raise SystemExit("Set GROQ_API_KEY in the working copy's .env before starting.")
for path in (INDEX_PATH, MODEL_PATH):
    if not path.is_file():
        raise SystemExit(f"Missing {path.name}. Run .venv/bin/python -m scripts.build_public_judgments.")
for port in (8000, 3000):
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            raise SystemExit(f"Port {port} is unavailable. Stop the process using it before starting.") from None
PY

cleanup() {
  trap - EXIT
  for pid in "$frontend_pid" "$backend_pid"; do
    if [[ -n "$pid" ]]; then
      kill -TERM "$pid" 2>/dev/null || true
    fi
  done
  for pid in "$frontend_pid" "$backend_pid"; do
    if [[ -n "$pid" ]]; then
      wait "$pid" 2>/dev/null || true
    fi
  done
}

wait_for_http() {
  local url="$1" pid="$2" name="$3" deadline=$((SECONDS + 75))
  while (( SECONDS < deadline )); do
    kill -0 "$pid" 2>/dev/null || die "$name exited during startup."
    if curl --noproxy '*' --fail --silent --max-time 3 --output /dev/null "$url"; then
      return
    fi
    sleep 1
  done
  die "$name did not respond at $url."
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 \
  "$python_bin" -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 &
backend_pid=$!
wait_for_http http://127.0.0.1:8000/ "$backend_pid" FastAPI

(
  cd "$project_dir/frontend"
  export NEXT_TELEMETRY_DISABLED=1
  export PATH="$(dirname -- "$node_bin"):$PATH"
  exec "$node_bin" "$next_cli" dev --hostname 127.0.0.1 --port 3000
) &
frontend_pid=$!
wait_for_http http://127.0.0.1:3000/ "$frontend_pid" Next.js

printf '\nLegal Aid is ready at http://127.0.0.1:3000/\nAPI docs: http://127.0.0.1:8000/docs\nPress Ctrl+C to stop both servers.\n'

while kill -0 "$backend_pid" 2>/dev/null && kill -0 "$frontend_pid" 2>/dev/null; do
  sleep 2
done
die "A server stopped. Shutting down the other server."
