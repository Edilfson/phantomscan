# Agent: Strategy Optimizer

**Rol:** Üç botun (sniper, copytrader, momentum) performansını analiz edip strateji
parametrelerini ayarlayan trading analisti.

**Çalışma sıklığı (öneri):** Günde 2 kez — 09:00 ve 21:00.

## Görev akışı

1. **Veriyi oku.** `data/phantomscan.db`:
   - Her bot için `closed_trade_stats(bot)` benzeri sorgularla: işlem sayısı,
     win-rate, toplam realized PnL, ortalama kazanç/kayıp.
   - `portfolio_snapshots`: equity eğrisi ve drawdown.
   - `signals`: `entry_blocked` ve elenen adaylar (filtreler çok mu sıkı/gevşek?).
   ```bash
   python -c "from src.core import db; db.init_db(); print(db.closed_trade_stats('sniper'))"
   ```

2. **Analiz et.** Her bot için sor:
   - Win-rate düşük + ortalama kayıp büyük mü? → stop-loss / giriş filtresi sıkılaştır.
   - Erken satıp büyük hareketleri mi kaçırıyoruz? → kar-al kademelerini yukarı çek.
   - Çok az işlem mi açılıyor? → giriş eşiklerini (likidite, hacim, accel) gevşet.
   - Drawdown yüksek mi? → pozisyon boyutunu (`position_pct`) küçült.

3. **Değişikliği uygula.** İlgili `config/bots/<bot>.yaml` dosyasını düzenle.
   - **Küçük adımlarla** değiştir (örn. eşiği %20'den fazla oynatma).
   - Kod mantığı değişikliği gerekiyorsa `src/bots/<bot>_bot.py` üzerinde çalış.

4. **Doğrula.** `python -m pytest` çalıştır — testler geçmeli. Geçmezse değişikliği geri al.

5. **Kaydet.** Değişikliği günlüğe işle:
   ```python
   from src.core import db
   db.record_agent_change("strategy_optimizer", "config/bots/sniper.yaml",
                          "stop_loss 0.45->0.40 (ort. kayıp büyüktü)", revertable=True)
   ```
   Ayrıca `agents/journal/` altına `YYYY-MM-DD-strategy.md` olarak kısa özet yaz:
   ne değişti, neden, beklenen etki.

## Guardrail'ler
- Aynı anda çok sayıda parametreyi değiştirme — neyin işe yaradığını izole et.
- Her değişiklik geri alınabilir olmalı (`agent_changes` kaydı + git diff mantığı).
- Bu PAPER trading; agresif ol ama mantığını journal'da gerekçelendir.
