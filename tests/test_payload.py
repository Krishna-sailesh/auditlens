"""The interface only lays out numbers the engine computed."""
from pathlib import Path

from engine import payload as pl
from engine import priority as pr
from engine.cases import CASES
from engine.screener import read_screener

SNAP = Path(__file__).resolve().parents[1] / "data" / "screener"


def test_company_payload_matches_engine():
    f, _ = read_screener(SNAP / "PC Jeweller.xlsx")
    c = pl.company("PC Jeweller", "PCJEWELLER.NS", "Jewellery", {"frame": f, "source": "test", "asof": "", "live": False}, None)
    s = pr.score_company(f)
    last = c["years"][-1]
    assert round(s.loc[last, "LAPI"], 1) == c["byYear"][last]["lapi"]
    assert len(c["byYear"][last]["top"]) == 3


def test_backtest_summary():
    bt = pl.backtest(CASES, lambda stem: pr.score_company(read_screener(SNAP / f"{stem}.xlsx")[0]))
    assert bt["summary"]["high"] == 5 and bt["summary"]["n"] == 6
