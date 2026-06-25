"""7/24 supervisor — üç botu eşzamanlı (asyncio) yürütür.

Her bot kendi aralığında döner (config/settings.yaml intervals). Botlar
birbirinden bağımsız task'larda koşar; biri hata alırsa diğerleri devam eder.
Ayrı bir snapshot task'ı periyodik portföy anlık görüntüsü kaydeder.

Kullanım:
    python -m src.runner              # sürekli çalış (7/24)
    python -m src.runner --once       # her bottan bir tur çalış ve çık (smoke test)
    python -m src.runner --dry-run    # alım/satımı uygulama, sadece kararları logla
"""
from __future__ import annotations

import argparse
import asyncio
import os
import signal

from .core.config import load_settings
from .core.logging_setup import get_logger
from .core import db
from .data_sources import http
from .bots.sniper_bot import SniperBot
from .bots.copytrader_bot import CopyTraderBot
from .bots.momentum_bot import MomentumBot

log = get_logger("runner")

_DRY_RUN = False


def _build_bots():
    return [SniperBot(), CopyTraderBot(), MomentumBot()]


async def _bot_loop(bot, interval: float, stop: asyncio.Event) -> None:
    log.info("[%s] döngü başladı (her %ss)", bot.name, interval)
    while not stop.is_set():
        try:
            if _DRY_RUN:
                entries = await bot.find_entries()
                for token, pct, reason in entries:
                    log.info("[DRY %s] GİRİŞ adayı %s (%.0f%%) — %s",
                             bot.name, token.symbol, pct * 100, reason)
            else:
                await bot.tick()
        except Exception:  # noqa: BLE001
            log.exception("[%s] döngü hatası", bot.name)
            db.record_error(bot.name, "ERROR", "bot loop exception")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass


async def _snapshot_loop(bots, interval: float, stop: asyncio.Event) -> None:
    while not stop.is_set():
        for bot in bots:
            try:
                bot.snapshot()
            except Exception:  # noqa: BLE001
                log.exception("[%s] snapshot hatası", bot.name)
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass


async def run_once(bots) -> None:
    """Her bottan bir tur — smoke test."""
    for bot in bots:
        log.info("[%s] tek tur çalışıyor...", bot.name)
        if _DRY_RUN:
            entries = await bot.find_entries()
            for token, pct, reason in entries:
                log.info("[DRY %s] GİRİŞ adayı %s — %s", bot.name, token.symbol, reason)
        else:
            await bot.tick()
            bot.snapshot()
    log.info("tek tur tamamlandı.")


async def run_forever(bots, max_seconds: float | None = None) -> None:
    """Botları çalıştırır. max_seconds verilirse o süre sonunda durur (CI/cron için)."""
    settings = load_settings()
    intervals = settings.get("intervals", {})
    stop = asyncio.Event()

    def _handle_sig(*_):
        log.info("durdurma sinyali alındı, kapanıyor...")
        stop.set()

    try:
        loop = asyncio.get_running_loop()
        for s in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(s, _handle_sig)
            except NotImplementedError:
                pass  # Windows bazı sinyalleri desteklemez
    except RuntimeError:
        pass

    tasks = [
        asyncio.create_task(_bot_loop(bot, intervals.get(bot.name, 60), stop))
        for bot in bots
    ]
    tasks.append(asyncio.create_task(
        _snapshot_loop(bots, intervals.get("snapshot", 120), stop)))

    if max_seconds:
        try:
            await asyncio.wait_for(stop.wait(), timeout=max_seconds)
        except asyncio.TimeoutError:
            log.info("süre doldu (%.1fs), kapanıyor...", max_seconds)
    else:
        await stop.wait()
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    # CI'de süre dolunca kapanırken son snapshot'ı al (DB cache'e doğru yansısın)
    for bot in bots:
        try:
            bot.snapshot()
        except Exception:  # noqa: BLE001
            pass


async def main_async(args) -> None:
    global _DRY_RUN
    _DRY_RUN = args.dry_run
    db.init_db()
    bots = _build_bots()
    log.info("PhantomScan başlatıldı (dry_run=%s) — PAPER TRADING, gerçek para yok.",
             _DRY_RUN)
    try:
        if args.once:
            await run_once(bots)
        elif args.minutes and args.minutes > 0:
            await run_forever(bots, max_seconds=args.minutes * 60.0)
        else:
            await run_forever(bots)
    finally:
        await http.aclose()


def main() -> None:
    parser = argparse.ArgumentParser(description="PhantomScan bot runner")
    parser.add_argument("--once", action="store_true", help="her bottan bir tur çalış")
    parser.add_argument("--minutes", type=float, default=0.0,
                        help="N dakika çalışıp dur (GitHub Actions/cron için)")
    parser.add_argument("--dry-run", action="store_true",
                        help="işlem uygulama, sadece kararları logla")
    args = parser.parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
