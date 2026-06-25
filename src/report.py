"""Rapor üretici — DB'den okuyup izlenebilir çıktılar üretir.

Üç çıktı:
  docs/index.html  -> GitHub Pages web paneli (otomatik yenilenen arayüz)
  docs/data.json   -> ham veri (ileride grafik vb. için)
  docs/REPORT.md   -> Actions iş özetine basılacak markdown tablo

Kullanım: python -m src.report
"""
from __future__ import annotations

import html
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from .core.config import load_settings, DATA_DIR
from .core import db

START_CAP = load_settings().get("starting_capital", 10000.0)
BOTS = ["sniper", "copytrader", "momentum"]
DOCS = Path(__file__).resolve().parents[1] / "docs"


def _collect() -> dict:
    db.init_db()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    bots = []
    total_equity = 0.0
    for name in BOTS:
        snap = db.latest_snapshot(name)
        equity = snap["equity_usd"] if snap else START_CAP
        cash = snap["cash_usd"] if snap else START_CAP
        posval = snap["positions_value"] if snap else 0.0
        openpos = snap["open_positions"] if snap else 0
        stats = db.closed_trade_stats(name)
        total_equity += equity
        bots.append({
            "name": name,
            "cash": round(cash, 2),
            "positions_value": round(posval, 2),
            "equity": round(equity, 2),
            "pnl": round(equity - START_CAP, 2),
            "pnl_pct": round((equity - START_CAP) / START_CAP * 100, 2),
            "open_positions": openpos,
            "closed_trades": stats["trades"],
            "win_rate": round(stats["win_rate"] * 100, 1),
        })

    # son işlemler
    conn = db.get_conn()
    cur = conn.execute(
        "SELECT bot, side, symbol, fill_price, net_usd, realized_pnl, success, ts "
        "FROM trades ORDER BY ts DESC LIMIT 20")
    trades = []
    for r in cur.fetchall():
        trades.append({
            "bot": r["bot"], "side": r["side"], "symbol": r["symbol"],
            "price": r["fill_price"], "net": round(r["net_usd"], 2),
            "realized": round(r["realized_pnl"], 2), "success": bool(r["success"]),
            "time": datetime.fromtimestamp(r["ts"], timezone.utc).strftime("%m-%d %H:%M"),
        })

    # açık pozisyonlar
    positions = []
    for name in BOTS:
        for p in db.load_positions(name):
            positions.append({
                "bot": name, "symbol": p["symbol"], "qty": p["qty"],
                "entry": p["avg_entry_price"], "cost": round(p["cost_basis_usd"], 2),
            })

    return {
        "updated": now,
        "total_equity": round(total_equity, 2),
        "total_pnl": round(total_equity - START_CAP * len(BOTS), 2),
        "start_total": START_CAP * len(BOTS),
        "bots": bots,
        "trades": trades,
        "positions": positions,
    }


def _markdown(d: dict) -> str:
    lines = [f"# 📊 PhantomScan — Durum ({d['updated']})", ""]
    lines.append(f"**Toplam Equity:** ${d['total_equity']:,.0f} / ${d['start_total']:,.0f}  "
                 f"(**{d['total_pnl']:+,.0f}$**)")
    lines += ["", "## Botlar", "",
              "| Bot | Equity | PnL | PnL % | Açık Poz | Kapalı İşlem | Win % |",
              "|---|---|---|---|---|---|---|"]
    for b in d["bots"]:
        lines.append(f"| {b['name']} | ${b['equity']:,.0f} | {b['pnl']:+,.0f}$ | "
                     f"{b['pnl_pct']:+.1f}% | {b['open_positions']} | "
                     f"{b['closed_trades']} | {b['win_rate']:.0f}% |")
    if d["positions"]:
        lines += ["", "## Açık Pozisyonlar", "", "| Bot | Sembol | Maliyet |", "|---|---|---|"]
        for p in d["positions"]:
            lines.append(f"| {p['bot']} | {p['symbol']} | ${p['cost']:,.0f} |")
    if d["trades"]:
        lines += ["", "## Son İşlemler", "",
                  "| Zaman | Bot | Yön | Sembol | Net $ | Realized $ |", "|---|---|---|---|---|---|"]
        for t in d["trades"][:10]:
            ok = "" if t["success"] else " ⚠️"
            lines.append(f"| {t['time']} | {t['bot']} | {t['side']}{ok} | {t['symbol']} | "
                         f"{t['net']:+,.1f} | {t['realized']:+,.1f} |")
    else:
        lines += ["", "_Henüz işlem yok — botlar kaliteli fırsat bekliyor._"]
    return "\n".join(lines)


def _html(d: dict) -> str:
    def color(v):
        return "#22c55e" if v >= 0 else "#ef4444"
    rows = ""
    for b in d["bots"]:
        rows += (f"<tr><td>{b['name']}</td>"
                 f"<td>${b['equity']:,.0f}</td>"
                 f"<td style='color:{color(b['pnl'])}'>{b['pnl']:+,.0f}$</td>"
                 f"<td style='color:{color(b['pnl'])}'>{b['pnl_pct']:+.1f}%</td>"
                 f"<td>{b['open_positions']}</td>"
                 f"<td>{b['closed_trades']}</td>"
                 f"<td>{b['win_rate']:.0f}%</td></tr>")
    trows = ""
    for t in d["trades"]:
        sym = html.escape(str(t["symbol"]))
        ok = "" if t["success"] else " ⚠️"
        trows += (f"<tr><td>{t['time']}</td><td>{t['bot']}</td>"
                  f"<td>{t['side']}{ok}</td><td>{sym}</td>"
                  f"<td style='color:{color(t['net'])}'>{t['net']:+,.1f}</td>"
                  f"<td style='color:{color(t['realized'])}'>{t['realized']:+,.1f}</td></tr>")
    if not trows:
        trows = "<tr><td colspan=6 style='text-align:center;opacity:.6'>Henüz işlem yok</td></tr>"
    prows = ""
    for p in d["positions"]:
        prows += (f"<tr><td>{p['bot']}</td><td>{html.escape(str(p['symbol']))}</td>"
                  f"<td>{p['qty']:.4g}</td><td>${p['cost']:,.0f}</td></tr>")
    if not prows:
        prows = "<tr><td colspan=4 style='text-align:center;opacity:.6'>Açık pozisyon yok</td></tr>"

    tot_color = color(d["total_pnl"])
    return f"""<!doctype html><html lang="tr"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="60">
<title>PhantomScan</title>
<style>
 body{{font-family:system-ui,Segoe UI,Arial;background:#0b1020;color:#e5e7eb;margin:0;padding:16px}}
 h1{{font-size:20px;margin:0 0 4px}} .sub{{opacity:.6;font-size:13px;margin-bottom:16px}}
 .big{{font-size:34px;font-weight:700;color:{tot_color}}}
 table{{width:100%;border-collapse:collapse;margin:12px 0;font-size:14px;background:#111827;border-radius:10px;overflow:hidden}}
 th,td{{padding:9px 12px;text-align:left;border-bottom:1px solid #1f2937}}
 th{{background:#1f2937;font-weight:600}} h2{{font-size:15px;margin:18px 0 6px;opacity:.85}}
 .card{{background:#111827;border-radius:12px;padding:14px 16px;display:inline-block}}
 .paper{{display:inline-block;background:#3b2f00;color:#fde68a;font-size:11px;padding:2px 8px;border-radius:20px;margin-left:8px}}
</style></head><body>
<h1>📊 PhantomScan <span class="paper">PAPER · sahte para</span></h1>
<div class="sub">Son güncelleme: {d['updated']} · sayfa 60 sn'de bir yenilenir</div>
<div class="card">Toplam Equity<br><span class="big">${d['total_equity']:,.0f}</span>
 <span style="font-size:15px;color:{tot_color}"> ({d['total_pnl']:+,.0f}$)</span>
 <span style="opacity:.5;font-size:13px"> / ${d['start_total']:,.0f} başlangıç</span></div>
<h2>Botlar</h2>
<table><tr><th>Bot</th><th>Equity</th><th>PnL</th><th>PnL %</th><th>Açık</th><th>Kapalı</th><th>Win%</th></tr>{rows}</table>
<h2>Açık Pozisyonlar</h2>
<table><tr><th>Bot</th><th>Sembol</th><th>Miktar</th><th>Maliyet</th></tr>{prows}</table>
<h2>Son İşlemler</h2>
<table><tr><th>Zaman</th><th>Bot</th><th>Yön</th><th>Sembol</th><th>Net $</th><th>Realized $</th></tr>{trows}</table>
</body></html>"""


def main() -> None:
    d = _collect()
    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "index.html").write_text(_html(d), encoding="utf-8")
    (DOCS / "data.json").write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    md = _markdown(d)
    (DOCS / "REPORT.md").write_text(md, encoding="utf-8")
    print(md)   # stdout -> Actions iş özetine yönlendirilebilir


if __name__ == "__main__":
    main()
