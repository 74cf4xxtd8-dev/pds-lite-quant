#!/usr/bin/env bash
# PDS-Lite local setup for macOS / Linux.
#   ./setup.sh                 create .venv, install requirements + pytest, run the offline tests
#   ./setup.sh --skip-tests    install only
#   ./setup.sh --skip-install  reuse an existing .venv (no network needed)
# Environment overrides: PYTHON (interpreter used to create .venv, default python3),
#                        PDS_VENV_ARGS (extra arguments for "python -m venv").
# This script never touches docs/data (operational data) and never pushes anything.
set -euo pipefail
cd "$(dirname "$0")"

SKIP_TESTS=0
SKIP_INSTALL=0
for arg in "$@"; do
  case "$arg" in
    --skip-tests) SKIP_TESTS=1 ;;
    --skip-install) SKIP_INSTALL=1 ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "[setup] unknown option: $arg" >&2; exit 2 ;;
  esac
done

PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "[setup] $PY not found. Install Python 3.11+ (CI uses 3.12) and retry." >&2
  exit 1
fi
if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
  echo "[setup] Python 3.11+ is required; found $("$PY" --version 2>&1)." >&2
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "[setup] creating .venv with $("$PY" --version 2>&1)"
  # shellcheck disable=SC2086
  if ! "$PY" -m venv ${PDS_VENV_ARGS:-} .venv; then
    echo "[setup] venv creation failed. On Debian/Ubuntu: sudo apt install python3-venv" >&2
    exit 1
  fi
fi
VPY=.venv/bin/python

if [ "$SKIP_INSTALL" -eq 0 ]; then
  echo "[setup] installing requirements.txt + pytest + pyyaml"
  "$VPY" -m pip install --upgrade pip >/dev/null
  "$VPY" -m pip install -r requirements.txt pytest pyyaml
fi

TEST_RC=0
if [ "$SKIP_TESTS" -eq 0 ]; then
  echo "[setup] running offline tests: python -m pytest tests -q"
  set +e
  "$VPY" -m pytest tests -q -p no:cacheprovider
  TEST_RC=$?
  set -e
  if [ "$TEST_RC" -ne 0 ]; then
    echo "[setup] tests reported failures (exit $TEST_RC). The reference result is the Linux CI 'tests' job."
  fi
fi

git_rev=$(git rev-parse --short HEAD 2>/dev/null || echo "?")
echo "[setup] Done. (commit $git_rev)"
echo "  ./run.sh dashboard   # committed dashboard at http://localhost:8000 (read-only)"
echo "  ./run.sh sandbox     # run the pipeline on a temporary copy, view at http://localhost:8001"
echo "  ./run.sh test        # offline tests"
exit "$TEST_RC"
