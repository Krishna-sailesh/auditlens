"""Forensic accounting models on Screener-style annual data.

Every function takes a pandas DataFrame indexed by fiscal year (oldest first)
with the standard columns listed in FIELDS (Rs crore). Missing inputs give NaN,
never zero, so a gap in the data can't pass as a clean result.

Proxies forced by Screener's condensed format are named in PROXIES and are
repeated in the report's limitations section.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

FIELDS = [
    # profit and loss
    "sales", "raw_material", "change_inventory", "power_fuel", "other_mfr",
    "employee", "selling_admin", "other_exp", "other_income", "depreciation",
    "interest", "pbt", "tax", "net_profit", "dividend",
    # balance sheet
    "equity_capital", "reserves", "borrowings", "other_liabilities",
    "total_assets", "net_block", "cwip", "investments", "other_assets",
    "receivables", "inventory", "cash",
    # cash flow
    "cfo", "cfi", "cff",
]

PROXIES = {
    "current_assets": "receivables + inventory + cash (Screener has no current-asset total)",
    "current_liabilities": "other liabilities (Screener's non-borrowing liabilities)",
    "cogs": "raw material + power and fuel + other manufacturing - change in inventory",
    "sga": "selling and admin expenses",
    "ebit": "profit before tax + interest",
    "ebitda": "profit before tax + interest + depreciation",
    "dechow_rsst_accruals": "(net profit - CFO) / average total assets, in place of the RSST balance-sheet build-up",
    "other_current_assets": "Screener other assets - receivables - inventory - cash",
    "dechow_issue": "1 if equity capital or borrowings rose in the year",
}


def _get(df: pd.DataFrame, col: str) -> pd.Series:
    if col in df.columns:
        return pd.to_numeric(df[col], errors="coerce")
    return pd.Series(np.nan, index=df.index, dtype=float)


def _div(a, b):
    """Safe elementwise division: NaN where the denominator is 0 or missing."""
    a = pd.Series(a, dtype=float) if not isinstance(a, pd.Series) else a.astype(float)
    b = pd.Series(b, dtype=float) if not isinstance(b, pd.Series) else b.astype(float)
    return a / b.replace(0, np.nan)


def derived(df: pd.DataFrame) -> pd.DataFrame:
    """Intermediate lines used by several models."""
    g = lambda c: _get(df, c)
    out = pd.DataFrame(index=df.index)
    out["sales"] = g("sales")
    out["cogs"] = g("raw_material").fillna(0) + g("power_fuel").fillna(0) + g("other_mfr").fillna(0) - g("change_inventory").fillna(0)
    out.loc[g("raw_material").isna() & g("other_mfr").isna(), "cogs"] = np.nan
    out["gross_margin"] = _div(out["sales"] - out["cogs"], out["sales"])
    out["sga"] = g("selling_admin")
    out["ebit"] = g("pbt") + g("interest")
    out["ebitda"] = g("pbt") + g("interest") + g("depreciation")
    out["ca"] = g("receivables") + g("inventory") + g("cash")
    out["cl"] = g("other_liabilities")
    out["ta"] = g("total_assets")
    out["avg_ta"] = (out["ta"] + out["ta"].shift(1)) / 2
    out["ppe"] = g("net_block")
    out["equity"] = g("equity_capital") + g("reserves")
    out["tl"] = g("borrowings") + g("other_liabilities")
    out["ni"] = g("net_profit")
    out["cfo"] = g("cfo")
    out["receivables"] = g("receivables")
    out["inventory"] = g("inventory")
    out["cash"] = g("cash")
    out["dep"] = g("depreciation")
    out["borrowings"] = g("borrowings")
    out["interest"] = g("interest")
    out["other_assets"] = g("other_assets")
    # Screener's "Other Assets" includes receivables, inventory and cash; strip them out
    out["other_ca"] = g("other_assets") - g("receivables").fillna(0) - g("inventory").fillna(0) - g("cash").fillna(0)
    out["cwip"] = g("cwip")
    out["equity_capital"] = g("equity_capital")
    return out


# --------------------------------------------------------------------- Beneish
BENEISH_COEF = {
    "const": -4.84, "DSRI": 0.920, "GMI": 0.528, "AQI": 0.404, "SGI": 0.892,
    "DEPI": 0.115, "SGAI": -0.172, "TATA": 4.679, "LVGI": -0.327,
}
BENEISH_CUTOFF = -1.78  # Beneish (1999), 8-variable model


def beneish(df: pd.DataFrame) -> pd.DataFrame:
    """Beneish (1999) eight-index M-score. First year is NaN (needs a prior year)."""
    d = derived(df)
    p = d.shift(1)
    idx = pd.DataFrame(index=df.index)
    idx["DSRI"] = _div(_div(d.receivables, d.sales), _div(p.receivables, p.sales))
    idx["GMI"] = _div(p.gross_margin, d.gross_margin)
    aq = 1 - _div(d.ca + d.ppe, d.ta)
    aq_p = 1 - _div(p.ca + p.ppe, p.ta)
    idx["AQI"] = _div(aq, aq_p)
    idx["SGI"] = _div(d.sales, p.sales)
    dr = _div(d.dep, d.dep + d.ppe)
    dr_p = _div(p.dep, p.dep + p.ppe)
    idx["DEPI"] = _div(dr_p, dr)
    idx["SGAI"] = _div(_div(d.sga, d.sales), _div(p.sga, p.sales))
    idx["LVGI"] = _div(_div(d.tl, d.ta), _div(p.tl, p.ta))
    idx["TATA"] = _div(d.ni - d.cfo, d.ta)
    m = BENEISH_COEF["const"] + sum(BENEISH_COEF[k] * idx[k] for k in BENEISH_COEF if k != "const")
    idx["M"] = m
    idx["M_flag"] = np.where(m.isna(), np.nan, (m > BENEISH_CUTOFF).astype(float))
    return idx


# ---------------------------------------------------------------------- Dechow
DECHOW_COEF = {
    "const": -7.893, "rsst_acc": 0.790, "ch_rec": 2.518, "ch_inv": 1.191,
    "soft_assets": 1.979, "ch_cs": 0.171, "ch_roa": -0.932, "issue": 1.029,
}
DECHOW_BASE_RATE = 0.0037  # unconditional misstatement probability, Dechow et al. (2011)


def dechow(df: pd.DataFrame) -> pd.DataFrame:
    """Dechow, Ge, Larson & Sloan (2011) F-score, Model 1, with proxies (see PROXIES)."""
    d = derived(df)
    p = d.shift(1)
    x = pd.DataFrame(index=df.index)
    x["rsst_acc"] = _div(d.ni - d.cfo, d.avg_ta)
    x["ch_rec"] = _div(d.receivables - p.receivables, d.avg_ta)
    x["ch_inv"] = _div(d.inventory - p.inventory, d.avg_ta)
    x["soft_assets"] = _div(d.ta - d.ppe - d.cash, d.ta)
    cash_sales = d.sales - (d.receivables - p.receivables)
    x["ch_cs"] = _div(cash_sales - cash_sales.shift(1), cash_sales.shift(1))
    roa = _div(d.ni, d.avg_ta)
    x["ch_roa"] = roa - roa.shift(1)
    rose = (d.equity_capital > p.equity_capital) | (d.borrowings > p.borrowings)
    x["issue"] = np.where(p.equity_capital.isna() & p.borrowings.isna(), np.nan, rose.astype(float))
    pred = DECHOW_COEF["const"] + sum(DECHOW_COEF[k] * x[k] for k in DECHOW_COEF if k != "const")
    prob = np.exp(pred) / (1 + np.exp(pred))
    x["prob"] = prob
    x["F"] = prob / DECHOW_BASE_RATE
    return x


# ---------------------------------------------------------------------- Montier
def montier(df: pd.DataFrame) -> pd.DataFrame:
    """Montier (2008) C-score: six yes/no warning signs, 0 (clean) to 6."""
    d = derived(df)
    p = d.shift(1)
    s = pd.DataFrame(index=df.index)
    gap = d.ni - d.cfo
    s["ni_cfo_gap_widening"] = gap > gap.shift(1)
    s["dso_rising"] = _div(d.receivables, d.sales) > _div(p.receivables, p.sales)
    s["dsi_rising"] = _div(d.inventory, d.cogs) > _div(p.inventory, p.cogs)
    s["other_ca_to_sales_rising"] = _div(d.other_ca, d.sales) > _div(p.other_ca, p.sales)
    s["dep_to_ppe_falling"] = _div(d.dep, d.ppe) < _div(p.dep, p.ppe)
    s["asset_growth_high"] = _div(d.ta, p.ta) - 1 > 0.10
    valid = p.sales.notna() & d.sales.notna()
    s = s.astype(float).where(valid)
    s["C"] = s.sum(axis=1, min_count=1)
    return s


# ------------------------------------------------------------ accruals, cash
def accruals(df: pd.DataFrame) -> pd.DataFrame:
    d = derived(df)
    a = pd.DataFrame(index=df.index)
    a["sloan"] = _div(d.ni - d.cfo, d.avg_ta)
    a["cfo_ebitda"] = _div(d.cfo, d.ebitda)
    a["cfo_ebitda_3y"] = _div(d.cfo.rolling(3, min_periods=3).sum(), d.ebitda.rolling(3, min_periods=3).sum())
    a["cfo_np_3y"] = _div(d.cfo.rolling(3, min_periods=3).sum(), d.ni.rolling(3, min_periods=3).sum())
    return a


# ---------------------------------------------------------------- distress
def altman_em(df: pd.DataFrame) -> pd.DataFrame:
    """Altman Z'' for emerging markets: 3.25 + 6.56 X1 + 3.26 X2 + 6.72 X3 + 1.05 X4.
    Zones: >5.85 safe, 4.15-5.85 grey, <4.15 distress."""
    d = derived(df)
    z = pd.DataFrame(index=df.index)
    z["X1"] = _div(d.ca - d.cl, d.ta)
    z["X2"] = _div(_get(df, "reserves"), d.ta)
    z["X3"] = _div(d.ebit, d.ta)
    z["X4"] = _div(d.equity, d.tl)
    z["Z"] = 3.25 + 6.56 * z.X1 + 3.26 * z.X2 + 6.72 * z.X3 + 1.05 * z.X4
    return z


def leverage(df: pd.DataFrame) -> pd.DataFrame:
    d = derived(df)
    p = d.shift(1)
    l = pd.DataFrame(index=df.index)
    l["interest_cover"] = _div(d.ebit, d.interest)
    l["debt_ebitda"] = _div(d.borrowings, d.ebitda)
    l["debt_growth_minus_sales_growth"] = (_div(d.borrowings, p.borrowings) - 1) - (_div(d.sales, p.sales) - 1)
    return l


# ------------------------------------------------------------------- Benford
BENFORD_P = np.array([math.log10(1 + 1 / k) for k in range(1, 10)])
NIGRINI_MAD = [(0.006, "Close conformity"), (0.012, "Acceptable conformity"),
               (0.015, "Marginal conformity"), (np.inf, "Nonconformity")]


def first_digit(x: float) -> int | None:
    if x is None or not np.isfinite(x) or x == 0:
        return None
    x = abs(float(x))
    while x < 1:
        x *= 10
    while x >= 10:
        x /= 10
    return int(x)


def benford(values) -> dict:
    """First-digit test: observed shares, MAD (Nigrini 2012 bands), chi-square and KS."""
    digits = [first_digit(v) for v in values]
    digits = [d for d in digits if d]
    n = len(digits)
    if n == 0:
        return {"n": 0}
    counts = np.array([digits.count(k) for k in range(1, 10)], dtype=float)
    obs = counts / n
    mad = float(np.mean(np.abs(obs - BENFORD_P)))
    chi2 = float(np.sum((counts - n * BENFORD_P) ** 2 / (n * BENFORD_P)))
    ks = float(np.max(np.abs(np.cumsum(obs) - np.cumsum(BENFORD_P))))
    ks_crit = 1.36 / math.sqrt(n)
    verdict = next(label for cut, label in NIGRINI_MAD if mad <= cut)
    return {
        "n": n, "observed": obs.tolist(), "expected": BENFORD_P.tolist(),
        "mad": mad, "verdict": verdict, "chi2": chi2, "chi2_crit_5pct": 15.507,
        "ks": ks, "ks_crit": ks_crit, "ks_reject": bool(ks > ks_crit),
        "small_sample": n < 300,
    }


def all_models(df: pd.DataFrame) -> pd.DataFrame:
    """Every model output side by side, one row per year."""
    parts = [
        beneish(df).add_prefix("beneish_"),
        dechow(df).add_prefix("dechow_"),
        montier(df).add_prefix("montier_"),
        accruals(df),
        altman_em(df).add_prefix("altman_"),
        leverage(df),
    ]
    return pd.concat(parts, axis=1)
