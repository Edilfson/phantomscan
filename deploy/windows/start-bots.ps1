# PhantomScan — botları 7/24 çalıştıran sarmalayıcı (Windows).
# Runner zaten sonsuz döngüdür; bu sarmalayıcı çökme olursa otomatik yeniden başlatır.
# Task Scheduler "oturum açılışında" bu scripti çağırır.

$ErrorActionPreference = "Continue"
$proj = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)  # ...\Phantomscan
Set-Location $proj
$env:PYTHONUTF8 = "1"

$python = Join-Path $proj ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }  # venv yoksa sistem python

while ($true) {
    Write-Host "$(Get-Date -Format o) PhantomScan botları başlatılıyor..."
    & $python -m src.runner
    Write-Host "$(Get-Date -Format o) runner durdu (kod $LASTEXITCODE). 15sn sonra yeniden..."
    Start-Sleep -Seconds 15
}
