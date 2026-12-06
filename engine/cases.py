"""Backtest sample: Indian accounting-fraud, audit-failure and governance cases, with clean sector peers.

Rule for the scored year: the latest financial year that had ENDED before the problem became
public (the accounts an auditor would have been planning or auditing at that point).
"area" = the account area where the problem lay, or None where it was not one account.
Sources for each event are listed in the project report.
"""
CASES = [
    {"case": "Kwality", "fy": "2017-03", "event": "2018-03",
     "what": "Defaults from early 2018; banks later alleged inflated receivables, sham related-party sales and diversion (CBI case, 2020)",
     "area": "Receivables", "peer": "Hatsun Agro", "sector": "Dairy"},
    {"case": "Amtek Auto", "fy": "2014-09", "event": "2015-08",
     "what": "Rating suspended in Aug 2015, then an Rs 800 crore bond default; debt-funded acquisitions",
     "area": "Borrowings & going concern", "peer": "Bharat Forge", "sector": "Auto components"},
    {"case": "Vakrangee", "fy": "2018-03", "event": "2018-04",
     "what": "Statutory auditor (Price Waterhouse) resigned before signing FY2018, citing information not provided",
     "area": "Revenue", "peer": "CMS Info Systems", "sector": "Assisted services and fintech outlets"},
    {"case": "PC Jeweller", "fy": "2018-03", "event": "2018-07",
     "what": "Share collapse in 2018; buyback withdrawn after an undisclosed lender objection; SEBI insider-trading order",
     "area": None, "peer": "Titan Company", "sector": "Jewellery"},
    {"case": "Brightcom Group", "fy": "2023-03", "event": "2023-04",
     "what": "SEBI interim order: overstated profits and misstated (over-capitalised) intangible assets",
     "area": "Fixed assets & capex", "peer": "Affle 3i", "sector": "Ad-tech"},
    {"case": "Sintex Inds", "fy": "2019-03", "event": "2019-06",
     "what": "Debenture default in June 2019; lenders later reported diversion of funds",
     "area": "Borrowings & going concern", "peer": "Supreme Inds", "sector": "Textiles and plastics"},
    {"case": "Infosys", "fy": "2019-03", "event": "2019-10",
     "what": "Whistleblower complaint on accounting; audit committee found it substantially without merit (false-alarm test)",
     "area": None, "peer": "Wipro", "sector": "IT services", "clean": True},
]
