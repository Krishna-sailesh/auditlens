"""Live data from Yahoo Finance (yfinance), mapped to the engine's standard fields.

Two refresh speeds, because the data itself moves at two speeds:
  * market data (price, market cap, 1-year range): fetched every 60 seconds
  * annual statements: fetched at most once an hour (they change only when
    a company files results)

Yahoo is an unofficial source. Every fetch records what came back and what was
missing, so the dashboard can say so instead of showing a silent zero.
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta

import numpy as np
import pandas as pd

IST = timezone(timedelta(hours=5, minutes=30))

# Yahoo row label(s) -> our field; first label found wins
YAHOO_MAP = {
    "sales": ["Total Revenue", "Operating Revenue"],
    "raw_material": ["Cost Of Revenue", "Reconciled Cost Of Revenue"],
    "selling_admin": ["Selling General And Administration", "Selling And Marketing Expense"],
    "employee": ["Salaries And Wages"],
    "other_income": ["Other Non Operating Income Expenses", "Other Income Expense"],
    "depreciation": ["Reconciled Depreciation", "Depreciation And Amortization In Income Statement", "Depreciation Amortization Depletion"],
    "interest": ["Interest Expense", "Interest Expense Non Operating"],
    "pbt": ["Pretax Income"],
    "tax": ["Tax Provision"],
    "net_profit": ["Net Income", "Net Income Common Stockholders"],
    "total_assets": ["Total Assets"],
    "receivables": ["Accounts Receivable", "Receivables", "Gross Accounts Receivable"],
    "inventory": ["Inventory"],
    "cash": ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"],
    "net_block": ["Net PPE"],
    "cwip": ["Construction In Progress"],
    "investments": ["Investments And Advances", "Long Term Equity Investment", "Investmentin Financial Assets"],
    "borrowings": ["Total Debt"],
    "_total_liabilities": ["Total Liabilities Net Minority Interest"],
    "_equity": ["Stockholders Equity", "Common Stock Equity"],
    "equity_capital": ["Common Stock", "Capital Stock"],
    "cfo": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
    "cfi": ["Investing Cash Flow", "Cash Flow From Continuing Investing Activities"],
    "cff": ["Financing Cash Flow", "Cash Flow From Continuing Financing Activities"],
}
CRORE = 1e7


def _pick(stmts: list[pd.DataFrame], labels: list[str]) -> pd.Series | None:
    for st in stmts:
        if st is None or st.empty:
            continue
        for lab in labels:
            if lab in st.index:
                return pd.to_numeric(st.loc[lab], errors="coerce")
    return None


def to_frame(income: pd.DataFrame, balance: pd.DataFrame, cashflow: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Map Yahoo's three statements to the standard frame (Rs crore, oldest year first)."""
    stmts = [income, balance, cashflow]
    cols = {}
    missing = []
    for field, labels in YAHOO_MAP.items():
        s = _pick(stmts, labels)
        if s is None:
            missing.append(field)
            continue
        cols[field] = s / CRORE
    if not cols:
        return pd.DataFrame(), missing
    df = pd.DataFrame(cols)
    df.index = pd.to_datetime(df.index).strftime("%Y-%m")
    df = df.sort_index()
    df = df.loc[df.notna().sum(axis=1) >= 5]  # drop Yahoo's near-empty stub years
    # Derive the Screener-style lines the engine expects
    if "_equity" in df:
        cap = df["equity_capital"] if "equity_capital" in df else 0
        df["reserves"] = df["_equity"] - cap
    if "_total_liabilities" in df:
        debt = df["borrowings"] if "borrowings" in df else 0
        df["other_liabilities"] = df["_total_liabilities"] - debt
    known = [c for c in ["net_block", "cwip", "investments"] if c in df]
    if "total_assets" in df:
        df["other_assets"] = df["total_assets"] - df[known].fillna(0).sum(axis=1)
    for c in ["change_inventory", "power_fuel", "other_mfr"]:
        df[c] = 0.0  # Yahoo gives one cost-of-revenue line; it sits in raw_material
    if "_equity" in df:
        df["book_equity"] = df["_equity"]
    df = df.drop(columns=[c for c in df.columns if c.startswith("_")])
    return df, missing


def fx_to_inr(currency: str) -> float:
    """Live rate to convert a reporting currency into rupees (1.0 for INR)."""
    if not currency or currency.upper() == "INR":
        return 1.0
    import yfinance as yf
    rate = yf.Ticker(f"{currency.upper()}INR=X").fast_info.get("lastPrice")
    return float(rate) if rate else np.nan


def fetch_statements(ticker: str) -> dict:
    import yfinance as yf
    t = yf.Ticker(ticker)
    frame, missing = to_frame(t.income_stmt, t.balance_sheet, t.cashflow)
    name, currency = None, "INR"
    try:
        info = t.info
        name = info.get("longName")
        currency = info.get("financialCurrency") or "INR"
    except Exception:
        pass
    fx = 1.0
    if currency.upper() != "INR" and not frame.empty:
        # Some Indian companies (e.g. Infosys) file their Yahoo statements in US dollars.
        # Ratios are scale-free, but rupee amounts and price/book need rupees.
        fx = fx_to_inr(currency)
        if np.isfinite(fx):
            frame = frame * fx
    return {"frame": frame, "missing": missing, "name": name or ticker, "currency": currency, "fx": fx,
            "fetched": datetime.now(IST).strftime("%d %b %Y, %H:%M IST")}


def fetch_market(ticker: str) -> dict:
    import yfinance as yf
    t = yf.Ticker(ticker)
    fi = t.fast_info
    hist = t.history(period="1y", interval="1d")
    out = {
        "price": float(fi.get("lastPrice", np.nan) or np.nan),
        "prev_close": float(fi.get("previousClose", np.nan) or np.nan),
        "market_cap_cr": float(fi.get("marketCap", np.nan) or np.nan) / CRORE,
        "year_high": float(fi.get("yearHigh", np.nan) or np.nan),
        "year_low": float(fi.get("yearLow", np.nan) or np.nan),
        "history": hist["Close"] if not hist.empty else pd.Series(dtype=float),
        "fetched": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
    }
    return out


def market_signals(mkt: dict, frame: pd.DataFrame) -> dict:
    """Signals an auditor reads from the market: price stress and value vs book."""
    sig = {}
    p, hi = mkt.get("price"), mkt.get("year_high")
    sig["drawdown_from_52w_high"] = (p / hi - 1) if p and hi else np.nan
    if p and mkt.get("prev_close"):
        sig["day_change"] = p / mkt["prev_close"] - 1
    h = mkt.get("history")
    if h is not None and len(h) > 20:
        r = np.log(h).diff().dropna()
        sig["volatility_1y"] = float(r.std() * np.sqrt(252))
    if not frame.empty and "reserves" in frame:
        last = frame.iloc[-1]
        book = last.get("book_equity", np.nan)
        if not np.isfinite(book):
            book = last.get("equity_capital", np.nan) + last.get("reserves", np.nan)
        sig["price_to_book"] = mkt["market_cap_cr"] / book if np.isfinite(book) and book > 0 else np.nan
        tl = last.get("borrowings", 0) + last.get("other_liabilities", 0)
        # Altman's original X4 uses market value of equity: a live input
        sig["mkt_equity_to_liabilities"] = mkt["market_cap_cr"] / tl if tl else np.nan
    return sig
