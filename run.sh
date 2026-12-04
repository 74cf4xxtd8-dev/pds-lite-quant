#!/usr/bin/env bash
# PDS-Lite local runner for macOS / Linux.
#   ./run.sh dashboard            serve docs/ (committed data, read-only) at http://localhost:8000
#   ./run.sh sandbox [--no-serve] copy the repository to a temporary folder, run the pipeline there with
#                                 the operational settings, print a summary, serve the copy on :8001
#   ./run.sh test                 python -m pytest tests -q
# Environment overrides: PDS_PYTHON (interpreter, default .venv/bin/python then python3), PORT.
# The repository's docs/data is never written: the pipeline only runs inside the temporary copy.
set -euo pipefail
cd "$(dirname "$0")"
REPO="$(pwd)"

if [ -n "${PDS_PYTHON:-}" ]; then PY="$PDS_PYTHON"
elif [ -x .venv/bin/python ]; then PY="$REPO/.venv/bin/python"
else PY=python3; fi

mode="${1:-dashboard}"
shift || true

case "$mode" in
  dashboard)
    port="${PORT:-8000}"
    echo "[run] dashboard (committed data) -> http://localhost:$port   (Ctrl+C to stop)"
    exec "$PY" -m http.server "$port" --bind 127.0.0.1 --directory docs
    ;;

  sandbox)
    serve=1
    for arg in "$@"; do
      case "$arg" in
        --no-serve) serve=0 ;;
        *) echo "[run] unknown option: $arg" >&2; exit 2 ;;
      esac
    done
    sb="$(mktemp -d "${TMPDIR:-/tmp}/pds-lite-sandbox-XXXXXX")"
    echo "[run] sandbox copy: $sb"
    if git -C "$REPO" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
      # tracked files from the working tree (includes uncommitted edits, excludes .git and .venv)
      git -C "$REPO" ls-files -z | (cd "$REPO" && xargs -0 tar -cf -) | (cd "$sb" && tar -xf -)
    else
      tar -C "$REPO" --exclude=.git --exclude=.venv --exclude=__pycache__ -cf - . | (cd "$sb" && tar -xf -)
    fi
    before="$(cd "$sb" && "$PY" -c 'import hashlib;print(hashlib.sha256(open("docs/data/official_history.json","rb").read()).hexdigest())')"
    echo "[run] pipeline in the sandbox (ADAPTIVE_MODE=reference_only, OFFICIAL_REQUIRES_*=1, network needed)"
    set +e
    (cd "$sb" && env ADAPTIVE_MODE=reference_only \
        OFFICIAL_REQUIRES_F2R_PUBLISHED=1 OFFICIAL_REQUIRES_AUTHOR_CORE=1 OFFICIAL_REQUIRES_TFAA_PUBLISHED=1 \
        PDS_HALT= "$PY" run_pipeline.py)
    rc=$?
    set -e
    if [ "$rc" -ne 0 ]; then
      echo "[run] pipeline failed in the sandbox (exit $rc). Nothing in the repository changed." >&2
      exit "$rc"
    fi
    (cd "$sb" && BEFORE="$before" "$PY" - <<'PYEOF'
import hashlib, json, os
d = json.load(open("docs/data/portfolio_latest.json", encoding="utf-8"))
lock = open("docs/data/official_history.json", "rb").read()
o, a, v = d.get("official") or {}, d.get("action") or {}, d.get("validation") or {}
print("[run] action        :", a.get("code"), "-", a.get("message") or a.get("reason") or "")
print("[run] official      :", o.get("signal_month"), "->", o.get("holding_month"), o.get("status"))
print("[run] author check  :", v.get("definition"), f'{v.get("exact_matches")}/{v.get("months_checked")}',
      "max diff", v.get("max_abs_diff"))
changed = hashlib.sha256(lock).hexdigest() != os.environ["BEFORE"]
print("[run] lock file     :", "would append new month(s) in operations" if changed else "unchanged")
PYEOF
    )
    if [ "$serve" -eq 1 ]; then
      port="${PORT:-8001}"
      echo "[run] sandbox dashboard -> http://localhost:$port   (Ctrl+C to stop; the copy stays in $sb)"
      exec "$PY" -m http.server "$port" --bind 127.0.0.1 --directory "$sb/docs"
    fi
    echo "[run] sandbox kept at $sb (delete it when done)"
    ;;

  test)
    exec "$PY" -m pytest tests -q -p no:cacheprovider "$@"
    ;;

  -h|--help|help)
    sed -n '2,9p' "$0"
    ;;

  *)
    echo "[run] unknown mode: $mode (dashboard | sandbox | test)" >&2
    exit 2
    ;;
esac
