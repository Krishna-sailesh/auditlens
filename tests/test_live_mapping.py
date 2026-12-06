"""Yahoo-shaped statements (rows = line items, columns = year-end dates) map into the engine."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import live, priority as pr  # noqa: E402

dates = pd.to_datetime(["2026-03-31", "2025-03-31", "2024-03-31", "2023-03-31"])
cr = 1e7


def stmt(rows):
    return pd.DataFrame({k: [v * cr * f for f in (1.3, 1.2, 1.1, 1.0)] for k, v in rows.items()}, index=dates).T


INC = stmt({"Total Revenue": 1000, "Cost Of Revenue": 600, "Selling General And Administration": 100,
            "Reconciled Depreciation": 40, "Interest Expense": 20, "Pretax Income": 150, "Tax Provision": 40, "Net Income": 110})
BAL = stmt({"Total Assets": 1200, "Accounts Receivable": 200, "Inventory": 150, "Cash And Cash Equivalents": 80,
            "Net PPE": 500, "Total Debt": 300, "Total Liabilities Net Minority Interest": 600,
            "Stockholders Equity": 600, "Common Stock": 50})
CF = stmt({"Operating Cash Flow": 120, "Investing Cash Flow": -80, "Financing Cash Flow": -30})


def test_mapping_and_scoring():
    df, missing = live.to_frame(INC, BAL, CF)
    assert list(df.index) == ["2023-03", "2024-03", "2025-03", "2026-03"]
    last = df.iloc[-1]
    assert np.isclose(last.sales, 1300)
    assert np.isclose(last.reserves, 780 - 65)
    assert np.isclose(last.other_liabilities, 780 - 390)
    assert np.isclose(last.other_assets, 1560 - 650)
    assert "cwip" in missing
    s = pr.score_company(df)
    assert s["LAPI"].dropna().between(0, 100).all()


def test_market_signals():
    mkt = {"price": 60.0, "prev_close": 62.0, "market_cap_cr": 500.0, "year_high": 120.0, "history": pd.Series(np.linspace(100, 60, 250))}
    df, _ = live.to_frame(INC, BAL, CF)
    sig = live.market_signals(mkt, df)
    assert np.isclose(sig["drawdown_from_52w_high"], -0.5)
    assert np.isclose(sig["price_to_book"], 500 / 780)
