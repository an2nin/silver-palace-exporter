# Sets up a local Python environment on first run, then starts the exporter.
# Any arguments are passed through, e.g.  .\run-exporter.ps1 --out D:\exports
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython)) {
    $python = $null
    foreach ($candidate in @('py', 'python')) {
        if (Get-Command $candidate -ErrorAction SilentlyContinue) { $python = $candidate; break }
    }
    if (-not $python) {
        Write-Host 'Python 3.10 or newer is required. Install it from https://www.python.org/downloads/ and run this again.' -ForegroundColor Red
        exit 1
    }
    Write-Host 'First run: setting up a local Python environment (this takes a minute)...' -ForegroundColor Yellow
    & $python -m venv .venv
    & $venvPython -m pip install --quiet --disable-pip-version-check -e .
    if ($LASTEXITCODE -ne 0) { Write-Host 'Installing dependencies failed.' -ForegroundColor Red; exit 1 }
}

& $venvPython -m silver_palace_exporter @args
exit $LASTEXITCODE
