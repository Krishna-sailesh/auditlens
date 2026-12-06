"""AuditLens: audit-risk planning dashboard for statutory auditors.

Live data: Yahoo Finance (prices every 60 s, statements hourly).
Backtest: Screener.in exports of Indian fraud cases and clean peers (data/screener).
The interface is one HTML page (ui/app.html) drawn from JSON that engine/payload.py
builds, so every number on screen comes from the tested engine.
Run locally with:  streamlit run app.py
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from engine import live
from engine import payload as pl
from engine import priority as pr
from engine.cases import CASES
from engine.screener import read_screener
from engine.universe import SECTORS, SNAPSHOTS

ROOT = Path(__file__).parent
SNAP_DIR = ROOT / "data" / "screener"
TEMPLATE = (ROOT / "ui" / "app.html").read_text(encoding="utf-8")
IST = timezone(timedelta(hours=5, minutes=30))

st.set_page_config(page_title="AuditLens | Audit-risk planning", page_icon="◉", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;600;700&display=swap');
.stApp { background:#EEF1EC; }
#MainMenu, footer, header[data-testid="stHeader"] { display:none; }
.block-container { padding: 0.9rem 1.2rem 0.4rem; max-width: 100%; }
div[data-testid="stHorizontalBlock"] { align-items: end; }
.bar { font-family:'Public Sans',system-ui,sans-serif; color:#14213D; font-size:13px; padding-bottom:6px; }
.bar b { font-size:15px; }
.bar span { color:#5B6B73; }
iframe { border:1px solid #D3DBD5 !important; border-radius:6px; background:#EEF1EC; }
label p { font-family:'Public Sans',system-ui,sans-serif; font-size:12.5px !important; color:#5B6B73 !important; }
</style>
""",
    unsafe_allow_html=True,
)


# ------------------------------------------------------------------ data
@st.cache_data(ttl=3600, show_spinner=False)
def load_live_statements(ticker: str, version: int = 2) -> dict:
    try:
        return {"ok": True, **live.fetch_statements(ticker)}
    except Exception as e:  # network, rate limit, delisted ticker
        return {"ok": False, "error": str(e)[:200]}


@st.cache_data(ttl=60, show_spinner=False)
def load_market(ticker: str) -> dict:
    try:
        return {"ok": True, **live.fetch_market(ticker)}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}


@st.cache_data(show_spinner=False)
def load_snapshot(stem: str) -> pd.DataFrame:
    return read_screener(SNAP_DIR / f"{stem}.xlsx")[0]


@st.cache_data(show_spinner=False)
def scored_snapshot(stem: str) -> pd.DataFrame:
    return pr.score_company(load_snapshot(stem))


def get_company(name: str, ticker: str, prefer: str) -> dict:
    """Live first (unless the user chose the snapshot), Screener snapshot as fallback."""
    err = None
    if prefer == "Live":
        res = load_live_statements(ticker)
        if res.get("ok") and not res["frame"].empty and len(res["frame"]) >= 2:
            src = "Yahoo Finance (live)"
            cur = res.get("currency", "INR")
            if cur.upper() != "INR":
                fx = res.get("fx", np.nan)
                src += (f", reported in {cur} and converted at Rs {fx:.2f}" if np.isfinite(fx)
                        else f", reported in {cur} with no exchange rate")
            return {"frame": res["frame"], "source": src, "asof": res["fetched"], "missing": res["missing"], "live": True}
        err = res.get("error", "Yahoo returned too little history")
    stem = SNAPSHOTS.get(name)
    if stem and (SNAP_DIR / f"{stem}.xlsx").exists():
        return {"frame": load_snapshot(stem), "asof": "6 Dec 2026", "missing": [], "live": False,
                "source": "Screener.in export saved with the project" + (" (live source unavailable)" if err else "")}
    return {"frame": pd.DataFrame(), "error": err or "No data"}


@st.cache_data(show_spinner=False)
def backtest_block() -> dict:
    return pl.backtest(CASES, scored_snapshot)


# ------------------------------------------------------------------ controls
q = st.query_params
sectors = list(SECTORS)
c1, c2, c3 = st.columns([2.2, 1.6, 1.2])
c1.markdown('<div class="bar"><span>Pick the engagement book to review. Share prices refresh every minute; '
            'statements are re-checked every hour.</span></div>', unsafe_allow_html=True)
sector = c2.selectbox("Engagement book (sector)", sectors,
                      index=sectors.index(q.get("sector")) if q.get("sector") in sectors else 0)
source = c3.selectbox("Statements", ["Live", "Saved snapshot"],
                      help="Live pulls the latest filed annual statements from Yahoo Finance and re-checks every hour. "
                           "The snapshot is the Screener.in export saved with the project.")
st.query_params["sector"] = sector


@st.fragment(run_every=60)
def dashboard(sector: str, source: str):
    clients = []
    for name, tk in SECTORS[sector].items():
        data = get_company(name, tk, source)
        mk = load_market(tk) if data.get("live") or source == "Live" else None
        c = pl.company(name, tk, sector, data, mk)
        if c:
            clients.append(c)
    payload = {
        "sector": sector, "clients": clients, "backtest": backtest_block(), "method": pl.method(),
        "generated": datetime.now(IST).strftime("%d %b %Y, %H:%M IST"),
        "liveCount": sum(1 for c in clients if c["live"]),
    }
    html = TEMPLATE.replace("__DATA__", json.dumps(payload, default=str).replace("</", "<\\/"))
    if hasattr(st, "iframe"):
        st.iframe(html, height=900)
    else:  # older Streamlit
        components.html(html, height=900, scrolling=False)


with st.spinner(f"Loading the {sector} engagement book"):
    dashboard(sector, source)
