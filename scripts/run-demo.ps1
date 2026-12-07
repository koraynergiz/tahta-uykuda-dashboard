# Windows: start Tahta Uykuda in demo mode.   powershell -ExecutionPolicy Bypass -File scripts\run-demo.ps1
$Root = Split-Path -Parent $PSScriptRoot
Set-Location "$Root\backend"
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    py -3 -m venv .venv
    .venv\Scripts\pip install -q -r requirements.txt
}
if (-not (Test-Path "$Root\frontend\dist\index.html")) {
    Push-Location "$Root\frontend"; npm install --no-audit --no-fund; npm run build; Pop-Location
}
$env:TAHTA_DATA_DIR = "$Root\.demo-data"
Write-Host "Login: admin / tahta-demo-2026  ->  http://127.0.0.1:8080"
.venv\Scripts\python -m tahta_uykuda --config "$Root\config\config.dev.toml" demo --demo-password tahta-demo-2026
