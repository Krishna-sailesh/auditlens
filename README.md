# AuditLens: audit-risk planning for statutory auditors

**Live dashboard:** https://auditlens-iimranchi.streamlit.app

AuditLens helps an audit partner decide **which client needs attention, which accounts to test hardest, and how to respond**
(standard plan, targeted testing, forensic specialists, or reconsidering the engagement). It turns forensic-accounting models
into the **Line-Item Audit Priority Index (LAPI)**: a 0–100 risk score for each of eight account areas, plus an overall score.

Built for the *Financial Statement Analysis and Forensic Auditing* (FSAFA) Working-with-AI project, IIM Ranchi.

## What's inside

| View | What it shows |
|---|---|
| Client risk monitor | LAPI, risk band, engagement response, top-3 account areas with reasons, live share-price signals (refresh every 60 s), area heatmap by year, forensic model table, Benford test, downloadable planning memo |
| Sector portfolio | Every client in a sector ranked by LAPI, with an account-area heatmap |
| Backtest on fraud cases | Six Indian accounting-fraud / audit-failure cases vs clean sector peers, plus Infosys 2019 as a false-alarm test |
| Method & data | Formulas, breakpoints, proxies, data sources and limitations |

## Models

Beneish M-score (8 indices), Dechow F-score, Montier C-score, Sloan accruals, 3-year CFO/EBITDA, Altman Z'' (emerging markets),
interest cover, borrowing growth vs sales growth, Benford's first-digit test. Each output is scored 0–100 against published cut-offs,
grouped into account areas (area = 0.6 × mean + 0.4 × worst signal), then combined into LAPI (0.6 × mean + 0.4 × worst area).

## Data

* **Live:** Yahoo Finance through `yfinance`. Prices and market cap refresh every 60 seconds; annual statements are re-checked hourly
  and change only when a company files results.
* **Backtest and fallback:** Screener.in Excel exports in `data/screener/` (about ten years per company).

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q                        # 11 tests: models checked against hand-worked numbers
streamlit run app.py
```

## Layout

```
app.py                 Streamlit dashboard
engine/forensics.py    forensic models (Beneish, Dechow, Montier, Sloan, Altman, Benford)
engine/priority.py     LAPI: signal breakpoints, account areas, bands
engine/memo.py         audit planning memo (procedures and Standards on Auditing)
engine/live.py         Yahoo Finance mapping and market signals
engine/screener.py     Screener.in export reader
engine/cases.py        backtest cases and peers
engine/universe.py     sectors and tickers in the live monitor
data/screener/         Screener.in exports
tests/                 unit tests
```

## Limitations

Public statements are condensed, so some inputs are proxies (listed in the app's Method page). The backtest has seven cases chosen
knowing the outcome, and the band cut-offs were set on that sample. LAPI is a planning signal for where to look, not a finding of fraud.
Banks, NBFCs and insurers are out of scope.
