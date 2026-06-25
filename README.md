# PhantomScan

Kendini geliştiren **Solana paper-trading** bot sistemi. Üç bot 7/24 sahte parayla
işlem yapar; dört Claude agent'ı belirli zaman dilimlerinde botları analiz edip
geliştirir ve korur.

> ⚠️ **Bu bir simülasyondur.** Gerçek para, gerçek cüzdan veya özel anahtar yoktur.
> Her bot **10.000$ farazi sermaye** ile başlar. Amaç stratejileri güvenle gözlemlemek
> ve geliştirmek. Paper sonuçları gerçek slippage/MEV'i birebir yansıtmaz (simülatöre
> gerçekçi sürtünme eklenmiştir). Memecoin'lerin çoğu değer kaybeder/rug olur.

## Botlar

| Bot | Strateji |
|-----|----------|
| **sniper** | Yeni çıkan coin'leri rug filtresinden geçirip alır (kademeli kar-al 2x/3x/5x/10x) |
| **copytrader** | Takip edilen büyük cüzdanların alımlarını kopyalar, satınca satar |
| **momentum** | Hacim patlaması + fiyat kırılımı olan teyitli yükselişleri yakalar (trailing stop) |

Stratejiler `config/bots/*.yaml` içinde; agent'lar bunları zamanla iyileştirir.

## Agent'lar

`agents/` — Strategy Optimizer, Reliability Engineer, Alpha Researcher, Risk Overseer.
Detay: [`agents/README.md`](agents/README.md).

## Veri kaynakları (ücretsiz, anahtarsız)

DexScreener (keşif/fiyat/hacim) · Jupiter (yedek fiyat) · Public Solana RPC
(token authority + cüzdan takibi).

## Kurulum

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows PowerShell:  .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Çalıştırma

```bash
# Testler (ağ gerektirmez)
python -m pytest

# Tek tur kuru çalışma — gerçek API'den okur, işlem uygulamaz (smoke test)
python -m src.runner --once --dry-run

# 7/24 canlı paper-trading
python -m src.runner

# Durum panosu
python -m src.dashboard            # tek seferlik
python -m src.dashboard --watch    # 10sn'de bir yenile
```

## TAM OTONOM çalıştırma (PC açık kaldığı sürece, sıfır müdahale)

PC'n hep açıksa en kolayı bu: botlar oturum açılışında başlar, agent'lar takvimde
otomatik gelip botları geliştirir. Agent'lar **mevcut Claude Code aboneliğini** kullanır,
ayrı API anahtarı gerekmez. Tek seferlik kurulum: [`deploy/windows/README.md`](deploy/windows/README.md).

```powershell
powershell -ExecutionPolicy Bypass -File deploy\windows\setup-tasks.ps1
schtasks /Run /TN PhantomScan-Bots
```

## Bulutta 7/24 çalıştırma (bedava)

Şirket ağı engelliyorsa veya 7/24 ayakta kalmasını istiyorsan, temiz internete sahip
bir bedava bulut VM kullan. Tam rehber: [`deploy/setup-oracle.md`](deploy/setup-oracle.md).

- **Oracle Cloud "Always Free" VM** (önerilen) — süresiz bedava Linux VM, kalıcı disk,
  kendi temiz interneti (kurumsal proxy/SSL sorunu olmaz). `deploy/phantomscan.service`
  (systemd) veya `Dockerfile` ile çalışır.
- **Render free uygun değil:** bedava worker yok, 15dk'da uyur, kalıcı disk yok (DB sıfırlanır).

## Windows / kurumsal ağ notları

- **Türkçe karakterler konsolda bozuk görünüyorsa:** oturum için UTF-8 aç:
  `$env:PYTHONUTF8=1` (log dosyası zaten UTF-8'dir).
- **`CERTIFICATE_VERIFY_FAILED` / "güvenilmeyen kök sertifika":** Kurumsal ağ TLS'i
  kesiyor ve proxy'nin kök sertifikası güven deposunda yok. İki seçenek:
  1. (Önerilen) Kurumsal kök CA'yı Windows güven deposuna ekle (IT'den iste) —
     `truststore` onu otomatik kullanır.
  2. Kendi makinende `config/settings.yaml` içinde `verify_ssl: false` yap. Bu
     paper-sim için pratiktir ama TLS MITM doğrulamasını kapatır (güvenlik ödünü).

## Mimari

```
config/        global ayarlar + bot stratejileri + cüzdan listesi
src/core/      config, db (SQLite), models, logging
src/data_sources/  dexscreener, jupiter, solana_rpc, rugcheck, http
src/engine/    paper_broker (simüle yürütme), portfolio (PnL), risk
src/bots/      base_bot + sniper/copytrader/momentum
src/runner.py  7/24 asyncio supervisor
src/dashboard.py  CLI rapor
agents/        4 agent promptu + journal
tests/         pytest birim testleri
data/          phantomscan.db (çalışınca oluşur)
```

Tüm durum tek SQLite dosyasında (`data/phantomscan.db`) tutulur — botlar ve agent'lar
buradan okuyup yazar (denetlenebilirlik).
