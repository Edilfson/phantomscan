# PhantomScan — tek bir agent'ı çalıştırır (Windows, mevcut Claude Code aboneliğiyle).
# Task Scheduler bunu agent başına farklı saatlerde çağırır.
# Kullanım:  run-agent.ps1 strategy_optimizer
#
# Gereksinim: 'claude' CLI PATH'te ve giriş yapılmış olmalı (abonelik; API anahtarı
# gerekmez). Agent prompt'unu uygular, kod/konfig değişikliğini test edip kaydeder.

param(
    [Parameter(Mandatory = $true)]
    [string]$Agent   # strategy_optimizer | reliability_engineer | alpha_researcher | risk_overseer
)

$ErrorActionPreference = "Continue"
$proj = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $proj
$env:PYTHONUTF8 = "1"

$promptFile = Join-Path $proj "agents\$Agent.md"
if (-not (Test-Path $promptFile)) {
    Write-Error "Agent prompt bulunamadı: $promptFile"
    exit 1
}

$log = Join-Path $proj "agents\journal\cron.log"
$stamp = Get-Date -Format o
Add-Content $log "`n===== $stamp  $Agent başladı ====="

# Claude'u headless/otomatik modda çalıştır: prompt dosyasındaki talimatları uygula.
# --dangerously-skip-permissions: unattended çalışsın diye onay sormaz (yerel, izole proje).
claude -p "agents/$Agent.md dosyasindaki talimatlari uygula. Degisiklikten sonra 'python -m pytest' calistir; gecmezse geri al. Kod (.py) degistiysen botlari yeniden baslatmak icin: schtasks /End /TN PhantomScan-Bots; schtasks /Run /TN PhantomScan-Bots" `
    --permission-mode acceptEdits 2>&1 | Tee-Object -FilePath $log -Append

Add-Content $log "===== $stamp  $Agent bitti ====="
