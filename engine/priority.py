"""Line-Item Audit Priority Index (LAPI): the project's own metric.

A statutory auditor plans the audit account by account. LAPI turns the
forensic models into a 0-100 risk score for each account area, so the
planning memo can say *where* to test hardest, not just *whether* the client
is risky.

    area score  = 0.6 x mean(signal scores) + 0.4 x max(signal scores)
    LAPI (firm) = 0.6 x mean(area scores)   + 0.4 x max(area scores)

The max term stops one alarming area from being averaged away. Every
breakpoint below sits in PARAMS so the dashboard and the Excel file can show
and change it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import forensics as fz

# signal -> (column in the model table, breakpoints [(x, score), ...] linear between)
PARAMS = {
    "DSRI":       ("beneish_DSRI", [(1.0, 0), (1.465, 60), (2.0, 100)]),   # 1.465 = Beneish manipulator mean
    "SGI":        ("beneish_SGI", [(1.1, 0), (1.607, 60), (2.2, 100)]),
    "GMI":        ("beneish_GMI", [(1.0, 0), (1.193, 60), (1.5, 100)]),
    "AQI":        ("beneish_AQI", [(1.0, 0), (1.254, 60), (1.6, 100)]),
    "DEPI":       ("beneish_DEPI", [(1.0, 0), (1.077, 60), (1.3, 100)]),
    "SGAI":       ("beneish_SGAI", [(1.0, 0), (1.041, 30), (1.3, 60)]),
    "LVGI":       ("beneish_LVGI", [(1.0, 0), (1.111, 60), (1.4, 100)]),
    "TATA":       ("beneish_TATA", [(0.0, 0), (0.05, 60), (0.10, 100)]),
    "M":          ("beneish_M", [(-2.5, 0), (-1.78, 60), (-1.0, 100)]),
    "F":          ("dechow_F", [(0.8, 0), (1.85, 60), (2.45, 100)]),
    "C":          ("montier_C", [(1, 0), (3, 50), (5, 100)]),
    "sloan":      ("sloan", [(0.0, 0), (0.05, 40), (0.10, 70), (0.20, 100)]),
    "cfo_ebitda": ("cfo_ebitda_3y", [(0.0, 100), (0.4, 70), (0.6, 40), (0.8, 0)]),
    "ch_rec":     ("dechow_ch_rec", [(0.0, 0), (0.05, 50), (0.12, 100)]),
    "ch_inv":     ("dechow_ch_inv", [(0.0, 0), (0.05, 50), (0.12, 100)]),
    "dso_up":     ("montier_dso_rising", [(0, 0), (1, 40)]),
    "dsi_up":     ("montier_dsi_rising", [(0, 0), (1, 40)]),
    "otherca_up": ("montier_other_ca_to_sales_rising", [(0, 0), (1, 40)]),
    "z":          ("altman_Z", [(2.6, 100), (4.15, 50), (5.85, 0)]),
    "icr":        ("interest_cover", [(1.0, 100), (2.0, 50), (4.0, 0)]),
    "debt_gap":   ("debt_growth_minus_sales_growth", [(0.1, 0), (0.4, 60), (0.6, 100)]),
}

# account area -> (signals, what the auditor should do when it is high)
AREAS = {
    "Revenue": (["SGI", "DSRI", "M", "F"],
                "Cut-off testing around year-end, confirmations from top customers, credit notes issued after year-end, related-party sales."),
    "Receivables": (["DSRI", "ch_rec", "dso_up", "TATA"],
                    "Direct confirmations, ageing review, subsequent receipts, expected-credit-loss provisioning."),
    "Inventory": (["ch_inv", "dsi_up", "GMI"],
                  "Attend the physical count, test NRV, check slow-moving stock and goods with third parties."),
    "Fixed assets & capex": (["AQI", "DEPI"],
                             "Vouch additions to invoices and site, check capitalised costs and CWIP ageing, review useful lives."),
    "Expenses & margins": (["GMI", "SGAI"],
                           "Analytical review of margins by segment, search for unrecorded liabilities and capitalised expenses."),
    "Accruals & cash quality": (["TATA", "sloan", "cfo_ebitda", "C"],
                                "Reconcile profit to operating cash, bank confirmations, test large journal entries near year-end."),
    "Other assets & related parties": (["otherca_up", "AQI", "C"],
                                       "List related parties independently, test loans and advances to group firms, review board minutes."),
    "Borrowings & going concern": (["LVGI", "z", "icr", "debt_gap"],
                                   "Lender confirmations, covenant compliance, cash-flow forecast for 12 months, going-concern disclosure."),
}

AREA_BLEND = 0.6  # weight on the average; the rest goes to the worst signal/area
BANDS = [(0, "Low"), (30, "Elevated"), (45, "High"), (60, "Very high")]  # set on the backtest sample: disclosed as in-sample


def piecewise(x: float, pts) -> float:
    if x is None or not np.isfinite(x):
        return np.nan
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    if xs[0] > xs[-1]:  # descending breakpoints (higher x = safer)
        xs, ys = xs[::-1], ys[::-1]
    return float(np.interp(x, xs, ys))


def band(score: float) -> str:
    if score is None or not np.isfinite(score):
        return "n/a"
    label = BANDS[0][1]
    for cut, name in BANDS:
        if score >= cut:
            label = name
    return label


def blend(scores, w: float = AREA_BLEND) -> float:
    s = [v for v in scores if v is not None and np.isfinite(v)]
    if not s:
        return np.nan
    return w * float(np.mean(s)) + (1 - w) * float(np.max(s))


def score_year(models_row: pd.Series) -> dict:
    """Signal scores, area scores and LAPI for one company-year."""
    sig = {name: piecewise(models_row.get(col, np.nan), pts) for name, (col, pts) in PARAMS.items()}
    areas = {area: blend([sig[s] for s in sigs]) for area, (sigs, _) in AREAS.items()}
    lapi = blend(list(areas.values()))
    return {"signals": sig, "areas": areas, "lapi": lapi, "band": band(lapi)}


def score_company(df: pd.DataFrame) -> pd.DataFrame:
    """One row per year: every area score, LAPI and band, plus the raw model outputs."""
    models = fz.all_models(df)
    rows = []
    for fy, r in models.iterrows():
        s = score_year(r)
        if not np.isfinite(r.get("beneish_M", np.nan)) and not np.isfinite(r.get("montier_C", np.nan)):
            # first year: no prior-year comparison, so most signals are missing; don't score it
            s = {**s, "lapi": np.nan, "band": "n/a"}
        row = {"fy": fy, **{f"area::{k}": v for k, v in s["areas"].items()},
               **{f"sig::{k}": v for k, v in s["signals"].items()},
               "LAPI": s["lapi"], "band": s["band"]}
        rows.append(row)
    out = pd.DataFrame(rows).set_index("fy")
    return pd.concat([out, models], axis=1)


def top_areas(row: pd.Series, n: int = 3) -> list[tuple[str, float]]:
    areas = {k.split("::", 1)[1]: v for k, v in row.items() if str(k).startswith("area::") and np.isfinite(v)}
    return sorted(areas.items(), key=lambda kv: -kv[1])[:n]
