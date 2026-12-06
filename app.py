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
BAND_COLOUR = {"Low": "#2e9e6b", "Elevated": "#d9a521", "High": "#e0662c", "Very high": "#c4283a", "n/a": "#8a94a6"}
AREA_ORDER = list(pr.AREAS)

st.set_page_config(page_title="AuditLens | Audit-risk planning", page_icon="🔎", layout="wide")
st.markdown(
    """
<style>
.block-container {padding-top: 1.6rem; max-width: 1400px;}
.card {border:1px solid #dfe3ea; border-radius:12px; padding:14px 16px; background:#ffffff; height:100%;}
.card h4 {margin:0 0 4px 0; font-size:0.95rem; color:#4a5568; font-weight:600;}
.big {font-size:2.1rem; font-weight:700; line-height:1.1;}
.pill {display:inline-block; padding:2px 10px; border-radius:999px; color:white; font-weight:600; font-size:0.85rem;}
.muted {color:#6b7280; font-size:0.85rem;}
.focus {border-left:5px solid #e0662c; padding:8px 12px; margin-bottom:8px; background:#fff8f3; border-radius:6px;}
</style>
""",
    unsafe_allow_html=True,
)


def pill(band: str) -> str:
    return f'<span class="pill" style="background:{BAND_COLOUR.get(band, "#8a94a6")}">{band}</span>'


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
    if prefer == "Live (Yahoo Finance)":
        res = load_live_statements(ticker)
        if res.get("ok") and not res["frame"].empty and len(res["frame"]) >= 2:
            src = "Yahoo Finance (live)"
            cur = res.get("currency", "INR")
            if cur.upper() != "INR":
                fx = res.get("fx", np.nan)
                src += (f"; reported in {cur}, converted at {fx:.2f} Rs/{cur}" if np.isfinite(fx)
                        else f"; reported in {cur} (no exchange rate, amounts not in rupees)")
            return {"frame": res["frame"], "source": src, "asof": res["fetched"],
                    "missing": res["missing"], "live": True}
        err = res.get("error", "Yahoo returned too little history")
    else:
        err = None
    stem = SNAPSHOTS.get(name)
    if stem and (SNAP_DIR / f"{stem}.xlsx").exists():
        f, meta = load_snapshot(stem)
        return {"frame": f, "source": "Screener.in export (snapshot, Dec 2026)", "asof": "06 Dec 2026",
                "missing": [], "live": False, "fallback_reason": err}
    return {"frame": pd.DataFrame(), "error": err or "No data"}


def benford_values(frame: pd.DataFrame) -> list[float]:
    cols = [c for c in fz.FIELDS if c in frame.columns and c not in ("equity_capital", "shares")]
    v = frame[cols].to_numpy().ravel()
    return [x for x in v if np.isfinite(x) and abs(x) >= 1]


# ------------------------------------------------------------------ charts
def area_bar(row: pd.Series) -> go.Figure:
    vals = [row.get(f"area::{a}", np.nan) for a in AREA_ORDER]
    cols = [BAND_COLOUR[pr.band(v)] if np.isfinite(v) else "#cbd2dc" for v in vals]
    fig = go.Figure(go.Bar(x=vals, y=AREA_ORDER, orientation="h", marker_color=cols,
                           text=[f"{v:.0f}" if np.isfinite(v) else "n/a" for v in vals], textposition="outside"))
    for cut in (30, 45, 60):
        fig.add_vline(x=cut, line_dash="dot", line_color="#9aa3b2")
    fig.update_layout(height=330, margin=dict(l=10, r=20, t=10, b=10), xaxis=dict(range=[0, 108], title="Risk score (0 = clean, 100 = alarm)"),
                      yaxis=dict(autorange="reversed"), plot_bgcolor="white")
    return fig


def heatmap(s: pd.DataFrame) -> go.Figure:
    z = s[[f"area::{a}" for a in AREA_ORDER]].T
    years = list(s.index)
    fig = go.Figure(go.Heatmap(
        z=z.values, x=years, y=AREA_ORDER, zmin=0, zmax=100,
        colorscale=[[0, "#2e9e6b"], [0.3, "#f2e6a6"], [0.45, "#f0b46b"], [0.6, "#e0662c"], [1, "#c4283a"]],
        text=[[f"{v:.0f}" if np.isfinite(v) else "" for v in r] for r in z.values],
        texttemplate="%{text}", hovertemplate="%{y}<br>FY %{x}: %{z:.0f}<extra></extra>", colorbar=dict(title="Risk")))
    fig.update_layout(height=380, margin=dict(l=10, r=10, t=10, b=10), yaxis=dict(autorange="reversed"))
    return fig


def lapi_trend(s: pd.DataFrame, title: str = "", event_fy: str | None = None) -> go.Figure:
    fig = go.Figure()
    fig.add_hrect(y0=0, y1=30, fillcolor="#2e9e6b", opacity=0.08, line_width=0)
    fig.add_hrect(y0=30, y1=45, fillcolor="#d9a521", opacity=0.08, line_width=0)
    fig.add_hrect(y0=45, y1=60, fillcolor="#e0662c", opacity=0.08, line_width=0)
    fig.add_hrect(y0=60, y1=100, fillcolor="#c4283a", opacity=0.08, line_width=0)
    fig.add_trace(go.Scatter(x=list(s.index), y=s["LAPI"], mode="lines+markers", name="LAPI", line=dict(width=3, color="#1f3b63")))
    if event_fy and event_fy in s.index:
        fig.add_vline(x=event_fy, line_color="#c4283a", line_dash="dash")
        fig.add_annotation(x=event_fy, y=97, text="decision year", showarrow=False, font=dict(color="#c4283a"))
    fig.update_layout(height=280, margin=dict(l=10, r=10, t=30 if title else 10, b=10), title=title, yaxis=dict(range=[0, 100], title="LAPI"), plot_bgcolor="white")
    return fig


def benford_chart(res: dict) -> go.Figure:
    d = list(range(1, 10))
    fig = go.Figure()
    fig.add_trace(go.Bar(x=d, y=res["observed"], name="Observed", marker_color="#1f3b63"))
    fig.add_trace(go.Scatter(x=d, y=res["expected"], name="Benford expected", mode="lines+markers", line=dict(color="#e0662c")))
    fig.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10), xaxis=dict(title="First digit", dtick=1), yaxis=dict(title="Share", tickformat=".0%"), plot_bgcolor="white")
    return fig


# ------------------------------------------------------------------ live market fragment
@st.fragment(run_every=60)
def market_strip(ticker: str, frame: pd.DataFrame):
    m = load_market(ticker)
    if not m.get("ok") or not np.isfinite(m.get("price", np.nan)):
        st.info("Live market data unavailable right now (Yahoo Finance did not respond). Statement-based scores below are unaffected.")
        return
    sig = live.market_signals(m, frame)
    c = st.columns(5)
    chg = sig.get("day_change", np.nan)
    c[0].metric("Share price (Rs)", f"{m['price']:,.2f}", f"{chg*100:+.2f}%" if np.isfinite(chg) else None)
    c[1].metric("Market cap (Rs cr)", f"{m['market_cap_cr']:,.0f}")
    dd = sig.get("drawdown_from_52w_high", np.nan)
    c[2].metric("Below 52-week high", f"{abs(dd)*100:.0f}%" if np.isfinite(dd) else "n/a")
    pb = sig.get("price_to_book", np.nan)
    c[3].metric("Price / book", f"{pb:.2f}x" if np.isfinite(pb) else "n/a")
    vol = sig.get("volatility_1y", np.nan)
    c[4].metric("1-yr volatility", f"{vol*100:.0f}%" if np.isfinite(vol) else "n/a")
    flags = []
    if np.isfinite(dd) and dd < -0.4:
        flags.append("price more than 40% below its 52-week high (going-concern indicator, SA 570)")
    if np.isfinite(pb) and pb < 1:
        flags.append("market value below book value (impairment indicator, Ind AS 36)")
    st.caption(("⚠ Market flags: " + "; ".join(flags) + ". " if flags else "No market stress flags. ")
               + f"Live price refreshes every 60 seconds · last update {m['fetched']}")
    st.session_state["market_sig"] = sig


# ------------------------------------------------------------------ header
st.markdown("## 🔎 AuditLens")
st.markdown('<div class="muted">Audit-risk planning for statutory auditors: which client, which account, which procedure. '
            "Built on Beneish, Dechow, Montier, Sloan, Altman and Benford, combined into the Line-Item Audit Priority Index (LAPI).</div>",
            unsafe_allow_html=True)
st.write("")

page = st.radio("View", ["Client risk monitor", "Sector portfolio", "Backtest on fraud cases", "Method & data"],
                horizontal=True, label_visibility="collapsed")

# ================================================================== CLIENT MONITOR
if page == "Client risk monitor":
    c1, c2, c3 = st.columns([1.2, 1.2, 1])
    sector = c1.selectbox("Sector", list(SECTORS))
    company = c2.selectbox("Client company", list(SECTORS[sector]))
    source = c3.selectbox("Data source", ["Live (Yahoo Finance)", "Screener snapshot"],
                          help="Live pulls the latest filed annual statements from Yahoo Finance (re-checked hourly). "
                               "The snapshot is the Screener.in export saved with the project.")
    ticker = SECTORS[sector][company]

    with st.spinner(f"Loading {company} statements..."):
        data = get_company(company, ticker, source)
    if data.get("frame") is None or data["frame"].empty:
        st.error(f"No statements available for {company} ({ticker}). {data.get('error', '')}")
        st.stop()
    frame = data["frame"]
    s = scored(frame)
    valid = s["LAPI"].dropna()
    if valid.empty:
        st.warning("Not enough years to score this company.")
        st.stop()

    fy = st.select_slider("Audit year (financial year ended)", options=list(valid.index), value=valid.index[-1])
    row = s.loc[fy]
    prev_idx = list(valid.index).index(fy) - 1
    prev = s.loc[valid.index[prev_idx]] if prev_idx >= 0 else None

    note = f"Statements: {data['source']} · as of {data['asof']} · {ticker} · Rs crore"
    if data.get("fallback_reason"):
        note += " · live source unavailable, showing the saved snapshot"
    st.caption(note)

    market_strip(ticker, frame)

    k = st.columns([1, 1.25, 1.25])
    with k[0]:
        st.markdown(f'<div class="card"><h4>Audit risk (LAPI)</h4><div class="big">{row.LAPI:.0f}<span class="muted"> /100</span></div>'
                    f'{pill(row.band)}<div class="muted" style="margin-top:6px">'
                    + (f"{row.LAPI - prev.LAPI:+.0f} vs prior year" if prev is not None else "first scored year") + "</div></div>",
                    unsafe_allow_html=True)
    with k[1]:
        st.markdown(f'<div class="card"><h4>Engagement response</h4>{mm.ENGAGEMENT[row.band]}</div>', unsafe_allow_html=True)
    with k[2]:
        tops = pr.top_areas(row, 3)
        items = "".join(f"<li><b>{a}</b> ({v:.0f})</li>" for a, v in tops)
        st.markdown(f'<div class="card"><h4>Test hardest</h4><ol style="margin:0 0 0 18px;padding:0">{items}</ol></div>', unsafe_allow_html=True)

    st.write("")
    t1, t2, t3, t4 = st.tabs(["Account-area risk", "Trend & heatmap", "Forensic models", "Planning memo"])

    with t1:
        a, b = st.columns([1.3, 1])
        a.plotly_chart(area_bar(row), width="stretch")
        with b:
            st.markdown("**Why the top areas score high**")
            for area, v in pr.top_areas(row, 3):
                why = mm.drivers(row, area) or ["Several moderate signals, none above 50."]
                st.markdown(f'<div class="focus"><b>{area}</b> · {v:.0f}/100<br>' + "<br>".join("• " + w for w in why) + "</div>",
                            unsafe_allow_html=True)

    with t2:
        st.plotly_chart(lapi_trend(s.loc[valid.index]), width="stretch")
        st.markdown("**Account-area heatmap by year** (each cell 0 to 100)")
        st.plotly_chart(heatmap(s.loc[valid.index]), width="stretch")

    with t3:
        show = {
            "Beneish M-score (> -1.78 = likely manipulator)": "beneish_M",
            "Dechow F-score (> 1.85 substantial, > 2.45 high)": "dechow_F",
            "Montier C-score (0-6, higher = worse)": "montier_C",
            "Sloan accruals (> 10% high)": "sloan",
            "3-yr CFO / EBITDA (< 60% weak)": "cfo_ebitda_3y",
            "Altman Z'' EM (< 4.15 distress)": "altman_Z",
            "Interest cover (x)": "interest_cover",
        }
        tbl = pd.DataFrame({k: s.loc[valid.index, v] for k, v in show.items()}).T
        st.dataframe(tbl.style.format("{:.2f}", na_rep="n/a"), width="stretch")
        st.markdown("**Beneish indices**")
        bcols = ["beneish_DSRI", "beneish_GMI", "beneish_AQI", "beneish_SGI", "beneish_DEPI", "beneish_SGAI", "beneish_LVGI", "beneish_TATA"]
        st.dataframe(s.loc[valid.index, bcols].rename(columns=lambda c: c.split("_")[1]).T.style.format("{:.3f}", na_rep="n/a"),
                     width="stretch")
        bres = fz.benford(benford_values(frame))
        if bres.get("n"):
            c1, c2 = st.columns([1.3, 1])
            c1.plotly_chart(benford_chart(bres), width="stretch")
            c2.markdown(f"**Benford first-digit test**  \n{bres['n']} reported figures  \nMAD **{bres['mad']:.4f}**: {bres['verdict']}  \n"
                        f"KS {bres['ks']:.3f} vs critical {bres['ks_crit']:.3f}")
            if bres["small_sample"]:
                c2.caption("Fewer than 300 figures: published statements give a small sample, so read this as indicative. "
                           "On an engagement, run it on the general ledger.")
        with st.expander("Statement data as loaded (Rs crore)"):
            st.dataframe(frame.T.style.format("{:,.1f}", na_rep="n/a"), width="stretch")
        if data.get("missing"):
            st.caption("Not supplied by the data source (scores using them show n/a): " + ", ".join(sorted(data["missing"])))

    with t4:
        memo = mm.planning_memo(company, fy, row, prev, fz.benford(benford_values(frame)), st.session_state.get("market_sig"))
        st.markdown(f"### {memo['headline']}")
        st.markdown(f"**Engagement response:** {memo['engagement']}")
        for i, a in enumerate(memo["areas"], 1):
            st.markdown(f"**{i}. {a['area']}** ({a['score']:.0f}/100)")
            for w in a["why"]:
                st.markdown(f"- {w}")
            st.markdown(f"*Procedures:* {a['do']}  \n*Standards:* {a['sa']}")
        if memo["context"]:
            st.markdown("**Other observations**")
            for c in memo["context"]:
                st.markdown(f"- {c}")
        st.download_button("Download memo (.txt)", mm.memo_text(memo), file_name=f"AuditLens_memo_{company}_{fy}.txt")
        st.caption("Every sentence is generated from the figures on this page; the audit judgement stays with the engagement partner.")

# ================================================================== SECTOR PORTFOLIO
elif page == "Sector portfolio":
    sector = st.selectbox("Sector", list(SECTORS))
    st.caption("Latest scored year for every client in the sector, so a partner can see which engagement needs attention first.")
    rows = []
    prog = st.progress(0.0)
    names = list(SECTORS[sector].items())
    for i, (name, tk) in enumerate(names):
        d = get_company(name, tk, "Live (Yahoo Finance)")
        prog.progress((i + 1) / len(names))
        if d.get("frame") is None or d["frame"].empty:
            rows.append({"Company": name, "FY": "n/a", "LAPI": np.nan, "Band": "n/a", "Source": d.get("error", "")[:60]})
            continue
        sc = scored(d["frame"])
        v = sc["LAPI"].dropna()
        if v.empty:
            continue
        r = sc.loc[v.index[-1]]
        top = pr.top_areas(r, 1)
        rows.append({"Company": name, "FY": v.index[-1], "LAPI": r.LAPI, "Band": r.band, "Top area": top[0][0] if top else "",
                     **{a: r[f"area::{a}"] for a in AREA_ORDER}, "Source": d["source"]})
    prog.empty()
    df = pd.DataFrame(rows).sort_values("LAPI", ascending=False)
    if not df.empty:
        z = df.set_index("Company")[[a for a in AREA_ORDER if a in df]]
        fig = go.Figure(go.Heatmap(z=z.values, x=list(z.columns), y=list(z.index), zmin=0, zmax=100,
                                   colorscale=[[0, "#2e9e6b"], [0.3, "#f2e6a6"], [0.45, "#f0b46b"], [0.6, "#e0662c"], [1, "#c4283a"]],
                                   texttemplate="%{z:.0f}"))
        fig.update_layout(height=120 + 45 * len(z), margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, width="stretch")
        st.dataframe(df[["Company", "FY", "LAPI", "Band", "Top area", "Source"]].style.format({"LAPI": "{:.0f}"}, na_rep="n/a"),
                     width="stretch", hide_index=True)

# ================================================================== BACKTEST
elif page == "Backtest on fraud cases":
    st.markdown("### Would LAPI have pointed the auditor to these companies before the problem became public?")
    st.caption("Each case is scored on the last annual accounts an auditor would have planned from before the event, "
               "and paired with a clean company from the same sector. Data: Screener.in exports saved with the project.")
    rows, detail = [], {}
    for c in CASES:
        a = scored(load_snapshot(c["case"])[0])
        b = scored(load_snapshot(c["peer"])[0])
        bv = b["LAPI"].dropna()
        pfy = c["fy"] if c["fy"] in bv.index else bv.index[0]
        ra, rb = a.loc[c["fy"]], b.loc[pfy]
        top = [x for x, _ in pr.top_areas(ra, 3)]
        rows.append({"Case": c["case"], "Sector": c["sector"], "Decision FY": c["fy"], "What happened": c["what"],
                     "LAPI": ra.LAPI, "Band": ra.band, "Top 3 areas": ", ".join(top),
                     "Area at fault in top 3": "Yes" if c["area"] in top else "No",
                     "Peer": c["peer"], "Peer FY": pfy, "Peer LAPI": rb.LAPI, "Peer band": rb.band,
                     "Clean case": bool(c.get("clean"))})
        detail[c["case"]] = (a, b, c)
    df = pd.DataFrame(rows)
    fraud = df[~df["Clean case"]]
    k = st.columns(4)
    k[0].metric("Fraud cases at High or worse", f"{(fraud.LAPI >= 45).sum()} of {len(fraud)}")
    k[1].metric("Average LAPI: fraud cases", f"{fraud.LAPI.mean():.0f}")
    k[2].metric("Average LAPI: same-year peers", f"{fraud['Peer LAPI'].mean():.0f}")
    inf = df[df["Clean case"]].iloc[0]
    k[3].metric("Infosys 2019 (cleared): false alarm?", "No" if inf.LAPI < 45 else "Yes",
                help=f"LAPI {inf.LAPI:.0f} ({inf.Band}) on FY2019 accounts, below the High band.")

    fig = go.Figure()
    fig.add_trace(go.Bar(x=df.Case, y=df.LAPI, name="Case company", marker_color="#c4283a"))
    fig.add_trace(go.Bar(x=df.Case, y=df["Peer LAPI"], name="Sector peer", marker_color="#2e9e6b"))
    fig.add_hline(y=45, line_dash="dot", annotation_text="High (45)")
    fig.update_layout(barmode="group", height=330, margin=dict(l=10, r=10, t=10, b=10), yaxis=dict(range=[0, 100], title="LAPI"), plot_bgcolor="white")
    st.plotly_chart(fig, width="stretch")
    st.dataframe(df.drop(columns=["Clean case"]).style.format({"LAPI": "{:.0f}", "Peer LAPI": "{:.0f}"}), width="stretch", hide_index=True)

    peers = pd.concat([scored(load_snapshot(c["peer"])[0])["LAPI"] for c in CASES if not c.get("clean")]).dropna()
    by_peer = {c["peer"]: scored(load_snapshot(c["peer"])[0])["LAPI"].dropna() for c in CASES if not c.get("clean")}
    worst = sorted(by_peer.items(), key=lambda kv: -(kv[1] >= 45).sum())[:2]
    n_high = int((peers >= 45).sum())
    share = sum(int((v >= 45).sum()) for _, v in worst) / n_high if n_high else 0
    st.markdown(f"**False-alarm check across every peer-year:** {len(peers)} peer company-years scored; "
                f"{(peers >= 45).mean()*100:.0f}% reach High or worse, {(peers >= 60).mean()*100:.0f}% Very high. "
                f"{worst[0][0]} and {worst[1][0]} account for {share*100:.0f}% of the High peer-years: fast-growing companies whose "
                "inventory, receivables or acquisitions grow quickly read as audit risk. For an auditor that is a reason to test those "
                "accounts, not evidence of fraud, so LAPI should be read as a planning signal, not a fraud verdict.")
    st.markdown("**Case detail**")
    pick = st.selectbox("Case", list(detail))
    a, b, c = detail[pick]
    l, r = st.columns(2)
    l.plotly_chart(lapi_trend(a.dropna(subset=["LAPI"]), f"{pick}", c["fy"]), width="stretch")
    r.plotly_chart(lapi_trend(b.dropna(subset=["LAPI"]), f"{c['peer']} (peer)", c["fy"]), width="stretch")
    st.plotly_chart(heatmap(a.dropna(subset=["LAPI"])), width="stretch")
    st.caption("Limitations: seven cases, chosen knowing the outcome, and band cut-offs set on this same sample (in-sample). "
               "Read it as evidence the index separates cases from peers, not as a measured accuracy rate.")

# ================================================================== METHOD
else:
    st.markdown("### How the Line-Item Audit Priority Index (LAPI) works")
    st.markdown(
        """
1. **Forensic models** are computed from the annual statements: Beneish M-score and its eight indices, Dechow F-score,
   Montier C-score, Sloan accruals, 3-year cash conversion (CFO / EBITDA), Altman Z'' (emerging markets), interest cover,
   borrowing growth versus sales growth, and a Benford first-digit test.
2. Each model output becomes a **signal score from 0 to 100** using published cut-offs (for example Beneish's -1.78,
   Dechow's 1.85 and 2.45, Altman's 4.15 and 5.85), straight-line between the breakpoints.
3. Signals are grouped into **eight account areas** an auditor plans by: revenue, receivables, inventory, fixed assets,
   expenses and margins, accruals and cash, other assets and related parties, borrowings and going concern.
   Area score = 0.6 × average of its signals + 0.4 × its worst signal, so one alarming signal is not averaged away.
4. **LAPI** = 0.6 × average of the eight areas + 0.4 × the worst area. Bands: Low < 30, Elevated 30–45, High 45–60, Very high ≥ 60.
5. The **planning memo** maps the top three areas to audit procedures and the relevant Standards on Auditing.
        """
    )
    st.markdown("**Signal breakpoints** (x → score)")
    st.dataframe(pd.DataFrame([{"Signal": k, "Model output": v[0], "Breakpoints (x, score)": str(v[1])} for k, v in pr.PARAMS.items()]),
                 width="stretch", hide_index=True)
    st.markdown("**Areas and their signals**")
    st.dataframe(pd.DataFrame([{"Area": a, "Signals": ", ".join(v[0]), "Audit response": v[1], "Standards": mm.STANDARDS[a]} for a, v in pr.AREAS.items()]),
                 width="stretch", hide_index=True)
    st.markdown("**Data**")
    st.markdown(
        """
- **Live:** Yahoo Finance via `yfinance`. Share price and market cap refresh every 60 seconds; annual statements are re-checked every hour
  and change only when a company files results. Yahoo gives about four years of annual statements and is an unofficial source.
- **Backtest and fallback:** Screener.in "Export to Excel" files (about ten years), saved in `data/screener`.
- **Proxies** forced by condensed public statements:
        """
    )
    st.dataframe(pd.DataFrame([{"Item": k, "Proxy used": v} for k, v in fz.PROXIES.items()]), width="stretch", hide_index=True)
    st.markdown(
        """
**Scope:** banks, NBFCs and insurers are excluded, because Beneish, Dechow and Altman were built on non-financial companies.

**How AI was used:** Claude (Anthropic) helped design the index, wrote and tested the code against hand-worked examples,
and drafted the case notes. Every AI-drafted number was recomputed from the statements before use; see the project report's prompt log.
        """
    )

st.divider()
st.caption("AuditLens · FSAFA Working-with-AI project, IIM Ranchi · Data: Yahoo Finance (live), Screener.in (snapshots) · Not investment or audit advice.")
