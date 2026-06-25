# GitHub Actions ile Kurulum (KARTSIZ — sadece e-posta)

Bu yol **kredi kartı / telefon / kimlik istemez.** Sadece bir GitHub hesabı (e-posta)
yeter. Botlar GitHub'ın sunucularında çalışır → **temiz internet** (şirket Umbrella
bloğu yok) → DexScreener/Solana açık. Ücretsiz: **public repo'da sınırsız dakika.**

> Çalışma şekli: 7/24 tek process yerine, GitHub her ~5 dakikada bir botları ~4.5 dk
> çalıştırır. Paper-trading için yeterli. Veritabanı çalışmalar arası cache'te korunur.

---

## A) Sadece BOTLAR (Claude gerekmez, %100 bedava, en hızlı başlangıç)

### 1. GitHub hesabı aç
https://github.com/signup → sadece e-posta. Kart yok.

### 2. Repo oluştur ve kodu yükle
- https://github.com/new → isim: `phantomscan` → **Public** seç → Create.
- Repo sayfasında **"uploading an existing file"** linkine tıkla.
- Masaüstündeki `phantomscan.zip`'i bilgisayarında **aç (extract)**, içindeki
  tüm dosya/klasörleri sürükleyip bırak → **Commit changes**.
  (Tarayıcıdan yükleme şirket ağında çalışır; git kurmana gerek yok.)

> `.github/workflows/` klasörünün de yüklendiğinden emin ol — otomasyon orada.

### 3. Actions'ı aç
- Repo → **Actions** sekmesi → "I understand my workflows, enable them".
- **PhantomScan Bots** workflow'unu seç → **Run workflow** (ilk çalıştırmayı elle başlat).
- Bundan sonra her ~5 dakikada bir otomatik çalışır.

### 4. Sonuçları gör
- **Actions** sekmesinde her çalışmanın logunu görürsün (alım/satım kararları).
- İstersen panoyu da Actions logunda görmek için workflow'a `python -m src.dashboard`
  adımı eklenebilir.

**Bitti.** Botlar artık kartsız, bedava, 7/24'e yakın çalışıyor. 🎉

---

## B) AGENT'ları da aç (kendini geliştirme — opsiyonel)

Agent'lar Claude kullanır. **API anahtarı / kart GEREKMEZ** — mevcut Claude
aboneliğinden bir token üretirsin:

### 1. Token üret (kendi makinende, Claude Code kuruluyken)
```
claude setup-token
```
Çıkan uzun token'ı kopyala. (Bu, aboneliğini temsil eder; ayrı ücret değil.)

### 2. GitHub'a secret olarak ekle
Repo → **Settings → Secrets and variables → Actions → New repository secret**
- Name: `CLAUDE_CODE_OAUTH_TOKEN`
- Secret: (kopyaladığın token)

### 3. Hazır
`PhantomScan Agents` workflow'u takvimde otomatik çalışır:
| Agent | Ne zaman |
|---|---|
| strategy_optimizer | 09:00 & 21:00 (UTC) |
| reliability_engineer | 4 saatte bir |
| alpha_researcher | 12:00 (UTC) |
| risk_overseer | saatlik |

Her agent botları analiz eder, kod/konfig'i geliştirir ve **repoya commit'ler** →
sonraki bot çalışması güncel kodu kullanır. Çalışmaları abonelik kotandan düşer.

> Token eklemezsen Agents workflow'u başarısız olur ama **botlar etkilenmez.**

---

## Sık sorulanlar / sınırlar

- **Neden public repo?** Public'te Actions dakikası sınırsız (bedava). Private'ta aylık
  2000 dk sınırı 5-dakikalık tempoda dolar. Repo'da gizli bilgi yok; token GitHub
  secret olarak şifreli durur (public olsa bile güvenli).
- **Tam 7/24 mü?** Neredeyse. GitHub cron'u yoğunlukta birkaç dk gecikebilir; arada
  ~1 dk boşluk olur. Yeni-coin sniping'de bu gecikme dezavantaj; momentum/copy etkilenmez.
- **Saat dilimi:** Actions cron **UTC**'dir. Türkiye için +3 saat (09:00 UTC = 12:00 TR).
- **Veri kaybı?** DB cache 7 gün erişilmezse silinir; sürekli çalıştığı için sorun olmaz.
  Kalıcılık istersen workflow'u DB'yi repoya commit'leyecek şekilde de ayarlayabiliriz.
