#!/usr/bin/env bash
# One-command reproduction.
#
#   ./reproduce.sh              create an isolated venv, verify, reproduce, test
#   ./reproduce.sh --no-venv    use the current interpreter (no venv, no install)
#   ./reproduce.sh --quick      Level 1 integrity verification only
#
# This script never calls a hosted API, never downloads model weights, never reads
# a credential, never writes to data/frozen/ or results/expected/, and never
# depends on a path outside this repository.
set -u -o pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO"

USE_VENV=1
QUICK=0
for arg in "$@"; do
  case "$arg" in
    --no-venv) USE_VENV=0 ;;
    --quick)   QUICK=1 ;;
    -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

rule() { printf '%s\n' "------------------------------------------------------------------------------"; }
step() { rule; printf '%s\n' "$1"; rule; }

FAILED=0
note_fail() { FAILED=1; printf '  ==> FAILED: %s\n' "$1"; }

# ----------------------------------------------------------------- 1. Python version
step "1/7  Python version"
PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null 2>&1 || { echo "python3 not found on PATH"; exit 1; }
"$PY" - <<'EOF' || exit 1
import sys
print(f"  interpreter : {sys.executable}")
print(f"  version     : {sys.version.split()[0]}")
if sys.version_info < (3, 9):
    print("  ERROR: Python 3.9 or newer is required.")
    raise SystemExit(1)
print("  OK")
EOF

# ------------------------------------------------------------- 2. isolated environment
step "2/7  Environment"
if [ "$USE_VENV" -eq 1 ]; then
  VENV="$REPO/.venv"
  if [ ! -x "$VENV/bin/python" ]; then
    echo "  creating $VENV"
    "$PY" -m venv "$VENV" || { echo "  could not create a venv; re-run with --no-venv"; exit 1; }
  else
    echo "  reusing $VENV"
  fi
  PY="$VENV/bin/python"
else
  echo "  --no-venv: using $PY as-is, installing nothing"
fi

# ------------------------------------------------------------------ 3. dependencies
step "3/7  Dependencies"
echo "  Level 1 and Level 2 need no third-party package; they use the standard library."
if [ "$USE_VENV" -eq 1 ]; then
  if "$PY" -m pip install --quiet --disable-pip-version-check -r requirements-lock.txt 2>/dev/null; then
    echo "  installed requirements-lock.txt (pinned)"
  elif "$PY" -m pip install --quiet --disable-pip-version-check -r requirements.txt 2>/dev/null; then
    echo "  installed requirements.txt (unpinned fallback)"
  else
    echo "  could not install the test runner (offline?); tests will be skipped"
  fi
fi

# ---------------------------------------------------- 4. Level 1 integrity verification
step "4/7  Level 1 - integrity verification (hashes, schemas, accounting, reported values, figures)"
"$PY" scripts/verify_results.py || note_fail "Level 1 integrity verification"

if [ "$QUICK" -eq 1 ]; then
  rule
  if [ "$FAILED" -eq 0 ]; then echo "QUICK RUN: PASS (Level 1 only)"; exit 0
  else echo "QUICK RUN: FAIL"; exit 1; fi
fi

# --------------------------------------------------- 5. Level 2 statistical reproduction
step "5/7  Level 2 - statistical reproduction from the frozen trial rows"
"$PY" scripts/reproduce_all.py --mode statistics --clean || note_fail "Level 2 statistical reproduction"

# ------------------------------------------------------------ 6. figure-value verification
step "6/7  Figure values"
"$PY" scripts/verify_figure_values.py || note_fail "figure-value verification"

# --------------------------------------------------------------------------- 7. tests
step "7/7  Test suite"
if "$PY" -c "import pytest" >/dev/null 2>&1; then
  "$PY" -m pytest tests/ -q || note_fail "test suite"
else
  echo "  pytest is not installed; skipping the test suite."
  echo "  install it with: $PY -m pip install -r requirements.txt"
fi

# -------------------------------------------------------------------------- summary
echo
rule
if [ "$FAILED" -eq 0 ]; then
  cat <<'EOF'
RESULT: PASS

  Level 1  integrity verification            OK
  Level 2  statistical reproduction          OK  (every table byte-identical)
           figure values                     OK
           tests                             OK (or skipped if pytest is absent)

  Reproduced tables : results/reproduced/<experiment>/
  Summary           : results/reproduced/reproduction_summary.txt
  Headline values   : results/reproduced/reproduced_headline.json
EOF
  exit 0
else
  echo "RESULT: FAIL  - see the output above, and docs/TROUBLESHOOTING.md"
  exit 1
fi
