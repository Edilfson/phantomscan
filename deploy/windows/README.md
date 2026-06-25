# Windows'ta TAM OTONOM Kurulum

PC açık kaldığı sürece sistem kendi kendine çalışır: botlar 7/24 işlem yapar,
agent'lar belirli saatlerde otomatik gelip botları geliştirir. **Sıfır müdahale.**

> ⛔ **ÖNEMLİ — şirket ağı:** Bu yol yalnızca **kripto API'lerini engellemeyen** bir
> internette çalışır. Eğer makinen Cisco Umbrella / Forcepoint / CheckPoint gibi bir
> kurumsal proxy arkasındaysa (DexScreener'a "Untrusted" sertifika dönüyorsa) botlar
> veri çekemez ve hiçbir SSL ayarı bunu aşamaz. O durumda **bulut VM** kullan:
> [`../setup-oracle.md`](../setup-oracle.md). Bu Windows yolu ev/şahsi internet için.

> Agent'lar senin mevcut **Claude Code aboneliğini** kullanır — ayrı API anahtarı
> GEREKMEZ. Sadece bir kez `claude` ile giriş yapılmış olması yeter. Agent çalışmaları
> abonelik kotandan düşer (ekstra para değil).

---

## Tek seferlik kurulum

### 1. Bağımlılıklar
```powershell
cd <proje-klasoru>            # ...\Phantomscan
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

### 2. Şirket ağı / SSL ayarı (bir kez)
Şirket proxy'si TLS'i keser; botların API'lere ulaşması için **birini** yap:

- **(A — temiz yol)** Şirket kök sertifikasını Windows güven deposuna kurdur (IT'den
  iste). `truststore` onu otomatik kullanır, başka ayar gerekmez.
- **(B — pratik yol)** `config/settings.yaml` içinde `verify_ssl: false` yap. Paper-sim
  için makuldür; TLS doğrulamasını kapatır (kendi makinen, senin kararın).

Test et (gerçek API'den okur, işlem yapmaz):
```powershell
.venv\Scripts\python -m src.runner --once --dry-run
```
Satırlarda `başarısız ... SSL` yoksa internet tamam demektir.

### 3. Claude girişi (agent'lar için, bir kez)
```powershell
claude            # açılınca giriş yap (abonelik); sonra çıkabilirsin
```

### 4. Otonom görevleri kur
```powershell
cd deploy\windows
powershell -ExecutionPolicy Bypass -File .\setup-tasks.ps1
schtasks /Run /TN PhantomScan-Bots      # botları hemen başlat
```

Bitti. Bundan sonra PC her açıldığında botlar başlar; agent'lar takvimde çalışır.

---

## İzleme
```powershell
python -m src.dashboard --watch          # canlı portföy/PnL
Get-ScheduledTask PhantomScan-*          # görev durumları
Get-Content agents\journal\cron.log -Tail 40   # agent çıktıları
```

## Takvim (varsayılan)
| Görev | Ne zaman |
|---|---|
| PhantomScan-Bots | Oturum açılışında → 7/24 |
| PhantomScan-Optimizer | Her gün 09:00 & 21:00 |
| PhantomScan-Reliability | Her 4 saatte |
| PhantomScan-Alpha | Her gün 12:00 |
| PhantomScan-Risk | Saatlik |

Saatleri değiştirmek için `setup-tasks.ps1` içindeki tetikleyicileri düzenle ve scripti
tekrar çalıştır (`-Force` ile üzerine yazar).

## Kaldırma
```powershell
powershell -ExecutionPolicy Bypass -File .\setup-tasks.ps1 -Remove
```

## Notlar
- **Konfig değişiklikleri canlıdır** (bot her tur taze okur). Agent bir `.py` dosyasını
  değiştirirse botları yeniden başlatır (`run-agent.ps1` bunu otomatik tetikler).
- Agent'lar abonelik kotası dolduğunda o turu atlar, sonraki pencerede devam eder —
  yine müdahale gerekmez.
- Bu bir PAPER simülasyonudur; gerçek para/cüzdan yoktur.
