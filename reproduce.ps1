# One-command reproduction (Windows PowerShell).
#
#   .\reproduce.ps1              create an isolated venv, verify, reproduce, test
#   .\reproduce.ps1 -NoVenv      use the current interpreter (no venv, no install)
#   .\reproduce.ps1 -Quick       Level 1 integrity verification only
#
# This script never calls a hosted API, never downloads model weights, never reads
# a credential, never writes to data\frozen or results\expected, and never depends
# on a path outside this repository.

param(
    [switch]$NoVenv,
    [switch]$Quick
)

$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $repo

function Rule { Write-Host ("-" * 78) }
function Step($text) { Rule; Write-Host $text; Rule }

$script:Failed = $false
function NoteFail($what) { $script:Failed = $true; Write-Host "  ==> FAILED: $what" }

# --------------------------------------------------------------- 1. Python version
Step "1/7  Python version"
$py = if ($env:PYTHON) { $env:PYTHON } else { "python" }
if (-not (Get-Command $py -ErrorAction SilentlyContinue)) {
    Write-Host "python not found on PATH"; exit 1
}
& $py -c @"
import sys
print(f'  interpreter : {sys.executable}')
print(f'  version     : {sys.version.split()[0]}')
if sys.version_info < (3, 9):
    print('  ERROR: Python 3.9 or newer is required.')
    raise SystemExit(1)
print('  OK')
"@
if ($LASTEXITCODE -ne 0) { exit 1 }

# ----------------------------------------------------------- 2. isolated environment
Step "2/7  Environment"
if (-not $NoVenv) {
    $venvPy = Join-Path $repo ".venv\Scripts\python.exe"
    if (-not (Test-Path $venvPy)) {
        Write-Host "  creating .venv"
        & $py -m venv (Join-Path $repo ".venv")
        if ($LASTEXITCODE -ne 0) { Write-Host "  could not create a venv; re-run with -NoVenv"; exit 1 }
    } else {
        Write-Host "  reusing .venv"
    }
    $py = $venvPy
} else {
    Write-Host "  -NoVenv: using $py as-is, installing nothing"
}

# ---------------------------------------------------------------- 3. dependencies
Step "3/7  Dependencies"
Write-Host "  Level 1 and Level 2 need no third-party package; they use the standard library."
if (-not $NoVenv) {
    & $py -m pip install --quiet --disable-pip-version-check -r requirements-lock.txt 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  installed requirements-lock.txt (pinned)"
    } else {
        & $py -m pip install --quiet --disable-pip-version-check -r requirements.txt 2>$null
        if ($LASTEXITCODE -eq 0) { Write-Host "  installed requirements.txt (unpinned fallback)" }
        else { Write-Host "  could not install the test runner (offline?); tests will be skipped" }
    }
}

# -------------------------------------------------- 4. Level 1 integrity verification
Step "4/7  Level 1 - integrity verification (hashes, schemas, accounting, reported values, figures)"
& $py scripts\verify_results.py
if ($LASTEXITCODE -ne 0) { NoteFail "Level 1 integrity verification" }

if ($Quick) {
    Rule
    if (-not $script:Failed) { Write-Host "QUICK RUN: PASS (Level 1 only)"; exit 0 }
    else { Write-Host "QUICK RUN: FAIL"; exit 1 }
}

# ------------------------------------------------- 5. Level 2 statistical reproduction
Step "5/7  Level 2 - statistical reproduction from the frozen trial rows"
& $py scripts\reproduce_all.py --mode statistics --clean
if ($LASTEXITCODE -ne 0) { NoteFail "Level 2 statistical reproduction" }

# ---------------------------------------------------------- 6. figure-value verification
Step "6/7  Figure values"
& $py scripts\verify_figure_values.py
if ($LASTEXITCODE -ne 0) { NoteFail "figure-value verification" }

# ------------------------------------------------------------------------- 7. tests
Step "7/7  Test suite"
& $py -c "import pytest" 2>$null
if ($LASTEXITCODE -eq 0) {
    & $py -m pytest tests\ -q
    if ($LASTEXITCODE -ne 0) { NoteFail "test suite" }
} else {
    Write-Host "  pytest is not installed; skipping the test suite."
    Write-Host "  install it with: $py -m pip install -r requirements.txt"
}

# ------------------------------------------------------------------------ summary
Write-Host ""
Rule
if (-not $script:Failed) {
    Write-Host "RESULT: PASS"
    Write-Host ""
    Write-Host "  Level 1  integrity verification            OK"
    Write-Host "  Level 2  statistical reproduction          OK  (every table byte-identical)"
    Write-Host "           figure values                     OK"
    Write-Host "           tests                             OK (or skipped if pytest is absent)"
    Write-Host ""
    Write-Host "  Reproduced tables : results\reproduced\<experiment>\"
    Write-Host "  Summary           : results\reproduced\reproduction_summary.txt"
    Write-Host "  Headline values   : results\reproduced\reproduced_headline.json"
    exit 0
} else {
    Write-Host "RESULT: FAIL  - see the output above, and docs\TROUBLESHOOTING.md"
    exit 1
}
