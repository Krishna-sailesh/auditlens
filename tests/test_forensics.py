"""Hand-worked checks for the forensic engine (numbers verified by hand)."""
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import forensics as f  # noqa: E402

# Two-year toy company. Year 2 inflates receivables and accruals.
TOY = pd.DataFrame(
    {
        "sales": [1000, 1200], "raw_material": [500, 600], "change_inventory": [0, 0],
        "power_fuel": [50, 60], "other_mfr": [50, 60], "employee": [100, 110],
        "selling_admin": [100, 110], "other_exp": [0, 0], "other_income": [0, 0],
        "depreciation": [40, 40], "interest": [20, 30], "pbt": [140, 190], "tax": [40, 50],
        "net_profit": [100, 140], "equity_capital": [100, 100], "reserves": [400, 540],
        "borrowings": [200, 300], "other_liabilities": [300, 360], "total_assets": [1000, 1300],
        "net_block": [400, 420], "cwip": [0, 0], "investments": [100, 125], "other_assets": [500, 755],
        "receivables": [200, 360], "inventory": [150, 200], "cash": [100, 120],
        "cfo": [90, 40], "cfi": [-60, -60], "cff": [-20, 40],
    },
    index=["2024-03", "2025-03"],
)


def test_beneish_indices_by_hand():
    b = f.beneish(TOY).iloc[1]
    assert math.isclose(b.DSRI, (360 / 1200) / (200 / 1000))           # 1.5
    assert math.isclose(b.GMI, 0.4 / 0.4)                               # 1.0
    assert math.isclose(b.AQI, (1 - 1100 / 1300) / (1 - 850 / 1000))    # 1.0256
    assert math.isclose(b.SGI, 1.2)
    assert math.isclose(b.DEPI, (40 / 440) / (40 / 460))
    assert math.isclose(b.SGAI, (110 / 1200) / (100 / 1000))
    assert math.isclose(b.LVGI, (660 / 1300) / (500 / 1000))
    assert math.isclose(b.TATA, 100 / 1300)
    m = (-4.84 + 0.920 * 1.5 + 0.528 * 1.0 + 0.404 * b.AQI + 0.892 * 1.2 + 0.115 * b.DEPI
         - 0.172 * b.SGAI + 4.679 * (100 / 1300) - 0.327 * b.LVGI)
    assert math.isclose(b.M, m)
    assert b.M_flag == 1.0            # above -1.78


def test_first_year_is_missing_not_zero():
    b = f.beneish(TOY).iloc[0]
    assert np.isnan(b.M) and np.isnan(b.M_flag)


def test_montier_counts():
    c = f.montier(TOY).iloc[1]
    # gap 10 -> 100 widens; DSO up; DSI 150/600 -> 200/720 up; other CA/sales 0.10 -> 0.125 up;
    # dep/PPE 0.10 -> 0.0952 down; asset growth 30% > 10%  => all six
    assert c.C == 6


def test_altman_em():
    z = f.altman_em(TOY).iloc[1]
    x1 = (680 - 360) / 1300
    x2 = 540 / 1300
    x3 = 220 / 1300
    x4 = 640 / 660
    assert math.isclose(z.Z, 3.25 + 6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * x4)


def test_accruals_and_cash():
    a = f.accruals(TOY).iloc[1]
    assert math.isclose(a.sloan, 100 / 1150)
    assert math.isclose(a.cfo_ebitda, 40 / 260)


def test_dechow_probability_bounds():
    # ch_cs and ch_roa need two prior years, so year 2 of a 2-year frame is NaN
    assert np.isnan(f.dechow(TOY).iloc[1].prob)
    three = pd.concat([TOY.iloc[[0]].rename(index={"2024-03": "2023-03"}) * 0.9, TOY])
    d = f.dechow(three).iloc[2]
    assert 0 < d.prob < 1
    assert math.isclose(d.F, d.prob / 0.0037)
    assert d.issue == 1.0


def test_benford_perfect_and_skewed():
    # 1000 numbers drawn exactly in Benford proportions -> MAD ~ 0
    vals = []
    for k, p in enumerate(f.BENFORD_P, start=1):
        vals += [k * 10 + 0.5] * round(p * 1000)
    r = f.benford(vals)
    assert r["mad"] < 0.002 and r["verdict"] == "Close conformity"
    skew = f.benford([5, 55, 555, 5.5] * 100)
    assert skew["verdict"] == "Nonconformity" and skew["ks_reject"]


def test_missing_column_gives_nan():
    df = TOY.drop(columns=["selling_admin"])
    assert np.isnan(f.beneish(df).iloc[1].SGAI)


def test_priority_index_runs_and_bands():
    from engine import priority as pr
    three = pd.concat([TOY.iloc[[0]].rename(index={"2024-03": "2023-03"}) * 0.9, TOY])
    s = pr.score_company(three)
    last = s.iloc[-1]
    assert 0 <= last.LAPI <= 100
    assert last.band in {"Low", "Elevated", "High", "Very high"}
    assert pr.piecewise(1.465, pr.PARAMS["DSRI"][1]) == 60
    assert pr.piecewise(5.85, pr.PARAMS["z"][1]) == 0      # descending breakpoints
    assert pr.blend([20, 80]) == 0.6 * 50 + 0.4 * 80
    assert pr.top_areas(last)[0][1] >= pr.top_areas(last)[-1][1]
