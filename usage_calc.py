#!/usr/bin/env python3
"""Usage section of the private recap.
usage_calc.py DRIVERS_DIR USAGE_JSON AS_OF OUT_DIR
DRIVERS_DIR: bonus_calc.py's plaintext drivers/ folder. USAGE_JSON: output of usage_scrape.js.
Writes usage.csv and usage_summary.csv (private: never commit them)."""
import csv, datetime as dt, glob, json, os, sys

TRACK_START = dt.date(2026, 12, 23)
FIRST_FULL_MONTH = dt.date(2027, 1, 1)


def main(drivers_dir, usage_json, as_of, out):
    as_of = dt.date.fromisoformat(as_of)
    raw = json.load(open(usage_json))
    if isinstance(raw, str):
        raw = json.loads(raw)
    paths = {k.lstrip("/"): {dt.date.fromisoformat(d): n for d, n in v.items()} for k, v in raw["paths"].items()}
    month = (as_of.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
    tracked = month >= FIRST_FULL_MONTH
    rows = []
    for f in sorted(glob.glob(os.path.join(drivers_dir, "*.json"))):
        d = json.load(open(f))
        c = d["id"]
        opens = paths.get("open/" + c, {})
        lm = d.get("last_month") or {}
        since = lambda days: sum(n for day, n in opens.items() if 0 <= (as_of - day).days < days)
        total = sum(opens.values())
        rows.append({
            "driver": d["name"], "mcleod_id": c, "opens_7": since(7), "opens_30": since(30),
            "last_opened": max(opens).isoformat() if opens else "",
            "dispute_taps_30": sum(n for day, n in paths.get("dispute/" + c, {}).items() if 0 <= (as_of - day).days < 30),
            "never_opened": "yes" if not total else "",
            "score_change": "" if lm.get("change") is None else "%+.1f" % lm["change"],
            "month_opens": sum(n for day, n in opens.items() if (day.year, day.month) == (month.year, month.month)) if tracked else "",
        })
    rows.sort(key=lambda r: (-r["opens_30"], r["driver"]))

    def group(test):
        g = [float(r["score_change"]) for r in rows if r["score_change"] and tracked and test(r["month_opens"])]
        return ("%+.1f points (%d drivers)" % (sum(g) / len(g), len(g))) if g else ("no drivers" if tracked else "not available yet")

    summary = {
        "as_of": as_of.isoformat(), "tracking_start": TRACK_START.isoformat(), "month_name": month.strftime("%B %Y"),
        "drivers": len(rows), "opened_ever": sum(not r["never_opened"] for r in rows),
        "never_opened": sum(bool(r["never_opened"]) for r in rows),
        "avg_change_4plus": group(lambda n: n >= 4), "avg_change_0to3": group(lambda n: n <= 3),
        "behavior_note": "" if tracked else "Tracking started Dec 23, 2026. The first full month is January 2027, so the comparison appears with the early February refresh.",
    }
    os.makedirs(out, exist_ok=True)
    for name, data in (("usage.csv", rows), ("usage_summary.csv", [summary])):
        with open(os.path.join(out, name), "w", newline="") as fh:
            w = csv.DictWriter(fh, list(data[0]))
            w.writeheader()
            w.writerows(data)
    print(json.dumps(summary))


if __name__ == "__main__":
    main(*sys.argv[1:5])
