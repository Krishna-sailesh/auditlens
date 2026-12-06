"""Builds the JSON the AuditLens interface draws from.

Everything the page shows is computed here from the same engine the tests and
the workbook check, so the interface adds layout, never numbers.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import forensics as fz
from . import live
from . import memo as mm
from . import priority as pr

AREAS = list(pr.AREAS)
SHORT = {
    "Revenue": "Revenue",
    "Receivables": "Receivables",
    "Inventory": "Inventory",
    "Fixed assets & capex": "Fixed assets",
    "Expenses & margins": "Expenses",
    "Accruals & cash quality": "Accruals & cash",
    "Other assets & related parties": "Related parties",
    "Borrowings & going concern": "Borrowings",
}
MODELS = [
    ("Beneish M-score", "beneish_M", "Above -1.78 suggests manipulation", "{:.2f}"),
    ("Dechow F-score", "dechow_F", "Above 1.85 substantial, above 2.45 high", "{:.2f}"),
    ("Montier C-score", "montier_C", "0 to 6 warning flags", "{:.0f}"),
    ("Sloan accruals", "sloan", "Above 10% is high", "{:.1%}"),
    ("3-yr cash / EBITDA", "cfo_ebitda_3y", "Below 60% is weak", "{:.0%}"),
    ("Altman Z''", "altman_Z", "Below 4.15 distress, above 5.85 safe", "{:.2f}"),
    ("Interest cover", "interest_cover", "Below 2x is thin", "{:.1f}x"),
]
BENEISH = ["DSRI", "GMI", "AQI", "SGI", "DEPI", "SGAI", "LVGI", "TATA"]


def num(x, nd=2):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(x):
        return None
    return round(x, nd)


def fmt(x, pattern):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "n/a"
    if not math.isfinite(x):
        return "n/a"
    return pattern.format(x)


def benford_values(frame: pd.DataFrame) -> list[float]:
    cols = [c for c in fz.FIELDS if c in frame.columns and c not in ("equity_capital", "shares")]
    v = frame[cols].to_numpy().ravel()
    return [float(a) for a in v if np.isfinite(a) and a != 0]


def market_block(m: dict | None, frame: pd.DataFrame) -> dict | None:
    if not m or not m.get("ok") or not np.isfinite(m.get("price", np.nan)):
        return None
    sig = live.market_signals(m, frame)
    dd, pb = sig.get("drawdown_from_52w_high", np.nan), sig.get("price_to_book", np.nan)
    flags = []
    if np.isfinite(dd) and dd < -0.4:
        flags.append("Share price more than 40% below its 52-week high: a going-concern indicator (SA 570)")
    if np.isfinite(pb) and pb < 1:
        flags.append("Market value below book value: an impairment indicator (Ind AS 36)")
    return {
        "price": num(m["price"]), "change": num(sig.get("day_change"), 4), "mcap": num(m.get("market_cap_cr"), 0),
        "drawdown": num(dd, 4), "pb": num(pb), "vol": num(sig.get("volatility_1y"), 4),
        "fetched": m.get("fetched", ""), "flags": flags, "sig": sig,
    }


def company(name: str, ticker: str, sector: str, data: dict, market: dict | None) -> dict | None:
    frame = data.get("frame")
    if frame is None or frame.empty:
        return None
    s = pr.score_company(frame)
    years = list(s["LAPI"].dropna().index)
    if not years:
        return None
    mk = market_block(market, frame)
    bres = fz.benford(benford_values(frame))
    out_years = {}
    for i, fy in enumerate(years):
        row = s.loc[fy]
        prev = s.loc[years[i - 1]] if i > 0 else None
        memo = mm.planning_memo(name, fy, row, prev, bres, (mk or {}).get("sig") if fy == years[-1] else None)
        out_years[fy] = {
            "lapi": num(row.LAPI, 1), "band": row.band,
            "areas": {a: num(row[f"area::{a}"], 1) for a in AREAS},
            "top": [{"area": a["area"], "score": num(a["score"], 1), "why": a["why"], "do": a["do"], "sa": a["sa"]} for a in memo["areas"]],
            "memo": {"headline": memo["headline"], "engagement": memo["engagement"], "context": memo["context"],
                     "text": mm.memo_text(memo)},
            "models": [{"name": n, "value": fmt(row.get(c), p), "raw": num(row.get(c), 3), "rule": r} for n, c, r, p in MODELS],
            "beneish": {k: num(row.get(f"beneish_{k}"), 3) for k in BENEISH},
        }
    trend = {fy: num(s.loc[fy, "LAPI"], 1) for fy in years}
    bf = None
    if bres.get("n"):
        bf = {"n": bres["n"], "mad": num(bres["mad"], 4), "verdict": bres["verdict"],
              "observed": [num(x, 4) for x in bres.get("observed", [])], "expected": [num(x, 4) for x in bres.get("expected", [])],
              "small": bool(bres.get("small_sample"))}
    if mk:
        mk = {k: v for k, v in mk.items() if k != "sig"}
    return {
        "name": name, "ticker": ticker, "sector": sector, "source": data.get("source", ""), "asof": data.get("asof", ""),
        "live": bool(data.get("live")), "missing": sorted(data.get("missing") or []), "years": years, "trend": trend,
        "byYear": out_years, "market": mk, "benford": bf,
    }


def backtest(cases: list[dict], load) -> dict:
    """load(stem) -> scored frame. Mirrors the Backtest sheet of the workbook."""
    rows = []
    for c in cases:
        a, b = load(c["case"]), load(c["peer"])
        bv = b["LAPI"].dropna()
        pfy = c["fy"] if c["fy"] in bv.index else bv.index[0]
        ra, rb = a.loc[c["fy"]], b.loc[pfy]
        top = pr.top_areas(ra, 3)
        area_score = num(ra[f"area::{c['area']}"], 1) if c["area"] else None
        rank = None
        if c["area"]:
            order = sorted(AREAS, key=lambda x: -(ra[f"area::{x}"] if np.isfinite(ra[f"area::{x}"]) else -1))
            rank = order.index(c["area"]) + 1
        rows.append({
            "case": c["case"], "sector": c["sector"], "fy": c["fy"], "event": c["event"], "what": c["what"],
            "lapi": num(ra.LAPI, 1), "band": ra.band, "top": [[x, num(v, 0)] for x, v in top],
            "area": c["area"], "areaScore": area_score, "areaRank": rank,
            "peer": c["peer"], "peerFy": pfy, "peerLapi": num(rb.LAPI, 1), "peerBand": rb.band, "clean": bool(c.get("clean")),
            "trend": {fy: num(v, 1) for fy, v in a["LAPI"].dropna().items()},
            "peerTrend": {fy: num(v, 1) for fy, v in bv.items()},
        })
    probs = [r for r in rows if not r["clean"]]
    peer_years = []
    by_peer = {}
    for c in cases:
        if c.get("clean"):
            continue
        v = load(c["peer"])["LAPI"].dropna()
        peer_years += list(v.values)
        by_peer[c["peer"]] = int((v >= 45).sum())
    peer_years = np.array(peer_years)
    n_high = int((peer_years >= 45).sum())
    worst = sorted(by_peer.items(), key=lambda kv: -kv[1])[:2]
    return {
        "rows": rows,
        "summary": {
            "high": sum(r["lapi"] >= 45 for r in probs), "n": len(probs),
            "avgCase": num(np.mean([r["lapi"] for r in probs]), 1), "avgPeer": num(np.mean([r["peerLapi"] for r in probs]), 1),
            "peersHigh": sum(r["peerLapi"] >= 45 for r in probs),
            "peerYears": int(len(peer_years)), "peerYearsHighPct": num((peer_years >= 45).mean() * 100, 0),
            "peerYearsVHPct": num((peer_years >= 60).mean() * 100, 0),
            "worst": [w[0] for w in worst], "worstShare": num(sum(w[1] for w in worst) / n_high * 100 if n_high else 0, 0),
        },
    }


def method() -> dict:
    return {
        "params": [{"signal": k, "column": v[0], "points": v[1]} for k, v in pr.PARAMS.items()],
        "areas": [{"area": a, "short": SHORT[a], "signals": v[0], "do": v[1], "sa": mm.STANDARDS[a]} for a, v in pr.AREAS.items()],
        "proxies": [{"item": k, "proxy": v} for k, v in fz.PROXIES.items()],
        "bands": [{"from": lo, "band": b} for lo, b in pr.BANDS],
    }
