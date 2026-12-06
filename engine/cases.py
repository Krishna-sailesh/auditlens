"""Backtest sample: Indian accounting-fraud / audit-failure cases and clean sector peers.

decision_fy = the last annual accounts an auditor would have planned from before the
event became public. Event descriptions are summaries of widely reported facts; the
report's annexure lists the public sources.
"""
CASES = [
    # case file, decision FY, event date, what happened, peer file
    {"case": "Kwality", "fy": "2017-03", "event": "2018-03", "what": "Bank-fraud complaint over fictitious receivables/sales; lenders' default", "area": "Receivables",
     "peer": "Hatsun Agro", "sector": "Dairy"},
    {"case": "Amtek Auto", "fy": "2014-09", "event": "2015-08", "what": "Loss on write-offs, rating cut, default; related-party questions", "area": "Borrowings & going concern",
     "peer": "Bharat Forge", "sector": "Auto components"},
    {"case": "Vakrangee", "fy": "2018-03", "event": "2018-07", "what": "Statutory auditor (PwC) resigned citing information not provided", "area": "Revenue",
     "peer": "CMS Info Systems", "sector": "Assisted-service / fintech outlets"},
    {"case": "PC Jeweller", "fy": "2018-03", "event": "2018-05", "what": "Statutory auditor (Deloitte) resigned; inventory and gold-loan concerns", "area": "Inventory",
     "peer": "Titan Company", "sector": "Jewellery"},
    {"case": "Brightcom Group", "fy": "2022-03", "event": "2022-08", "what": "SEBI interim order: misstated profits, fictitious capex and fund routing", "area": "Fixed assets & capex",
     "peer": "Affle 3i", "sector": "Ad-tech"},
    {"case": "Sintex Inds", "fy": "2018-03", "event": "2019-06", "what": "Debt default; later forensic audit flagged diversion of funds", "area": "Borrowings & going concern",
     "peer": "Supreme Inds", "sector": "Plastics / textiles"},
    {"case": "Infosys", "fy": "2019-03", "event": "2019-10", "what": "Whistleblower letter on accounting; probe found no wrongdoing (false-alarm test)", "area": "Revenue",
     "peer": "Wipro", "sector": "IT services", "clean": True},
]
