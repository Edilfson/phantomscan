# Oracle Cloud "Always Free" VM'de PhantomScan Kurulumu

Bu rehber sistemi süresiz **bedava** bir Oracle Cloud VM'inde 7/24 çalıştırır.
VM'in kendi temiz interneti olduğu için **şirket ağı engeli / SSL sorunu burada yok** —
`config/settings.yaml` içinde `verify_ssl: true` sorunsuz çalışır.

> İpucu: Şirket ağı SSH'i (port 22) engelliyorsa, tüm adımları Oracle'ın **tarayıcı
> tabanlı Cloud Shell**'inden yap — yerel SSH gerekmez.

---

## 1. Always Free VM oluştur

1. https://www.oracle.com/cloud/free → ücretsiz hesap aç (kart doğrulaması ister,
   **ücret kesmez**; "Always Free" kaynakları süresiz bedavadır).
2. Console → **Compute → Instances → Create Instance**.
3. Image: **Canonical Ubuntu 22.04**. Shape: **Always Free uygun** olanı seç
   (`VM.Standard.A1.Flex` ARM — 1 OCPU / 6 GB yeter; veya `VM.Standard.E2.1.Micro`).
4. SSH anahtarı ekle (veya Cloud Shell kullanacaksan Oracle'ın oluşturduğunu indir).
5. Create.

---

## 2. Kodu VM'e getir

En kolay yol GitHub üzerinden (VM'in temiz interneti var):

1. Şirket PC'nde **tarayıcıdan** GitHub'da bir repo oluştur (browser şirket CA'sına
   güvendiği için çalışır) ve bu projeyi yükle/push'la.
2. VM'de (Cloud Shell ya da SSH):
   ```bash
   sudo apt update && sudo apt install -y git python3-venv python3-pip
   sudo mkdir -p /opt/phantomscan && sudo chown $USER /opt/phantomscan
   git clone https://github.com/<kullanici>/<repo>.git /opt/phantomscan
   cd /opt/phantomscan
   ```

---

## 3. Çalıştır — iki seçenekten biri

### Seçenek A — systemd + venv (önerilen, hafif)

```bash
cd /opt/phantomscan
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Önce smoke test (gerçek API'den okur, işlem yapmaz)
.venv/bin/python -m src.runner --once --dry-run

# Servisi kur
sudo cp deploy/phantomscan.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now phantomscan
journalctl -u phantomscan -f          # canlı log
```

Durumu görmek için:
```bash
cd /opt/phantomscan && .venv/bin/python -m src.dashboard
```

### Seçenek B — Docker

```bash
sudo apt install -y docker.io
sudo docker build -t phantomscan /opt/phantomscan
# data klasörünü host'a bağla ki restart'ta veri kaybolmasın
sudo docker run -d --name phantomscan --restart=always \
  -v /opt/phantomscan/data:/app/data phantomscan
sudo docker logs -f phantomscan
```

---

## 4. Agent'ları zamanla (opsiyonel ama sistemin "kendini geliştiren" kısmı)

Agent'lar Claude Code CLI'yi kullanır. **API anahtarı GEREKMEZ** — mevcut Claude
aboneliğinle bir kez giriş yapman yeter:

```bash
# Claude Code CLI kur (resmi yönerge), sonra giriş yap:
claude                                 # açılınca verilen URL'i tarayıcıda aç,
                                       # aboneliğinle yetkilendir, sonra çık (Ctrl+D)
# crontab'a agent zamanlamasını ekle:
crontab deploy/agents.cron             # veya: crontab -e ile elle yapıştır
```

> Agent çalışmaları **abonelik kotandan** düşer (ayrı para değil). Kota dolarsa o tur
> atlanır, sonraki pencerede otomatik devam eder. `deploy/agents.cron` içindeki
> sıklıkları ayarlayabilirsin. İstersen önce sadece botları çalıştır (0 maliyet),
> agent'ları sonra aç.

---

## 5. Güncelleme

```bash
cd /opt/phantomscan && git pull
# systemd:
sudo systemctl restart phantomscan
# docker:
sudo docker build -t phantomscan . && sudo docker rm -f phantomscan && \
  sudo docker run -d --name phantomscan --restart=always \
  -v /opt/phantomscan/data:/app/data phantomscan
```

## Maliyet özeti
- Oracle Always Free VM: **0 TL** (süresiz).
- Botlar: **0 TL** (sadece ücretsiz API'ler).
- Agent'lar: yalnızca onları açarsan **Claude API kullanımı** kadar ücret.
