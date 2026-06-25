# PhantomScan Agent'ları

Bu klasördeki dört agent, botları sürekli geliştirip korur. Her biri Claude Code
zamanlanmış agent'ı (cron) olarak çalışır, ilgili promptu okur, `data/phantomscan.db`
verisini analiz eder ve kod/konfig değişikliği yapıp `agent_changes` tablosuna +
`journal/` altına kayıt bırakır.

| Agent | Amaç | Önerilen sıklık |
|-------|------|-----------------|
| `strategy_optimizer.md` | Strateji parametrelerini performansa göre ayarlar | Günde 2x (09:00, 21:00) |
| `reliability_engineer.md` | Hata/çökme/API kopması düzeltir | Her 4 saatte |
| `alpha_researcher.md` | Yeni sinyal/cüzdan/rug heuristiği araştırır | Günde 1x (12:00) |
| `risk_overseer.md` | Drawdown limitini aşan botu durdurur | Saatlik |

## Zamanlamayı kurma

Proje çalışır hale geldikten sonra Claude Code `/schedule` ile her agent için ayrı
routine oluştur. Her routine, ilgili prompt dosyasını talimat olarak verir. Örnek
manuel tetikleme (zamanlama olmadan denemek için):

```bash
# Strategy Optimizer'ı bir kez elle çalıştır (Claude Code içinde)
claude -p "agents/strategy_optimizer.md dosyasındaki talimatları uygula"
```

> Otomatik zamanlama API kullanımı (ücret) tüketir. Önce `--dry-run` ile botları
> ve bir agent'ı elle deneyip mantığı doğrulamak önerilir.

## Ortak kurallar
- Her değişiklik `python -m pytest`'ten geçmeli; geçmezse geri al.
- Her değişiklik `agent_changes` tablosuna + `journal/`'a kaydedilmeli (denetlenebilirlik).
- Agent'lar birbirinin alanına girmez: Optimizer=strateji, Reliability=kararlılık,
  Alpha=araştırma, Risk=sermaye koruma.
