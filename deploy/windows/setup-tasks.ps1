# PhantomScan — TAM OTONOM kurulum (Windows Task Scheduler).
# Bu scripti BİR KEZ çalıştır; gerisi otomatik. PC açık kaldığı sürece:
#   - Botlar oturum açılışında başlar ve 7/24 döner (çökerse kendini toparlar).
#   - 4 agent belirli saatlerde otomatik çalışıp botları geliştirir.
#
# Çalıştırma (PowerShell, bu dosyanın olduğu yerden):
#   powershell -ExecutionPolicy Bypass -File .\setup-tasks.ps1
#
# Kaldırmak için:  powershell -ExecutionPolicy Bypass -File .\setup-tasks.ps1 -Remove

param([switch]$Remove)

$proj   = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$windir = Join-Path $proj "deploy\windows"
$pshell = "powershell.exe"
$me     = "$env:USERDOMAIN\$env:USERNAME"

$tasks = @(
    "PhantomScan-Bots", "PhantomScan-Optimizer", "PhantomScan-Reliability",
    "PhantomScan-Alpha", "PhantomScan-Risk"
)

if ($Remove) {
    foreach ($t in $tasks) {
        Unregister-ScheduledTask -TaskName $t -Confirm:$false -ErrorAction SilentlyContinue
        Write-Host "Kaldırıldı: $t"
    }
    return
}

# Tüm görevler kullanıcı oturumundayken çalışır (Claude girişi ve venv erişimi için).
$principal = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited
$settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2)

function New-Action([string]$argline) {
    New-ScheduledTaskAction -Execute $pshell `
        -Argument "-NoProfile -ExecutionPolicy Bypass $argline"
}

function Register-PS([string]$name, $trigger, [string]$argline) {
    $action = New-Action $argline
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger `
        -Principal $principal -Settings $settings -Force | Out-Null
    Write-Host "Kuruldu: $name"
}

# --- Botlar: oturum açılışında başlat (sarmalayıcı 7/24 ayakta tutar) ---
$startScript = Join-Path $windir "start-bots.ps1"
Register-PS "PhantomScan-Bots" (New-ScheduledTaskTrigger -AtLogOn) `
    "-File `"$startScript`""

# Yardımcı: agent görev argümanı
function Agent-Arg([string]$agent) {
    $runScript = Join-Path $windir "run-agent.ps1"
    return "-File `"$runScript`" -Agent $agent"
}

# --- Strategy Optimizer: her gün 09:00 ve 21:00 ---
$t1 = New-ScheduledTaskTrigger -Daily -At 9am
$t2 = New-ScheduledTaskTrigger -Daily -At 9pm
Register-PS "PhantomScan-Optimizer" @($t1, $t2) (Agent-Arg "strategy_optimizer")

# --- Reliability Engineer: her 4 saatte bir ---
$tr = New-ScheduledTaskTrigger -Once -At (Get-Date).Date `
    -RepetitionInterval (New-TimeSpan -Hours 4) -RepetitionDuration ([TimeSpan]::MaxValue)
Register-PS "PhantomScan-Reliability" $tr (Agent-Arg "reliability_engineer")

# --- Alpha Researcher: her gün 12:00 ---
Register-PS "PhantomScan-Alpha" (New-ScheduledTaskTrigger -Daily -At 12pm) `
    (Agent-Arg "alpha_researcher")

# --- Risk Overseer: saatlik ---
$th = New-ScheduledTaskTrigger -Once -At (Get-Date).Date `
    -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration ([TimeSpan]::MaxValue)
Register-PS "PhantomScan-Risk" $th (Agent-Arg "risk_overseer")

Write-Host ""
Write-Host "TAMAM. Tam otonom sistem kuruldu. Botlar bir sonraki oturum açılışında başlar;"
Write-Host "hemen başlatmak için:  schtasks /Run /TN PhantomScan-Bots"
Write-Host "Durum panosu:          python -m src.dashboard --watch"
Write-Host "Görevleri görmek için:  Get-ScheduledTask PhantomScan-*"
