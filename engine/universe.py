"""Companies the live monitor offers, by sector (NSE tickers on Yahoo Finance).

Banks, NBFCs and insurers are left out on purpose: Beneish, Dechow and Altman
were built on non-financial companies and mislead on lenders' balance sheets.
"""
SECTORS = {
    "IT services": {"Infosys": "INFY.NS", "TCS": "TCS.NS", "Wipro": "WIPRO.NS", "HCLTech": "HCLTECH.NS", "Tech Mahindra": "TECHM.NS"},
    "Jewellery & lifestyle": {"Titan": "TITAN.NS", "Kalyan Jewellers": "KALYANKJIL.NS", "PC Jeweller": "PCJEWELLER.NS", "Senco Gold": "SENCO.NS"},
    "Auto components": {"Bharat Forge": "BHARATFORG.NS", "Samvardhana Motherson": "MOTHERSON.NS", "Bosch": "BOSCHLTD.NS", "Sona BLW": "SONACOMS.NS"},
    "Plastics & pipes": {"Supreme Industries": "SUPREMEIND.NS", "Astral": "ASTRAL.NS", "Finolex Industries": "FINPIPE.NS"},
    "Dairy & foods": {"Hatsun Agro": "HATSUN.NS", "Nestle India": "NESTLEIND.NS", "Britannia": "BRITANNIA.NS"},
    "Digital & ad-tech": {"Affle 3i": "AFFLE.NS", "Info Edge": "NAUKRI.NS", "Vakrangee": "VAKRANGEE.NS", "CMS Info Systems": "CMSINFO.NS"},
    "Pharma": {"Sun Pharma": "SUNPHARMA.NS", "Cipla": "CIPLA.NS", "Dr Reddy's": "DRREDDY.NS", "Lupin": "LUPIN.NS"},
    "Capital goods & EPC": {"Larsen & Toubro": "LT.NS", "Siemens": "SIEMENS.NS", "ABB India": "ABB.NS", "Thermax": "THERMAX.NS"},
}

# Screener snapshots shipped in data/screener (used for the backtest, and as a
# fallback when Yahoo can't be reached): company -> file stem
SNAPSHOTS = {
    "Infosys": "Infosys", "Wipro": "Wipro", "Titan": "Titan Company", "PC Jeweller": "PC Jeweller",
    "Bharat Forge": "Bharat Forge", "Supreme Industries": "Supreme Inds", "Hatsun Agro": "Hatsun Agro",
    "Affle 3i": "Affle 3i", "Vakrangee": "Vakrangee", "CMS Info Systems": "CMS Info Systems",
}
