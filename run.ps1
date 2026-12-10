<#
PDS-Lite local runner for Windows (PowerShell 5.1 or 7).
  .\run.ps1 dashboard           serve docs\ (committed data, read-only) at http://localhost:8000
  .\run.ps1 sandbox [-NoServe]  copy the repository to %TEMP%, run the pipeline there with the
                                operational settings, print a summary, serve the copy on :8001
  .\run.ps1 test                python -m pytest tests -q
  -Port <n>                     override the port
The repository's docs\data is never written: the pipeline only runs inside the temporary copy.
If scripts are blocked: powershell -ExecutionPolicy Bypass -File .\run.ps1 dashboard
#>
param(
    [ValidateSet("dashboard", "sandbox", "test")]
    [string]$Mode = "dashboard",
    [switch]$NoServe,
    [int]$Port = 0
)
$ErrorActionPreference = "Stop"
# Korean Windows defaults to cp949; the tools print Korean and emoji. Python UTF-8 mode while this
# script runs; the previous value is restored at the end (also when started as .\run.ps1 in your shell).
$prevPythonUtf8 = $env:PYTHONUTF8
$env:PYTHONUTF8 = "1"
try {
Set-Location -Path $PSScriptRoot
$repo = $PSScriptRoot

$py = Join-Path $repo ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    if (Get-Command python -ErrorAction SilentlyContinue) { $py = "python" }
    else { throw "[run] .venv not found. Run setup.ps1 first." }
}

switch ($Mode) {
    "dashboard" {
        if ($Port -eq 0) { $Port = 8000 }
        Write-Host "[run] dashboard (committed data) -> http://localhost:$Port   (Ctrl+C to stop)"
        & $py -m http.server $Port --bind 127.0.0.1 --directory (Join-Path $repo "docs")
        exit $LASTEXITCODE
    }

    "sandbox" {
        $sb = Join-Path $env:TEMP ("pds-lite-sandbox-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
        Write-Host "[run] sandbox copy: $sb"
        # robocopy: exit codes below 8 mean success
        robocopy $repo $sb /E /XD .git .venv __pycache__ .pytest_cache /NFL /NDL /NJH /NJS /NP | Out-Null
        if ($LASTEXITCODE -ge 8) { throw "[run] copy to the sandbox failed (robocopy $LASTEXITCODE)." }

        $lock = Join-Path $sb "docs\data\official_history.json"
        $before = (Get-FileHash -Algorithm SHA256 -Path $lock).Hash

        Write-Host "[run] pipeline in the sandbox (ADAPTIVE_MODE=reference_only, OFFICIAL_REQUIRES_*=1, network needed)"
        $saved = @{}
        $vars = @{
            "ADAPTIVE_MODE" = "reference_only";
            "OFFICIAL_REQUIRES_F2R_PUBLISHED" = "1";
            "OFFICIAL_REQUIRES_AUTHOR_CORE" = "1";
            "OFFICIAL_REQUIRES_TFAA_PUBLISHED" = "1";
            "PDS_HALT" = ""
        }
        foreach ($k in $vars.Keys) { $saved[$k] = [Environment]::GetEnvironmentVariable($k, "Process") }
        try {
            foreach ($k in $vars.Keys) { [Environment]::SetEnvironmentVariable($k, $vars[$k], "Process") }
            Push-Location $sb
            & $py run_pipeline.py
            $rc = $LASTEXITCODE
        }
        finally {
            Pop-Location
            foreach ($k in $saved.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k], "Process") }
        }
        if ($rc -ne 0) {
            Write-Host "[run] pipeline failed in the sandbox (exit $rc). Nothing in the repository changed."
            exit $rc
        }

        $latest = Get-Content -Raw -Encoding UTF8 -Path (Join-Path $sb "docs\data\portfolio_latest.json") | ConvertFrom-Json
        $after = (Get-FileHash -Algorithm SHA256 -Path $lock).Hash
        Write-Host ("[run] action        : {0}" -f $latest.action.code)
        Write-Host ("[run] official      : {0} -> {1} {2}" -f $latest.official.signal_month, $latest.official.holding_month, $latest.official.status)
        Write-Host ("[run] author check  : {0} {1}/{2} max diff {3}" -f $latest.validation.definition, $latest.validation.exact_matches, $latest.validation.months_checked, $latest.validation.max_abs_diff)
        if ($after -ne $before) { Write-Host "[run] lock file     : would append new month(s) in operations" }
        else { Write-Host "[run] lock file     : unchanged" }

        if (-not $NoServe) {
            if ($Port -eq 0) { $Port = 8001 }
            Write-Host "[run] sandbox dashboard -> http://localhost:$Port   (Ctrl+C to stop; the copy stays in $sb)"
            & $py -m http.server $Port --bind 127.0.0.1 --directory (Join-Path $sb "docs")
            exit $LASTEXITCODE
        }
        Write-Host "[run] sandbox kept at $sb (delete it when done)"
    }

    "test" {
        & $py -m pytest tests -q -p no:cacheprovider
        exit $LASTEXITCODE
    }
}
}
finally {
    $env:PYTHONUTF8 = $prevPythonUtf8
}
