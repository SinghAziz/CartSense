# One-command demo bring-up. Run from the repository root:
#   .\scripts\demo.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    throw "No .venv found. Run .\setup-windows.ps1 first."
}

& $python (Join-Path $root "backend\manage.py") migrate --noinput
& $python (Join-Path $root "backend\manage.py") seed_demo

Push-Location (Join-Path $root "frontend")
try {
    npm run build
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "Shopper:   http://127.0.0.1:8000/"
Write-Host "Dashboard: http://127.0.0.1:8000/admin  (manager-a / cartsense)"
Write-Host "Barcodes:  outputs/demo_barcodes.html"
Write-Host ""
& $python (Join-Path $root "backend\manage.py") runserver
