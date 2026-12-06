"""Read a Screener.in "Export to Excel" workbook (its "Data Sheet" tab) into the
standard annual frame used by engine.forensics.

Screener lays the sheet out as labelled blocks (PROFIT & LOSS, Quarters,
BALANCE SHEET, CASH FLOW, PRICE) each starting with a "Report Date" row. Rows
are matched by label, not position, so a reordered export still parses.
"""
from __future__ import annotations

from pathlib import Path

import openpyxl
import pandas as pd

LABELS = {
    "PROFIT & LOSS": {
        "sales": "sales", "raw material cost": "raw_material", "change in inventory": "change_inventory",
        "power and fuel": "power_fuel", "other mfr. exp": "other_mfr", "employee cost": "employee",
        "selling and admin": "selling_admin", "other expenses": "other_exp", "other income": "other_income",
        "depreciation": "depreciation", "interest": "interest", "profit before tax": "pbt", "tax": "tax",
        "net profit": "net_profit", "dividend amount": "dividend",
    },
    "BALANCE SHEET": {
        "equity share capital": "equity_capital", "reserves": "reserves", "borrowings": "borrowings",
        "other liabilities": "other_liabilities", "total": "total_assets", "net block": "net_block",
        "capital work in progress": "cwip", "investments": "investments", "other assets": "other_assets",
        "receivables": "receivables", "inventory": "inventory", "cash & bank": "cash",
        "no. of equity shares": "shares",
    },
    "CASH FLOW": {
        "cash from operating activity": "cfo", "cash from investing activity": "cfi",
        "cash from financing activity": "cff",
    },
}
SECTIONS = {"meta", "profit & loss", "quarters", "balance sheet", "cash flow", "price", "derived"}
META = {"company name": "company", "current price": "price", "market capitalization": "market_cap",
        "number of shares": "shares_meta", "face value": "face_value"}


def _norm(s) -> str:
    return str(s or "").strip().lower().rstrip(":").replace("\xa0", " ")


def _label_key(label: str, mapping: dict) -> str | None:
    lab = _norm(label)
    for k, v in mapping.items():
        if lab == k or lab.startswith(k):
            return v
    return None


def read_screener(path: str | Path) -> tuple[pd.DataFrame, dict]:
    """Return (annual frame indexed 'YYYY-MM', meta dict)."""
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb["Data Sheet"] if "Data Sheet" in wb.sheetnames else wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    meta, section, dates, data = {}, None, None, {}
    for r in rows:
        if not r or r[0] is None:
            continue
        head = _norm(r[0])
        if head in SECTIONS:
            section = head.upper()
            dates = None
            continue
        if section in (None, "META"):
            key = META.get(head)
            if key:
                meta[key] = r[1]
            continue
        if head == "report date":
            dates = [d for d in r[1:]]
            continue
        sec = next((s for s in LABELS if s == section), None)
        if sec is None or dates is None:
            continue
        key = _label_key(head, LABELS[sec])
        if key is None or key in data and sec == "BALANCE SHEET" and key == "total_assets":
            # balance sheet has two "Total" rows (liabilities, assets); they're equal, keep the first
            continue
        for d, v in zip(dates, r[1:]):
            if d is None:
                continue
            label = pd.Timestamp(d).strftime("%Y-%m")
            data.setdefault(key, {})[label] = v
    frame = pd.DataFrame(data).sort_index()
    frame = frame.apply(pd.to_numeric, errors="coerce")
    return frame, meta


def balance_check(frame: pd.DataFrame) -> pd.Series:
    """Assets side total minus the sum of asset lines (should be ~0)."""
    parts = ["net_block", "cwip", "investments", "other_assets"]
    return frame["total_assets"] - frame[parts].sum(axis=1, min_count=1)
