#!/usr/bin/env python3
"""Point thegasmap.com's state table at the xynurse/thegasmap-data feed.

Usage: python3 patch_site.py IN.html OUT.html
Every replacement must match exactly the expected number of times, or nothing
is written. Safe to run on an already patched file (it reports and exits 0).
"""
import sys

src, dst = sys.argv[1], sys.argv[2]
html = open(src, encoding="utf-8").read()

if "xynurse/thegasmap-data" in html:
    print("already patched")
    open(dst, "w", encoding="utf-8").write(html)
    sys.exit(0)

EDITS = [
    # 1) Data source list: our own feed first, the old archive kept as a backup.
    ("""// 1) State table. AAA's Daily Fuel Gauge state averages, mirrored every
    //    morning into a CSV by the open AAAGas project on GitHub. GitHub raw
    //    sends Access-Control-Allow-Origin: *, so the browser fetches it
    //    directly with no proxy. Values match AAA to the fourth decimal and the
    //    archive has run daily since November 2024, which also gives the chart
    //    real day-by-day history for every grade. jsDelivr mirrors the same
    //    file as a backup.
    const STATE_ARCHIVE_SOURCES = [
      "https://raw.githubusercontent.com/jgreathouse9/AAAGas/main/Prices/MasterGas.csv",
      "https://cdn.jsdelivr.net/gh/jgreathouse9/AAAGas@main/Prices/MasterGas.csv"
    ];""",
     """// 1) State table. Our own feed, github.com/xynurse/thegasmap-data, rebuilt
    //    by GitHub Actions three times a day. Same CSV layout as the AAAGas
    //    archive (plus a Source column the parser ignores). Days with a full
    //    AAA table are AAA as published; since AAA began blocking automated
    //    readers in December 2026, newer days are GasBuddy state averages
    //    calibrated to AAA (about 1 cent median error in backtests). GitHub
    //    raw sends Access-Control-Allow-Origin: *, so no proxy is needed.
    //    jsDelivr mirrors it; the original AAAGas archive stays as a last
    //    resort. The loader keeps whichever answer has the newest day.
    const STATE_ARCHIVE_SOURCES = [
      "https://raw.githubusercontent.com/xynurse/thegasmap-data/main/Prices/MasterGas.csv",
      "https://cdn.jsdelivr.net/gh/xynurse/thegasmap-data@main/Prices/MasterGas.csv",
      "https://raw.githubusercontent.com/jgreathouse9/AAAGas/main/Prices/MasterGas.csv"
    ];""", 1),
    # 2) FAQ answer, both the visible copy and the structured-data copy.
    ("This page pulls the state table fresh each time you load it, from a daily archive of AAA's data that has run since November 2024.",
     "This page pulls the state table fresh each time you load it, from a daily archive that has run since November 2024. AAA began blocking automated readers in December 2026, so newer days use GasBuddy's daily state averages calibrated to AAA, typically within a cent or two, with mid-grade, premium and diesel estimated from each state's recent AAA spreads.", 2),
    # 3) Footer source line.
    ("""read from the open <a href="https://github.com/jgreathouse9/AAAGas" rel="noopener noreferrer">AAAGas daily archive</a>.
      </p>""",
     """read from the open <a href="https://github.com/xynurse/thegasmap-data" rel="noopener noreferrer">thegasmap daily archive</a>, which uses <a href="https://github.com/nathanqthai/gas_prices" rel="noopener noreferrer">GasBuddy</a> averages calibrated to AAA on days AAA is unavailable.
      </p>""", 1),
    # 4) Structured data: the dataset download now points at the live feed.
    ('''"name": "AAA state averages, daily archive since November 2024 (AAAGas project)",
          "contentUrl": "https://github.com/jgreathouse9/AAAGas"
        }''',
     '''"name": "U.S. state gas price averages, daily since November 2024 (AAA, GasBuddy calibrated to AAA)",
          "contentUrl": "https://raw.githubusercontent.com/xynurse/thegasmap-data/main/Prices/MasterGas.csv"
        }''', 1),
]

for old, new, n in EDITS:
    found = html.count(old)
    if found != n:
        sys.exit(f"expected {n} match(es), found {found}: {old[:70]!r}")
    html = html.replace(old, new)

for bad in ("\u2014",):
    if bad in html:
        sys.exit("em dash found; refusing to write")

open(dst, "w", encoding="utf-8").write(html)
print(f"patched {len(EDITS)} edits -> {dst} ({len(html)} chars)")
