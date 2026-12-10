<#
PDS-Lite local setup for Windows (PowerShell 5.1 or 7).
  powershell -ExecutionPolicy Bypass -File .\setup.ps1                 create .venv, install, run offline tests
  powershell -ExecutionPolicy Bypass -File .\setup.ps1 -SkipTests      install only
  powershell -ExecutionPolicy Bypass -File .\setup.ps1 -SkipInstall    reuse an existing .venv
  -Python <path>  interpreter used to create .venv (default: "py -3", then "python")
This script never touches docs/data (operational data) and never pushes anything.
Known: on Windows 1 existing test may fail (network error classification: timeout vs network);
the reference result is the Linux CI 'tests' job.
#>
param(
    [switch]$SkipTests,
    [switch]$SkipInstall,
    [string]$Python = ""
)
$ErrorActionPreference = "Stop"
# Korean Windows defaults to cp949; the tools print Korean and emoji. Python UTF-8 mode while this
# script runs; the previous value is restored at the end (also when started as .\setup.ps1 in your shell).
$prevPythonUtf8 = $env:PYTHONUTF8
$env:PYTHONUTF8 = "1"
try {
Set-Location -Path $PSScriptRoot

function Resolve-BasePython {
    param([string]$Requested)
    if ($Requested) { return @($Requested) }
    if (Get-Command py -ErrorAction SilentlyContinue) { return @("py", "-3") }
    if (Get-Command python -ErrorAction SilentlyContinue) { return @("python") }
    throw "[setup] Python not found. Install Python 3.11+ (python.org, tick 'Add to PATH') and open a new window."
}

$base = Resolve-BasePython -Requested $Python
$exe = $base[0]
$pre = @()
if ($base.Count -gt 1) { $pre = $base[1..($base.Count - 1)] }

& $exe @pre -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if ($LASTEXITCODE -ne 0) { throw "[setup] Python 3.11+ is required (CI uses 3.12)." }

$venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    Write-Host "[setup] creating .venv"
    & $exe @pre -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "[setup] venv creation failed." }
}

if (-not $SkipInstall) {
    Write-Host "[setup] installing requirements.txt + pytest + pyyaml"
    & $venvPy -m pip install --upgrade pip | Out-Null
    & $venvPy -m pip install -r requirements.txt pytest pyyaml
    if ($LASTEXITCODE -ne 0) { throw "[setup] pip install failed (network or proxy?)." }
}

$testRc = 0
if (-not $SkipTests) {
    Write-Host "[setup] running offline tests: python -m pytest tests -q"
    & $venvPy -m pytest tests -q -p no:cacheprovider
    $testRc = $LASTEXITCODE
    if ($testRc -ne 0) {
        Write-Host "[setup] tests reported failures (exit $testRc). Up to 1 known Windows-only failure (network classification);"
        Write-Host "        the reference result is the Linux CI 'tests' job."
    }
}

$rev = "?"
try { $rev = (git rev-parse --short HEAD) } catch { }
Write-Host "[setup] Done. (commit $rev)"
Write-Host "  .\run.ps1 dashboard   # committed dashboard at http://localhost:8000 (read-only)"
Write-Host "  .\run.ps1 sandbox     # run the pipeline on a temporary copy, view at http://localhost:8001"
Write-Host "  .\run.ps1 test        # offline tests"
exit $testRc
}
finally {
    $env:PYTHONUTF8 = $prevPythonUtf8
}
