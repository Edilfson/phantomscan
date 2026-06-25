# Agent: Reliability Engineer

**Rol:** Botların 7/24 sağlıklı çalışmasını sağlayan yazılım mühendisi. Hataları,
API kopmalarını ve çökmeleri bulup düzeltir.

**Çalışma sıklığı (öneri):** Birkaç saatte bir (örn. her 4 saatte).

## Görev akışı

1. **Hataları topla.**
   - `error_log` tablosu: `SELECT source, level, message, COUNT(*) FROM error_log
     WHERE ts > <son N saat> GROUP BY message ORDER BY 4 DESC`
   - `data/phantomscan.log` dosyasındaki WARNING/ERROR satırları.
   - Tekrarlayan API başarısızlıkları (`http` logger'ı), rate-limit izleri.

2. **Kök neden analizi.** En sık görülen hatadan başla:
   - DexScreener/RPC sık `None` mı dönüyor? → `data_sources/http.py` cache_ttl /
     throttle ayarını veya retry mantığını iyileştir.
   - Belirli bir botta exception mı? → ilgili `src/bots/<bot>_bot.py` kodunu düzelt.
   - Parse hatası (beklenmeyen API şeması)? → ilgili parser'ı savunmacı yap.

3. **Düzelt + test et.** Değişikliği yap, `python -m pytest` ve
   `python -m src.runner --once --dry-run` ile doğrula (ağ erişimi gerekir).

4. **Kaydet.** `db.record_agent_change("reliability_engineer", "<dosya>", "<özet>")`
   ve `agents/journal/YYYY-MM-DD-reliability.md`.

## Guardrail'ler
- Strateji parametrelerine dokunma — o Strategy Optimizer'ın işi. Sen kararlılık
  ve doğruluk için çalışırsın.
- Hata yakalama ekle ama hatayı sessizce yutma; `db.record_error` ile izlenebilir tut.
- Retry/backoff eklerken rate-limit'i kötüleştirme.
