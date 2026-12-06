# AuditLens: audit-risk planning for statutory auditors

**Live dashboard:** https://auditlens-risk.streamlit.app

AuditLens helps an audit partner decide **which client needs attention, which accounts to test hardest, and how to respond**
(standard plan, targeted testing, forensic specialists, or reconsidering the engagement). It turns forensic-accounting models
into the **Line-Item Audit Priority Index (LAPI)**: a 0–100 risk score for each of eight account areas, plus an overall score.

## What's inside

The dashboard is laid out like an audit binder, with sections indexed A to D as working-paper references:

| Section | What it shows |
|---|---|
| A. Engagement book | Every client in the chosen sector ranked by LAPI on a banded risk scale (with last year's position), an exceptions list of the strongest signals and market flags, and an account-area heatmap |
| B. Client file | LAPI, band and engagement response; a risk ledger of the eight account areas with the three to test first ticked; live share-price signals (refresh every 60 s); reasons, trend, forensic models, Benford test and a downloadable planning memo |
| C. Fraud-case backtest | Six Indian accounting-failure cases against clean sector peers, plus Infosys 2019 as a false-alarm test |
| D. Method | Formulas, breakpoints, account areas and the Standards on Auditing, proxies and scope |

The interface is a single HTML page (`ui/app.html`) drawn from JSON built by `engine/payload.py`, so every number on screen
comes from the same tested engine.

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
pytest -q                        # 13 tests: models checked against hand-worked numbers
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
engine/payload.py      JSON for the interface
ui/app.html            the interface (HTML, CSS, JavaScript)
data/screener/         Screener.in exports
tests/                 unit tests
```

## Limitations

Public statements are condensed, so some inputs are proxies (listed in the app's Method page). The backtest has seven cases chosen
knowing the outcome, and the band cut-offs were set on that sample. LAPI is a planning signal for where to look, not a finding of fraud.
Banks, NBFCs and insurers are out of scope.
