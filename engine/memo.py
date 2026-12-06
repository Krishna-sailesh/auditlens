"""Audit planning memo: turns the scores into what the engagement team should do.

Rule-based on purpose: every sentence traces to a number on screen, so nothing
in the memo can be invented. References are to the Standards on Auditing (SA)
issued by ICAI.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .priority import AREAS, PARAMS, top_areas

SIGNAL_TEXT = {
    "DSRI": ("Receivables grew faster than sales", "x", "beneish_DSRI"),
    "SGI": ("Sales growth", "x", "beneish_SGI"),
    "GMI": ("Gross margin deteriorated", "x", "beneish_GMI"),
    "AQI": ("Share of hard-to-verify ('soft') assets rose", "x", "beneish_AQI"),
    "DEPI": ("Depreciation rate slowed", "x", "beneish_DEPI"),
    "SGAI": ("SG&A grew faster than sales", "x", "beneish_SGAI"),
    "LVGI": ("Leverage rose", "x", "beneish_LVGI"),
    "TATA": ("Profit not backed by cash (total accruals / assets)", "%", "beneish_TATA"),
    "M": ("Beneish M-score", "", "beneish_M"),
    "F": ("Dechow F-score (misstatement likelihood vs normal)", "x", "dechow_F"),
    "C": ("Montier C-score (of 6)", "", "montier_C"),
    "sloan": ("Sloan accruals", "%", "sloan"),
    "cfo_ebitda": ("3-yr operating cash / EBITDA", "%", "cfo_ebitda_3y"),
    "ch_rec": ("Jump in receivables (share of assets)", "%", "dechow_ch_rec"),
    "ch_inv": ("Jump in inventory (share of assets)", "%", "dechow_ch_inv"),
    "dso_up": ("Days sales outstanding rose", "flag", "montier_dso_rising"),
    "dsi_up": ("Days inventory rose", "flag", "montier_dsi_rising"),
    "otherca_up": ("Other current assets rose vs sales", "flag", "montier_other_ca_to_sales_rising"),
    "z": ("Altman Z'' (emerging markets)", "", "altman_Z"),
    "icr": ("Interest cover", "x", "interest_cover"),
    "debt_gap": ("Borrowings outgrew sales by", "pp", "debt_growth_minus_sales_growth"),
}

STANDARDS = {
    "Revenue": "SA 240 (presumed fraud risk in revenue recognition), SA 330",
    "Receivables": "SA 505 (external confirmations), SA 540 (estimates: credit-loss provision)",
    "Inventory": "SA 501 (attendance at physical count)",
    "Fixed assets & capex": "SA 500 (evidence), SA 540 (useful lives, capitalisation)",
    "Expenses & margins": "SA 520 (analytical procedures)",
    "Accruals & cash quality": "SA 240 (journal-entry testing, management override), SA 505 (bank confirmations)",
    "Other assets & related parties": "SA 550 (related parties)",
    "Borrowings & going concern": "SA 570 (going concern), SA 505 (lender confirmations)",
}

ENGAGEMENT = {
    "Low": "Standard audit plan. Keep the analytical review at the interim stage.",
    "Elevated": "Targeted plan: move the top areas below to substantive testing with larger samples; no change to team or fee.",
    "High": "Extended plan: specialist forensic review of the top areas, engagement-quality review (SQC 1), earlier interim visit, and discussion of fraud risk with the audit committee (SA 240, SA 260).",
    "Very high": "Reassess acceptance and continuance: revise scope and fee, bring in forensic specialists, document management's explanations in writing, and plan for a possible modified opinion or Key Audit Matters (SA 701, SA 705).",
    "n/a": "Not enough history to score this year.",
}


def fmt(v, unit):
    if v is None or not np.isfinite(v):
        return "n/a"
    if unit == "%":
        return f"{v*100:.1f}%"
    if unit == "pp":
        return f"{v*100:.0f} pp"
    if unit == "flag":
        return "yes" if v >= 0.5 else "no"
    if unit == "x":
        return f"{v:.2f}x"
    return f"{v:.2f}"


def drivers(row: pd.Series, area: str, cutoff: float = 50) -> list[str]:
    """Signals inside an area that scored at or above the cutoff, in plain words."""
    out = []
    for s in AREAS[area][0]:
        score = row.get(f"sig::{s}", np.nan)
        if np.isfinite(score) and score >= cutoff:
            label, unit, col = SIGNAL_TEXT[s]
            out.append(f"{label}: {fmt(row.get(col, np.nan), unit)} (signal {score:.0f}/100)")
    return out


def planning_memo(name: str, fy: str, row: pd.Series, prev: pd.Series | None = None,
                  benford_res: dict | None = None, market: dict | None = None) -> dict:
    band = row.get("band", "n/a")
    lapi = row.get("LAPI", np.nan)
    tops = top_areas(row, 3)
    lines = {
        "headline": f"{name}, FY ending {fy}: audit risk {band.upper()} (LAPI {lapi:.0f}/100)" if np.isfinite(lapi) else f"{name}: not scored",
        "engagement": ENGAGEMENT.get(band, ""),
        "areas": [],
        "context": [],
    }
    for area, score in tops:
        lines["areas"].append({
            "area": area, "score": score,
            "why": drivers(row, area) or ["No single signal above 50; the area ranks high on several moderate signals."],
            "do": AREAS[area][1], "sa": STANDARDS[area],
        })
    if prev is not None and np.isfinite(prev.get("LAPI", np.nan)) and np.isfinite(lapi):
        d = lapi - prev["LAPI"]
        lines["context"].append(f"Change from prior year: {d:+.0f} points ({prev['band']} to {band}).")
    if benford_res and benford_res.get("n"):
        b = benford_res
        lines["context"].append(
            f"Benford first-digit test on {b['n']} reported figures: MAD {b['mad']:.4f}, {b['verdict'].lower()}"
            + (" (small sample, so treat as indicative only)." if b["small_sample"] else "."))
    if market:
        dd = market.get("drawdown_from_52w_high")
        if dd is not None and np.isfinite(dd) and dd < -0.4:
            lines["context"].append(f"Share price is {abs(dd)*100:.0f}% below its 52-week high: the market is pricing stress; review going-concern indicators.")
        pb = market.get("price_to_book")
        if pb is not None and np.isfinite(pb) and pb < 1:
            lines["context"].append(f"Market value is below book value (P/B {pb:.2f}): test assets for impairment (Ind AS 36).")
    return lines


def memo_text(m: dict) -> str:
    out = [m["headline"], "", "Engagement response: " + m["engagement"], "", "Where to focus:"]
    for i, a in enumerate(m["areas"], 1):
        out.append(f"{i}. {a['area']} ({a['score']:.0f}/100)")
        out += [f"   - {w}" for w in a["why"]]
        out.append(f"   Procedures: {a['do']}")
        out.append(f"   Standards: {a['sa']}")
    if m["context"]:
        out += ["", "Other observations:"] + [f"- {c}" for c in m["context"]]
    out += ["", "Generated from the figures shown on the dashboard. The audit judgement stays with the engagement partner."]
    return "\n".join(out)
