"""AuditLens: audit-risk planning dashboard for statutory auditors.

Live data: Yahoo Finance (prices every 60 s, statements hourly).
Backtest: Screener.in exports of Indian fraud cases and clean peers (data/screener).
Run locally with:  streamlit run app.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from engine import forensics as fz
from engine import live
from engine import memo as mm
from engine import priority as pr
from engine.cases import CASES
from engine.screener import read_screener
from engine.universe import SECTORS, SNAPSHOTS

ROOT = Path(__file__).parent
SNAP_DIR = ROOT / "data" / "screener"
AREA_ORDER = list(pr.AREAS)

# ---- design tokens: the audit working paper ---------------------------------
PAPER = "#F2F5F3"     # ledger-paper green-grey
SHEET = "#FFFFFF"     # the working paper itself
INK = "#14213D"       # navy ink
MUTED = "#5B6B73"     # pencil grey
RULE = "#D5DED9"      # ledger rule
GREEN = "#2F6B57"     # ledger green: clean
AMBER = "#B7811C"     # query
ORANGE = "#C9581E"    # exception
RED = "#A8231C"       # red pencil: alarm
BAND_COLOUR = {"Low": GREEN, "Elevated": AMBER, "High": ORANGE, "Very high": RED, "n/a": "#9AA5AB"}
BAND_TINT = {"Low": "#E3EEE8", "Elevated": "#F6ECD6", "High": "#F7E1D5", "Very high": "#F3D9D6", "n/a": "#ECEFEE"}
HEAT = [[0, "#DCEBE3"], [0.3, "#F3E7C9"], [0.45, "#F0CDB0"], [0.6, "#E39B78"], [1, RED]]
FONT = "Public Sans, system-ui, sans-serif"
SERIF = "Source Serif 4, Georgia, serif"
NOBAR = {"displayModeBar": False}

st.set_page_config(page_title="AuditLens | Audit-risk planning", page_icon="◉", layout="wide")
st.markdown(
    f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&family=Source+Serif+4:opsz,wght@8..60,500;8..60,600;8..60,700&display=swap');
html, body, [class*="css"], .stMarkdown, label, input, button, textarea {{ font-family: {FONT}; }}
.stApp {{ background: {PAPER}; color: {INK}; }}
#MainMenu, footer {{ visibility: hidden; }}
.block-container {{ padding-top: 2rem; padding-bottom: 3rem; max-width: 1320px; }}
h1, h2, h3, h4 {{ font-family: {SERIF} !important; color: {INK}; letter-spacing: -0.01em; }}
p, li {{ line-height: 1.55; }}
[data-testid="stMetricValue"] {{ font-family: {SERIF}; font-size: 1.7rem; color: {INK}; font-variant-numeric: tabular-nums; }}
[data-testid="stMetricLabel"] p {{ color: {MUTED}; font-size: 0.85rem; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 6px; border-bottom: 1px solid {RULE}; }}
.stTabs [data-baseweb="tab"] {{ padding: 8px 14px; font-weight: 600; color: {MUTED}; }}
.stTabs [aria-selected="true"] {{ color: {INK}; }}

.masthead {{ display:flex; align-items:baseline; gap:18px; flex-wrap:wrap; margin-bottom: 6px; }}
.masthead .name {{ font-family:{SERIF}; font-weight:700; font-size:2rem; color:{INK}; }}
.masthead .tag {{ color:{MUTED}; font-size:1rem; }}

.file {{ background:{SHEET}; border:1px solid {RULE}; border-radius:6px; padding:26px 30px 20px; margin: 12px 0 18px; }}
.file-top {{ display:grid; grid-template-columns: 1fr auto; gap: 28px; align-items:start; }}
.file .co {{ font-family:{SERIF}; font-size:2.3rem; font-weight:600; line-height:1.1; color:{INK}; margin:0; }}
.file .meta {{ color:{MUTED}; font-size:0.9rem; margin-top:6px; max-width:80ch; }}
.file .resp {{ margin-top:14px; max-width:62ch; font-size:1.02rem; }}
.score {{ text-align:right; min-width:170px; }}
.score .n {{ font-family:{SERIF}; font-size:4.4rem; font-weight:700; line-height:0.95; font-variant-numeric: tabular-nums; }}
.score .of {{ color:{MUTED}; font-size:0.88rem; }}
.score .band {{ display:inline-block; margin-top:8px; padding:3px 12px; border-radius:3px; font-weight:700; font-size:0.9rem; color:#fff; }}
.score .delta {{ color:{MUTED}; font-size:0.85rem; margin-top:6px; }}

.ledger {{ display:grid; grid-template-columns: repeat(8, minmax(0,1fr)); margin-top:22px; border-top:2px solid {INK};
           border-bottom:1px solid {RULE}; }}
.ledger .cell {{ padding:10px 10px 12px; border-right:1px solid {RULE}; position:relative; min-height:96px; }}
.ledger .cell:last-child {{ border-right:none; }}
.ledger .a {{ font-size:0.8rem; color:{INK}; opacity:0.8; line-height:1.25; min-height:2.5em; padding-right:34px; }}
.ledger .v {{ font-family:{SERIF}; font-size:1.7rem; font-weight:600; margin-top:6px; font-variant-numeric: tabular-nums; }}
.ledger .tick {{ position:absolute; top:7px; right:8px; color:{RED}; font-weight:700; font-size:0.95rem; }}
.ledger-note {{ color:{MUTED}; font-size:0.82rem; margin-top:8px; }}

.reason {{ border-left:3px solid {RED}; background:{SHEET}; padding:12px 16px; margin-bottom:12px; border-radius:0 4px 4px 0; }}
.reason b {{ font-family:{SERIF}; font-size:1.08rem; }}
.reason .s {{ color:{MUTED}; font-size:0.86rem; }}
.reason ul {{ margin:6px 0 0 0; padding-left:18px; }}
.reason li {{ margin:2px 0; padding-left:2px; }}

.memo {{ background:{SHEET}; border:1px solid {RULE}; border-radius:6px; padding:28px 34px; max-width: 900px; }}
.memo h3 {{ margin-top:0; }}
.memo .area {{ border-top:1px solid {RULE}; padding-top:14px; margin-top:16px; }}
.memo .area h4 {{ margin:0 0 6px 0; }}
.memo .k {{ color:{MUTED}; font-size:0.85rem; }}

.note {{ color:{MUTED}; font-size:0.88rem; max-width: 95ch; }}
.flag {{ color:{RED}; font-weight:600; }}
.stat {{ background:{SHEET}; border:1px solid {RULE}; border-radius:6px; padding:16px 18px; height:100%; }}
.stat .n {{ font-family:{SERIF}; font-size:2.3rem; font-weight:700; line-height:1; }}
.stat .l {{ color:{MUTED}; font-size:0.88rem; margin-top:6px; }}
@media (max-width: 900px) {{
  .ledger {{ grid-template-columns: repeat(4, minmax(0,1fr)); }}
  .file-top {{ grid-template-columns: 1fr; }}
  .score {{ text-align:left; }}
}}
</style>
""",
    unsafe_allow_html=True,
)


def style_fig(fig: go.Figure, height: int) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=30, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor=SHEET,
        font=dict(family=FONT, color=INK, size=13), legend=dict(orientation="h", y=1.1, x=0),
    )
    fig.update_xaxes(gridcolor=RULE, zerolinecolor=RULE, linecolor=RULE)
    fig.update_yaxes(gridcolor=RULE, zerolinecolor=RULE, linecolor=RULE)
    return fig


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
def load_snapshot(stem: str) -> tuple[pd.DataFrame, dict]:
    return read_screener(SNAP_DIR / f"{stem}.xlsx")


@st.cache_data(show_spinner=False)
def scored(frame: pd.DataFrame) -> pd.DataFrame:
    return pr.score_company(frame)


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
                src += (f", reported in {cur} and converted at Rs {fx:.2f} per {cur}" if np.isfinite(fx)
                        else f", reported in {cur} with no exchange rate, so amounts are not in rupees")
            return {"frame": res["frame"], "source": src, "asof": res["fetched"], "missing": res["missing"], "live": True}
        err = res.get("error", "Yahoo returned too little history")
    stem = SNAPSHOTS.get(name)
    if stem and (SNAP_DIR / f"{stem}.xlsx").exists():
        f, _ = load_snapshot(stem)
        return {"frame": f, "source": "the Screener.in export saved with the project", "asof": "6 Dec 2026",
                "missing": [], "live": False, "fallback_reason": err}
    return {"frame": pd.DataFrame(), "error": err or "No data"}


def benford_values(frame: pd.DataFrame) -> list[float]:
    cols = [c for c in fz.FIELDS if c in frame.columns and c not in ("equity_capital", "shares")]
    v = frame[cols].to_numpy().ravel()
    return [x for x in v if np.isfinite(x) and abs(x) >= 1]


# ------------------------------------------------------------------ html blocks
def ledger_html(row: pd.Series) -> str:
    tops = [a for a, _ in pr.top_areas(row, 3)]
    cells = []
    for a in AREA_ORDER:
        v = row.get(f"area::{a}", np.nan)
        b = pr.band(v)
        val = f"{v:.0f}" if np.isfinite(v) else "n/a"
        tick = '<span class="tick" title="Test first">✓</span>' if a in tops else ""
        cells.append(f'<div class="cell" style="background:{BAND_TINT[b]}">{tick}<div class="a">{a}</div>'
                     f'<div class="v" style="color:{BAND_COLOUR[b]}">{val}</div></div>')
    return '<div class="ledger">' + "".join(cells) + "</div>"


def file_html(company: str, sector: str, fy: str, row: pd.Series, prev, source: str, asof: str) -> str:
    b = row.band
    delta = (f"{row.LAPI - prev.LAPI:+.0f} on the prior year" if prev is not None and np.isfinite(prev.LAPI)
             else "First scored year")
    return f"""
<div class="file">
  <div class="file-top">
    <div>
      <p class="co">{company}</p>
      <div class="meta">{sector}. Accounts for the year ended {fy}, from {source}, as of {asof}. Amounts in Rs crore.</div>
      <div class="resp">{mm.ENGAGEMENT[b]}</div>
    </div>
    <div class="score">
      <div class="n" style="color:{BAND_COLOUR[b]}">{row.LAPI:.0f}</div>
      <div class="of">audit risk out of 100</div>
      <div class="band" style="background:{BAND_COLOUR[b]}">{b}</div>
      <div class="delta">{delta}</div>
    </div>
  </div>
  {ledger_html(row)}
  <div class="ledger-note">Each account area is scored from 0 (clean) to 100 (alarm). Red ticks mark the three areas to test first.</div>
</div>"""


# ------------------------------------------------------------------ charts
def area_bar(row: pd.Series) -> go.Figure:
    vals = [row.get(f"area::{a}", np.nan) for a in AREA_ORDER]
    cols = [BAND_COLOUR[pr.band(v)] if np.isfinite(v) else "#C7CFCB" for v in vals]
    fig = go.Figure(go.Bar(x=vals, y=AREA_ORDER, orientation="h", marker_color=cols, marker_line_width=0,
                           text=[f"{v:.0f}" if np.isfinite(v) else "n/a" for v in vals], textposition="outside"))
    for cut in (30, 45, 60):
        fig.add_vline(x=cut, line_dash="dot", line_color="#9AA5AB", line_width=1)
    fig.update_layout(xaxis=dict(range=[0, 108], title="Risk score"), yaxis=dict(autorange="reversed"), bargap=0.35)
    return style_fig(fig, 360)


def heatmap(s: pd.DataFrame) -> go.Figure:
    z = s[[f"area::{a}" for a in AREA_ORDER]].T
    fig = go.Figure(go.Heatmap(
        z=z.values, x=list(s.index), y=AREA_ORDER, zmin=0, zmax=100, colorscale=HEAT, xgap=2, ygap=2,
        text=[[f"{v:.0f}" if np.isfinite(v) else "" for v in r] for r in z.values],
        texttemplate="%{text}", hovertemplate="%{y}<br>Year ended %{x}: %{z:.0f}<extra></extra>",
        colorbar=dict(title="Risk", thickness=10, outlinewidth=0)))
    fig.update_layout(yaxis=dict(autorange="reversed"))
    fig = style_fig(fig, 360)
    fig.update_layout(plot_bgcolor=PAPER)
    return fig


def lapi_trend(s: pd.DataFrame, title: str = "", event_fy: str | None = None) -> go.Figure:
    fig = go.Figure()
    for y0, y1, b in [(0, 30, "Low"), (30, 45, "Elevated"), (45, 60, "High"), (60, 100, "Very high")]:
        fig.add_hrect(y0=y0, y1=y1, fillcolor=BAND_TINT[b], opacity=0.8, line_width=0, layer="below")
    fig.add_trace(go.Scatter(x=list(s.index), y=s["LAPI"], mode="lines+markers", name="Audit risk",
                             line=dict(width=2.5, color=INK), marker=dict(size=7, color=INK)))
    if event_fy and event_fy in s.index:
        fig.add_vline(x=event_fy, line_color=RED, line_dash="dash", line_width=1.5)
        fig.add_annotation(x=event_fy, y=95, text="last accounts before the event", showarrow=False,
                           font=dict(color=RED, size=11), xanchor="left", xshift=4)
    fig.update_layout(title=dict(text=title, font=dict(family=SERIF, size=17)), yaxis=dict(range=[0, 100], title="Audit risk"),
                      showlegend=False)
    return style_fig(fig, 300)


def benford_chart(res: dict) -> go.Figure:
    d = list(range(1, 10))
    fig = go.Figure()
    fig.add_trace(go.Bar(x=d, y=res["observed"], name="Reported figures", marker_color=INK, marker_line_width=0))
    fig.add_trace(go.Scatter(x=d, y=res["expected"], name="Benford's law", mode="lines+markers", line=dict(color=RED, width=2)))
    fig.update_layout(xaxis=dict(title="First digit", dtick=1), yaxis=dict(title="Share", tickformat=".0%"))
    return style_fig(fig, 300)


# ------------------------------------------------------------------ live market strip
@st.fragment(run_every=60)
def market_strip(ticker: str, frame: pd.DataFrame):
    m = load_market(ticker)
    if not m.get("ok") or not np.isfinite(m.get("price", np.nan)):
        st.markdown('<div class="note">Live market data is unavailable right now. Scores from the statements are unaffected.</div>',
                    unsafe_allow_html=True)
        return
    sig = live.market_signals(m, frame)
    c = st.columns(5)
    chg = sig.get("day_change", np.nan)
    c[0].metric("Share price (Rs)", f"{m['price']:,.2f}", f"{chg*100:+.2f}% today" if np.isfinite(chg) else None)
    c[1].metric("Market value (Rs crore)", f"{m['market_cap_cr']:,.0f}")
    dd = sig.get("drawdown_from_52w_high", np.nan)
    c[2].metric("Below 52-week high", f"{abs(dd)*100:.0f}%" if np.isfinite(dd) else "n/a")
    pb = sig.get("price_to_book", np.nan)
    c[3].metric("Price to book", f"{pb:.2f}x" if np.isfinite(pb) else "n/a")
    vol = sig.get("volatility_1y", np.nan)
    c[4].metric("One-year volatility", f"{vol*100:.0f}%" if np.isfinite(vol) else "n/a")
    flags = []
    if np.isfinite(dd) and dd < -0.4:
        flags.append("the share price is more than 40% below its 52-week high, a going-concern indicator (SA 570)")
    if np.isfinite(pb) and pb < 1:
        flags.append("market value is below book value, an impairment indicator (Ind AS 36)")
    text = ('<span class="flag">Market flag: ' + "; ".join(flags) + ".</span> " if flags else "No market stress signals. ")
    st.markdown(f'<div class="note">{text}Prices refresh every 60 seconds; last updated {m["fetched"]}.</div>',
                unsafe_allow_html=True)
    st.session_state["market_sig"] = sig


# ------------------------------------------------------------------ masthead and navigation
st.markdown('<div class="masthead"><span class="name">AuditLens</span>'
            '<span class="tag">Audit-risk planning for statutory auditors: which client, which account, which procedure.</span></div>',
            unsafe_allow_html=True)

PAGES = ["Client file", "Sector portfolio", "Fraud-case backtest", "Method"]
if hasattr(st, "segmented_control"):
    page = st.segmented_control("View", PAGES, default=PAGES[0], label_visibility="collapsed") or PAGES[0]
else:
    page = st.radio("View", PAGES, horizontal=True, label_visibility="collapsed")

# ================================================================== CLIENT FILE
if page == "Client file":
    c1, c2, c3 = st.columns([1.2, 1.2, 0.8])
    sector = c1.selectbox("Sector", list(SECTORS))
    company = c2.selectbox("Client", list(SECTORS[sector]))
    source = c3.selectbox("Statements", ["Live", "Saved snapshot"],
                          help="Live pulls the latest filed annual statements from Yahoo Finance and re-checks every hour. "
                               "The snapshot is the Screener.in export saved with the project.")
    ticker = SECTORS[sector][company]

    with st.spinner(f"Loading {company}"):
        data = get_company(company, ticker, source)
    if data.get("frame") is None or data["frame"].empty:
        st.error(f"No statements could be loaded for {company} ({ticker}). Try the saved snapshot or another client.")
        st.stop()
    frame = data["frame"]
    s = scored(frame)
    valid = s["LAPI"].dropna()
    if valid.empty:
        st.warning("This company has too few years of statements to score.")
        st.stop()

    fy = st.select_slider("Year ended", options=list(valid.index), value=valid.index[-1])
    row = s.loc[fy]
    i = list(valid.index).index(fy)
    prev = s.loc[valid.index[i - 1]] if i > 0 else None
    src = data["source"] + (" because the live source was unavailable" if data.get("fallback_reason") else "")

    st.markdown(file_html(company, sector, fy, row, prev, src, data["asof"]), unsafe_allow_html=True)
    market_strip(ticker, frame)
    st.write("")

    t1, t2, t3, t4 = st.tabs(["Why these areas", "Trend", "Forensic models", "Planning memo"])

    with t1:
        a, b = st.columns([1.1, 1])
        with a:
            for area, v in pr.top_areas(row, 3):
                why = mm.drivers(row, area) or ["Several moderate signals; none above 50 on its own."]
                items = "".join(f"<li>{w}</li>" for w in why)
                st.markdown(f'<div class="reason"><b>{area}</b> <span class="s">{v:.0f} of 100</span><ul>{items}</ul>'
                            f'<div class="s" style="margin-top:8px">{pr.AREAS[area][1]}</div></div>', unsafe_allow_html=True)
        b.plotly_chart(area_bar(row), width="stretch", config=NOBAR)

    with t2:
        st.plotly_chart(lapi_trend(s.loc[valid.index]), width="stretch", config=NOBAR)
        st.markdown("#### Account areas by year")
        st.plotly_chart(heatmap(s.loc[valid.index]), width="stretch", config=NOBAR)

    with t3:
        show = {
            "Beneish M-score (above -1.78 suggests manipulation)": "beneish_M",
            "Dechow F-score (above 1.85 substantial, above 2.45 high)": "dechow_F",
            "Montier C-score (0 to 6, higher is worse)": "montier_C",
            "Sloan accruals (above 10% high)": "sloan",
            "Three-year operating cash / EBITDA (below 60% weak)": "cfo_ebitda_3y",
            "Altman Z'' for emerging markets (below 4.15 distress)": "altman_Z",
            "Interest cover (times)": "interest_cover",
        }
        tbl = pd.DataFrame({k: s.loc[valid.index, v] for k, v in show.items()}).T
        st.dataframe(tbl.style.format("{:.2f}", na_rep="n/a"), width="stretch")
        st.markdown("#### Beneish indices")
        bcols = ["beneish_DSRI", "beneish_GMI", "beneish_AQI", "beneish_SGI", "beneish_DEPI", "beneish_SGAI", "beneish_LVGI", "beneish_TATA"]
        st.dataframe(s.loc[valid.index, bcols].rename(columns=lambda c: c.split("_")[1]).T.style.format("{:.3f}", na_rep="n/a"),
                     width="stretch")
        bres = fz.benford(benford_values(frame))
        if bres.get("n"):
            st.markdown("#### Benford's first-digit test")
            c1, c2 = st.columns([1.4, 1])
            c1.plotly_chart(benford_chart(bres), width="stretch", config=NOBAR)
            c2.markdown(f"{bres['n']} reported figures. Mean absolute deviation **{bres['mad']:.4f}**, which Nigrini's bands "
                        f"read as *{bres['verdict'].lower()}*. KS statistic {bres['ks']:.3f} against a critical value of {bres['ks_crit']:.3f}.")
            if bres["small_sample"]:
                c2.markdown('<div class="note">Published statements give fewer than 300 figures, so treat this as indicative. '
                            "On an engagement, run the test on the general ledger.</div>", unsafe_allow_html=True)
        with st.expander("Statement data as loaded (Rs crore)"):
            st.dataframe(frame.T.style.format("{:,.1f}", na_rep="n/a"), width="stretch")
        if data.get("missing"):
            st.markdown('<div class="note">Not supplied by the data source, so scores that need them show n/a: '
                        + ", ".join(sorted(data["missing"])) + ".</div>", unsafe_allow_html=True)

    with t4:
        memo = mm.planning_memo(company, fy, row, prev, fz.benford(benford_values(frame)), st.session_state.get("market_sig"))
        parts = [f"<h3>{memo['headline']}</h3><p><b>Engagement response.</b> {memo['engagement']}</p>"]
        for a in memo["areas"]:
            items = "".join(f"<li>{w}</li>" for w in a["why"])
            parts.append(f'<div class="area"><h4>{a["area"]}: {a["score"]:.0f} of 100</h4><ul>{items}</ul>'
                         f'<p><span class="k">Procedures</span><br>{a["do"]}</p><p><span class="k">Standards</span><br>{a["sa"]}</p></div>')
        if memo["context"]:
            parts.append('<div class="area"><h4>Other observations</h4><ul>' + "".join(f"<li>{c}</li>" for c in memo["context"]) + "</ul></div>")
        parts.append('<p class="note" style="margin-top:18px">Every sentence is generated from the figures on this page. '
                     "The audit judgement stays with the engagement partner.</p>")
        st.markdown('<div class="memo">' + "".join(parts) + "</div>", unsafe_allow_html=True)
        st.write("")
        st.download_button("Download memo", mm.memo_text(memo), file_name=f"AuditLens_memo_{company}_{fy}.txt")

# ================================================================== SECTOR PORTFOLIO
elif page == "Sector portfolio":
    sector = st.selectbox("Sector", list(SECTORS))
    st.markdown('<div class="note">The latest scored year for every client in the sector, highest risk first, so a partner can see '
                "which engagement needs attention.</div>", unsafe_allow_html=True)
    rows = []
    names = list(SECTORS[sector].items())
    prog = st.progress(0.0)
    for i, (name, tk) in enumerate(names):
        d = get_company(name, tk, "Live")
        prog.progress((i + 1) / len(names))
        if d.get("frame") is None or d["frame"].empty:
            rows.append({"Client": name, "Year": "n/a", "Audit risk": np.nan, "Band": "n/a", "Test first": "", "Source": "not available"})
            continue
        sc = scored(d["frame"])
        v = sc["LAPI"].dropna()
        if v.empty:
            continue
        r = sc.loc[v.index[-1]]
        top = pr.top_areas(r, 1)
        rows.append({"Client": name, "Year": v.index[-1], "Audit risk": r.LAPI, "Band": r.band,
                     "Test first": top[0][0] if top else "", **{a: r[f"area::{a}"] for a in AREA_ORDER},
                     "Source": "live" if d.get("live") else "snapshot"})
    prog.empty()
    df = pd.DataFrame(rows).sort_values("Audit risk", ascending=False)
    if not df.empty:
        z = df.set_index("Client")[[a for a in AREA_ORDER if a in df]]
        fig = go.Figure(go.Heatmap(z=z.values, x=list(z.columns), y=list(z.index), zmin=0, zmax=100, colorscale=HEAT,
                                   xgap=2, ygap=2, texttemplate="%{z:.0f}", colorbar=dict(thickness=10, outlinewidth=0)))
        fig = style_fig(fig, 140 + 48 * len(z))
        fig.update_layout(plot_bgcolor=PAPER, yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig, width="stretch", config=NOBAR)
        st.dataframe(df[["Client", "Year", "Audit risk", "Band", "Test first", "Source"]].style.format({"Audit risk": "{:.0f}"}, na_rep="n/a"),
                     width="stretch", hide_index=True)

# ================================================================== BACKTEST
elif page == "Fraud-case backtest":
    st.markdown("## Would AuditLens have pointed the auditor to these companies in time?")
    st.markdown('<div class="note">Each case is scored on the latest financial year that had ended before the problem became public, '
                "next to a clean company from the same sector in the same year (or its first scored year where its history starts later). "
                "Data from Screener.in exports saved with the project.</div>", unsafe_allow_html=True)
    rows, detail = [], {}
    for c in CASES:
        a = scored(load_snapshot(c["case"])[0])
        b = scored(load_snapshot(c["peer"])[0])
        bv = b["LAPI"].dropna()
        pfy = c["fy"] if c["fy"] in bv.index else bv.index[0]
        ra, rb = a.loc[c["fy"]], b.loc[pfy]
        top = [x for x, _ in pr.top_areas(ra, 3)]
        rows.append({"Case": c["case"], "Sector": c["sector"], "Year ended": c["fy"], "What happened": c["what"],
                     "Audit risk": ra.LAPI, "Band": ra.band, "Areas to test first": ", ".join(top),
                     "Problem area among them": ("Yes" if c["area"] in top else "No") if c["area"] else "n/a",
                     "Peer": c["peer"], "Peer year": pfy, "Peer audit risk": rb.LAPI, "Peer band": rb.band,
                     "clean": bool(c.get("clean"))})
        detail[c["case"]] = (a, b, c)
    df = pd.DataFrame(rows)
    fraud = df[~df["clean"]]
    inf = df[df["clean"]].iloc[0]
    st.write("")
    k = st.columns(4)
    stats = [
        (f"{(fraud['Audit risk'] >= 45).sum()} of {len(fraud)}", "problem cases scored High or worse"),
        (f"{fraud['Audit risk'].mean():.0f}", "average audit risk of the problem cases"),
        (f"{fraud['Peer audit risk'].mean():.0f}", "average audit risk of their clean peers"),
        (f"{inf['Audit risk']:.0f}", f"Infosys 2019, cleared after a whistleblower complaint: {inf['Band'].lower()}, not flagged"),
    ]
    for col, (n, l) in zip(k, stats):
        col.markdown(f'<div class="stat"><div class="n">{n}</div><div class="l">{l}</div></div>', unsafe_allow_html=True)
    st.write("")
    fig = go.Figure()
    fig.add_trace(go.Bar(x=df.Case, y=df["Audit risk"], name="Case company", marker_color=RED, marker_line_width=0))
    fig.add_trace(go.Bar(x=df.Case, y=df["Peer audit risk"], name="Clean sector peer", marker_color=GREEN, marker_line_width=0))
    fig.add_hline(y=45, line_dash="dot", line_color=MUTED, annotation_text="High", annotation_position="top left")
    fig.update_layout(barmode="group", yaxis=dict(range=[0, 100], title="Audit risk"), bargap=0.3)
    st.plotly_chart(style_fig(fig, 340), width="stretch", config=NOBAR)
    st.dataframe(df.drop(columns=["clean"]).style.format({"Audit risk": "{:.0f}", "Peer audit risk": "{:.0f}"}),
                 width="stretch", hide_index=True)

    peers = pd.concat([scored(load_snapshot(c["peer"])[0])["LAPI"] for c in CASES if not c.get("clean")]).dropna()
    by_peer = {c["peer"]: scored(load_snapshot(c["peer"])[0])["LAPI"].dropna() for c in CASES if not c.get("clean")}
    worst = sorted(by_peer.items(), key=lambda kv: -(kv[1] >= 45).sum())[:2]
    n_high = int((peers >= 45).sum())
    share = sum(int((v >= 45).sum()) for _, v in worst) / n_high if n_high else 0
    st.markdown("#### False alarms")
    st.markdown(f"Across all {len(peers)} peer company-years, {(peers >= 45).mean()*100:.0f}% reach High or worse and "
                f"{(peers >= 60).mean()*100:.0f}% Very high. {worst[0][0]} and {worst[1][0]} account for {share*100:.0f}% of those: "
                "fast-growing companies whose inventory, receivables or acquisitions rise quickly. For an auditor that is a reason to "
                "test those accounts, not evidence of fraud, so read the score as a planning signal rather than a verdict.")
    st.markdown("#### Case detail")
    pick = st.selectbox("Case", list(detail))
    a, b, c = detail[pick]
    l, r = st.columns(2)
    l.plotly_chart(lapi_trend(a.dropna(subset=["LAPI"]), pick, c["fy"]), width="stretch", config=NOBAR)
    r.plotly_chart(lapi_trend(b.dropna(subset=["LAPI"]), f"{c['peer']}, clean peer", c["fy"]), width="stretch", config=NOBAR)
    st.plotly_chart(heatmap(a.dropna(subset=["LAPI"])), width="stretch", config=NOBAR)
    hits = df[df["Problem area among them"] != "n/a"]
    st.markdown(f'<div class="note">Limits: seven cases, chosen knowing the outcome, and the band cut-offs were set on this same sample. '
                f"The overall score separates cases from peers better than it locates the problem account: the account where the problem lay "
                f"is among the top three areas in {(hits['Problem area among them'] == 'Yes').sum()} of {len(hits)} cases. "
                "Read it as evidence for a planning signal, not as a measured accuracy rate.</div>", unsafe_allow_html=True)

# ================================================================== METHOD
else:
    st.markdown("## How the audit-risk score works")
    st.markdown(
        """
AuditLens computes the **Line-Item Audit Priority Index (LAPI)** in four steps.

1. **Forensic models** run on the annual statements: the Beneish M-score and its eight indices, the Dechow F-score,
   the Montier C-score, Sloan accruals, three-year cash conversion (operating cash flow over EBITDA), Altman Z'' for
   emerging markets, interest cover, borrowing growth against sales growth, and Benford's first-digit test.
2. Each output becomes a **signal score from 0 to 100**, using published cut-offs (Beneish's -1.78, Dechow's 1.85 and 2.45,
   Altman's 4.15 and 5.85) and straight lines between the breakpoints.
3. Signals are grouped into the **eight account areas** an audit is planned by. An area's score is 0.6 times the average of its
   signals plus 0.4 times its worst signal, so one alarming signal is not averaged away.
4. **LAPI** is 0.6 times the average of the eight areas plus 0.4 times the worst area. Bands: Low below 30, Elevated 30 to 45,
   High 45 to 60, Very high 60 and above.

The planning memo maps the three highest areas to audit procedures and the Standards on Auditing that govern them.
        """
    )
    st.markdown("#### Signal breakpoints")
    st.dataframe(pd.DataFrame([{"Signal": k, "Model output": v[0], "Breakpoints (value, score)": str(v[1])} for k, v in pr.PARAMS.items()]),
                 width="stretch", hide_index=True)
    st.markdown("#### Account areas")
    st.dataframe(pd.DataFrame([{"Area": a, "Signals": ", ".join(v[0]), "Audit response": v[1], "Standards": mm.STANDARDS[a]}
                               for a, v in pr.AREAS.items()]), width="stretch", hide_index=True)
    st.markdown("#### Data")
    st.markdown(
        """
- **Live:** Yahoo Finance through `yfinance`. Share price and market value refresh every 60 seconds. Annual statements are
  re-checked every hour and change only when a company files results. Yahoo gives about four years of annual statements and is
  an unofficial source; statements it reports in another currency are converted to rupees at the live exchange rate.
- **Backtest and fallback:** Screener.in Excel exports, about ten years per company, saved in `data/screener`.
- **Proxies** used because public statements are condensed:
        """
    )
    st.dataframe(pd.DataFrame([{"Item": k, "Proxy used": v} for k, v in fz.PROXIES.items()]), width="stretch", hide_index=True)
    st.markdown(
        """
**Scope.** Banks, NBFCs and insurers are excluded, because Beneish, Dechow and Altman were built on non-financial companies.

**Use of AI.** Claude (Anthropic) helped design the index, wrote and tested the code against hand-worked examples, and drafted
the case notes. Every AI-drafted figure was recomputed from the statements before use.
        """
    )

st.markdown(f'<div class="note" style="margin-top:36px;border-top:1px solid {RULE};padding-top:12px">AuditLens. '
            "Data from Yahoo Finance (live) and Screener.in (saved exports). A planning aid, not investment or audit advice.</div>",
            unsafe_allow_html=True)
