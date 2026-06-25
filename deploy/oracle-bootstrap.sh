#!/usr/bin/env bash
# PhantomScan — Oracle/Linux VM TEK-KOMUT kurulum.
# VM'de projeyi açtıktan sonra bir kez çalıştır:
#     bash deploy/oracle-bootstrap.sh
#
# Yaptıkları: sistem paketleri + venv + bağımlılıklar + testler + systemd servisi
# (botları 7/24 başlatır). Agent'lar (opsiyonel) ayrıca kurulur — aşağıdaki nota bak.
set -euo pipefail

# Proje kökü = bu script'in bir üst dizini
PROJ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
USER_NAME="$(whoami)"
cd "$PROJ"
echo "==> Proje: $PROJ  (kullanıcı: $USER_NAME)"

# 1) Sistem paketleri
echo "==> Sistem paketleri kuruluyor..."
sudo apt-get update -y
sudo apt-get install -y python3-venv python3-pip

# 2) venv + bağımlılıklar
echo "==> Python sanal ortamı ve bağımlılıklar..."
python3 -m venv .venv
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -r requirements.txt

# 3) Testler
echo "==> Testler çalışıyor..."
./.venv/bin/python -m pytest -q || echo "UYARI: testlerde sorun var, yine de devam."

# 4) Smoke test (gerçek API'den okur, işlem yapmaz) — VM'in temiz interneti olmalı
echo "==> Smoke test (dry-run)..."
PYTHONUTF8=1 ./.venv/bin/python -m src.runner --once --dry-run || \
  echo "UYARI: dry-run'da veri çekilemedi (internet/SSL?). settings.yaml kontrol et."

# 5) systemd servisi (botları 7/24 başlatır) — yollar bu kuruluma göre üretilir
echo "==> systemd servisi kuruluyor..."
sudo tee /etc/systemd/system/phantomscan.service >/dev/null <<UNIT
[Unit]
Description=PhantomScan paper-trading bots (7/24)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$USER_NAME
WorkingDirectory=$PROJ
Environment=PYTHONUTF8=1
Environment=PYTHONUNBUFFERED=1
ExecStart=$PROJ/.venv/bin/python -m src.runner
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
UNIT

sudo systemctl daemon-reload
sudo systemctl enable --now phantomscan
echo ""
echo "================================================================"
echo "TAMAM. Botlar 7/24 çalışıyor."
echo "  Canlı log :  journalctl -u phantomscan -f"
echo "  Pano      :  ./.venv/bin/python -m src.dashboard"
echo ""
echo "AGENT'LARI AÇMAK İÇİN (opsiyonel, kendini geliştirme — abonelik kotası kullanır):"
echo "  1) Claude Code CLI kur ve bir kez giriş yap:   claude   (API anahtarı GEREKMEZ)"
echo "  2) Zamanlamayı ekle:                            crontab $PROJ/deploy/agents.cron"
echo "================================================================"
