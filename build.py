#!/usr/bin/env python3
"""Daily U.S. state gas price feed for thegasmap.com.

Writes Prices/MasterGas.csv in the AAAGas layout the site already reads
(State,Regular,Mid-Grade,Premium,Diesel,Date) plus a Source column, and
status.json with health details.

How each day is filled, best source first:
  AAA        A full AAA state table from an open AAA archive. Used as is.
  GasBuddy   AAA blocks automated readers since late 2026, so newer days use
             GasBuddy's daily state averages for regular, shifted by each
             state's typical AAA minus GasBuddy gap over the last 14 days both
             were available (backtest: median error about 1 cent). Mid-grade
             and premium add each state's recent AAA spread over regular
             (about 1 cent). Diesel scales the last AAA diesel price by the
             change in EIA's weekly regional diesel average (about 6 to 9
             cents). Rows say which method produced them.

Python standard library only, so nothing breaks when the runner image moves
on. Days already written are kept even if a source later disappears.
"""
import csv, collections, datetime as dt, io, json, os, re, statistics as st
import subprocess, sys, tempfile, urllib.request

OUT = "Prices/MasterGas.csv"
STATUS = "status.json"
UA = "thegasmap-data/1.0 (+https://thegasmap.com)"
STALE_DAYS = 2           # open an issue and fail the run beyond this
MIN_STATES = 45          # a day counts only with (nearly) the full table
CAL_DAYS = 14            # overlap days used for the GasBuddy correction

STATES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC",
    "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL",
    "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
    "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
    "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR",
    "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD",
    "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA",
    "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}
NAMES = {c: n for n, c in STATES.items()}

# EIA weekly retail diesel series by region (PADD), and the region per state.
EIA_DIESEL = {"P1A": "R1X", "P1B": "R1Y", "P1C": "R1Z", "P2": "R20", "P3": "R30",
              "P4": "R40", "P5X": "R5XCA", "CA": "SCA"}
REGION = {}
for _r, _s in (("P1A", "CT ME MA NH RI VT"), ("P1B", "DE DC MD NJ NY PA"),
               ("P1C", "FL GA NC SC VA WV"),
               ("P2", "IL IN IA KS KY MI MN MO NE ND SD OH OK TN WI"),
               ("P3", "AL AR LA MS NM TX"), ("P4", "CO ID MT UT WY"),
               ("P5X", "AK AZ HI NV OR WA"), ("CA", "CA")):
    for _c in _s.split():
        REGION[_c] = _r

log = []
def note(msg):
    print(msg, flush=True)
    log.append(msg)

def get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")

def money(s):
    try:
        v = float(str(s).replace("$", "").strip())
    except ValueError:
        return None
    return v if 1 < v < 15 else None

def full(days):
    return {d: t for d, t in days.items() if len(t) >= MIN_STATES}

# ---------------------------------------------------------------- sources
def aaa_aaagas():
    txt = get("https://raw.githubusercontent.com/jgreathouse9/AAAGas/main/Prices/MasterGas.csv")
    out = collections.defaultdict(dict)
    for r in csv.DictReader(io.StringIO(txt)):
        c = STATES.get((r.get("State") or "").strip())
        v = [money(r.get(k)) for k in ("Regular", "Mid-Grade", "Premium", "Diesel")]
        if c and all(v) and re.match(r"^\d{4}-\d\d-\d\d$", r.get("Date") or ""):
            out[r["Date"]][c] = v
    return full(out)

def aaa_tracker():
    txt = get("https://raw.githubusercontent.com/Austinbrowns/american-gas-tracker/main/data/history.csv")
    out = collections.defaultdict(dict)
    for r in csv.DictReader(io.StringIO(txt)):
        c = r.get("item_id")
        v = [money(r.get(k)) for k in ("regular_usd_per_gallon", "midgrade_usd_per_gallon",
                                       "premium_usd_per_gallon", "diesel_usd_per_gallon")]
        if c in NAMES and all(v) and re.match(r"^\d{4}-\d\d-\d\d$", r.get("date") or ""):
            out[r["date"]][c] = v
    return full(out)

def gasbuddy(since):
    """Daily GasBuddy state averages (regular) from the open nathanqthai/gas_prices archive."""
    tmp = tempfile.mkdtemp()
    def git(*a):
        subprocess.run(["git", *a], cwd=tmp, check=True, capture_output=True, timeout=300)
    git("clone", "--quiet", "--depth", "1", "--filter=blob:none", "--sparse",
        "https://github.com/nathanqthai/gas_prices", "gb")
    subprocess.run(["git", "sparse-checkout", "set", "prices/national"],
                   cwd=os.path.join(tmp, "gb"), check=True, capture_output=True, timeout=300)
    folder = os.path.join(tmp, "gb", "prices", "national")
    out = {}
    for f in sorted(os.listdir(folder)):          # sorted, so the last file of a day wins
        d = f[:10]
        if d < since:
            continue
        day = {}
        with open(os.path.join(folder, f), newline="") as fh:
            for r in csv.reader(fh):
                if len(r) >= 3 and r[0] in NAMES:
                    v = money(r[2])
                    if v:
                        day[r[0]] = v
        if len(day) >= MIN_STATES:
            out[d] = day
    return out

def eia_diesel():
    out = {}
    for reg, code in EIA_DIESEL.items():
        t = get(f"https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=EMD_EPD2D_PTE_{code}_DPG&f=W")
        t = t.replace("&nbsp;", " ")
        s = {}
        for row in re.findall(r"<tr>(.*?)</tr>", t, re.S):
            ym = re.search(r"class='B6'>\s*(\d{4})-(\w{3})", row)
            if not ym:
                continue
            y = int(ym.group(1))
            for md, v in re.findall(r"class='B5'>\s*(\d\d/\d\d)\s*</td>\s*<td class='B3'>\s*([\d.]+)", row):
                m, d = map(int, md.split("/"))
                yy = y - 1 if (ym.group(2) == "Jan" and m == 12) else y
                s[dt.date(yy, m, d).isoformat()] = float(v)
        if len(s) < 50:
            raise RuntimeError(f"EIA {code}: only {len(s)} weeks parsed")
        out[reg] = s
    return out

def try_source(name, fn, *a):
    try:
        v = fn(*a)
        if v and isinstance(next(iter(v.values())), dict) and fn is eia_diesel:
            last = max(max(s) for s in v.values())
            note(f"source {name}: ok, {len(v)} regions, latest week {last}")
        else:
            last = max(v) if v else None
            note(f"source {name}: ok, {len(v)} days, latest {last}")
        return v, {"ok": True, "days": len(v), "latest": last}
    except Exception as e:  # one dead source must never stop the run
        note(f"source {name}: FAILED {type(e).__name__}: {e}")
        return {}, {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}

# ---------------------------------------------------------------- build
def week_value(series, d):
    keys = [k for k in series if k <= d]
    return series[max(keys)] if keys else None

def main():
    health = {}
    a1, health["aaa_aaagas"] = try_source("AAAGas", aaa_aaagas)
    a2, health["aaa_tracker"] = try_source("american-gas-tracker", aaa_tracker)
    aaa = dict(a2)
    aaa.update(a1)                                 # AAAGas wins on shared days
    for d, t in a2.items():                        # fill states one archive missed
        for c, v in t.items():
            aaa[d].setdefault(c, v)

    # Existing feed: never lose a day already published.
    rows = {}                                      # (date, code) -> (r, m, p, d, source)
    if os.path.exists(OUT):
        for r in csv.DictReader(open(OUT, newline="")):
            c = STATES.get(r["State"])
            v = [money(r[k]) for k in ("Regular", "Mid-Grade", "Premium", "Diesel")]
            if c and all(v):
                rows[(r["Date"], c)] = (*v, r.get("Source") or "AAA")
    for d, t in aaa.items():
        for c, v in t.items():
            rows[(d, c)] = (*v, "AAA")

    aaa_dates = sorted(aaa) or sorted({d for (d, _), v in rows.items() if v[4] == "AAA"})
    if not aaa_dates:
        note("no AAA history at all; nothing to calibrate against")
        return finish(rows, health, 1)
    last_aaa = aaa_dates[-1]
    def aaa_day(d):
        return {c: rows[(d, c)][:4] for c in NAMES if (d, c) in rows and rows[(d, c)][4] == "AAA"}

    since = (dt.date.fromisoformat(last_aaa) - dt.timedelta(days=90)).isoformat()
    gb, health["gasbuddy"] = try_source("GasBuddy (nathanqthai/gas_prices)", gasbuddy, since)
    eia, health["eia_diesel"] = try_source("EIA weekly diesel", eia_diesel)

    # Calibration from the most recent overlap days.
    overlap = [d for d in aaa_dates if d in gb][-CAL_DAYS:]
    recent = aaa_dates[-CAL_DAYS:]
    base = aaa_day(last_aaa)
    offset, spread = {}, {}
    for c in NAMES:
        o = [aaa_day(d)[c][0] - gb[d][c] for d in overlap if c in aaa_day(d) and c in gb[d]]
        if len(o) >= 5:
            offset[c] = st.median(o)
        sp = [aaa_day(d)[c] for d in recent if c in aaa_day(d)]
        if len(sp) >= 5:
            spread[c] = (st.median(x[1] - x[0] for x in sp), st.median(x[2] - x[0] for x in sp))
    note(f"calibration: {len(overlap)} overlap days, {len(offset)} state offsets, last AAA day {last_aaa}")

    added = []
    prev_mean = st.mean(v[0] for v in base.values())
    for d in sorted(x for x in gb if x > last_aaa):
        day = {}
        for c, g in gb[d].items():
            if c not in offset or c not in spread or c not in base:
                continue
            reg = g + offset[c]
            mid, prem = reg + spread[c][0], reg + spread[c][1]
            dsl = base[c][3]
            src = "GasBuddy calibrated to AAA"
            if eia and REGION.get(c) in eia:
                s = eia[REGION[c]]
                w0, w1 = week_value(s, last_aaa), week_value(s, d)
                if w0 and w1:
                    dsl = dsl * w1 / w0
            day[c] = (round(reg, 4), round(mid, 4), round(prem, 4), round(dsl, 4), src)
        if len(day) < MIN_STATES:
            note(f"{d}: only {len(day)} states usable, skipped")
            continue
        mean = st.mean(v[0] for v in day.values())
        if abs(mean / prev_mean - 1) > 0.08:      # a jump this big is a parse problem, not the market
            note(f"{d}: mean regular moved {mean / prev_mean - 1:+.1%} vs prior day, skipped")
            continue
        prev_mean = mean
        for c, v in day.items():
            rows[(d, c)] = v
        added.append(d)
    note(f"estimated days written: {added[0] + ' to ' + added[-1] if added else 'none new'}")
    return finish(rows, health, 0)

def finish(rows, health, code):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["State", "Regular", "Mid-Grade", "Premium", "Diesel", "Date", "Source"])
        for (d, c), v in sorted(rows.items(), key=lambda kv: (NAMES[kv[0][1]], kv[0][0])):
            w.writerow([NAMES[c], *(f"${x:.4f}" for x in v[:4]), d, v[4]])
    dates = sorted({d for d, _ in rows})
    latest = dates[-1] if dates else None
    today = dt.datetime.now(dt.timezone.utc).date()
    stale = (today - dt.date.fromisoformat(latest)).days if latest else 999
    src = collections.Counter(v[4] for (d, _), v in rows.items() if d == latest)
    status = {
        "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "latest_date": latest, "days_old": stale,
        "latest_source": src.most_common(1)[0][0] if src else None,
        "first_date": dates[0] if dates else None, "days": len(dates),
        "sources": health, "log": log,
    }
    with open(STATUS, "w") as fh:
        json.dump(status, fh, indent=2)
        fh.write("\n")
    watchdog(status)
    if stale > STALE_DAYS:
        print(f"FEED IS STALE: latest {latest}, {stale} days old", file=sys.stderr)
        return 1
    return code

def watchdog(status):
    """Keep one GitHub issue in sync with feed health, so a problem emails the owner."""
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        return
    title = "Feed is stale"
    def api(method, path, body=None):
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}{path}", method=method,
                                     data=json.dumps(body).encode() if body else None,
                                     headers={"Authorization": f"Bearer {token}", "User-Agent": UA,
                                              "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"null")
    try:
        open_issues = [i for i in api("GET", "/issues?state=open&per_page=50")
                       if i.get("title") == title and "pull_request" not in i]
        bad = status["days_old"] > STALE_DAYS
        body = ("The thegasmap.com state price feed has not produced a new day since "
                f"{status['latest_date']} ({status['days_old']} days).\n\nSource health:\n```\n"
                + json.dumps(status["sources"], indent=2) + "\n```\nRun log:\n```\n"
                + "\n".join(status["log"]) + "\n```")
        if bad and not open_issues:
            api("POST", "/issues", {"title": title, "body": body})
        elif bad:
            api("POST", f"/issues/{open_issues[0]['number']}/comments", {"body": body})
        elif open_issues:
            for i in open_issues:
                api("POST", f"/issues/{i['number']}/comments",
                    {"body": f"Fresh again: latest day {status['latest_date']}."})
                api("PATCH", f"/issues/{i['number']}", {"state": "closed"})
    except Exception as e:
        print(f"watchdog could not update issues: {e}", file=sys.stderr)

if __name__ == "__main__":
    sys.exit(main())
