"""WLX driver bonus calculation (SHADOW MODE). Holds rules only; never commit data.

Usage: python3 bonus_calc.py WORK_DIR AS_OF(YYYY-MM-DD) OUT_DIR [--month YYYY-MM]

WORK_DIR holds Motive results saved as files (any names), plus:
  summary_<start>_<end>.json  Motive scorecard summary for that exact date range:
        each full month needed (M-1, M), current month to date, and each
        Monday-Sunday week whose Sunday is in M or in the current month up to AS_OF
  paid_miles.json             McLeod result (columns/rows) with payee_id, mo (month number), pay_miles
Camera, speeding, idle and driving-period result files are recognised by their top-level key.
Driving periods are needed for flat-bonus (local) drivers, from the Monday of M's first week
through AS_OF (Motive allows at most 30 days per query).
M is --month, default the month before AS_OF. Events are needed from the first of M-1
(or the Monday of M's first week, if earlier) through AS_OF; idle for M and current month.
"""
import calendar, collections, csv, datetime as dt, glob, json, os, sys
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Chicago")
KINDS = ["following", "stop", "lane", "braking", "speeding"]
WEIGHT = {"following": 20, "stop": 15, "lane": 20, "braking": 20, "speeding": 5}
CAMERA = {"tailgating": ("following", "Following distance"), "stop_sign_violation": ("stop", "Stop sign"),
          "unsafe_lane_change": ("lane", "Lane change"), "aggregated_lane_swerving": ("lane", "Lane swerving"),
          "hard_brake": ("braking", "Hard brake"), "near_miss": ("braking", "Near miss")}
LOSS = {"following": "Following distance", "stop": "Stop signs", "lane": "Lane changes and swerving",
        "braking": "Hard braking and near misses", "speeding": "Speeding"}
TIERS = {"safety": [[0, 0], [94, 0.5], [97, 1.0]], "idle": [[0, 1], [10.01, 0.5], [20.01, 0]]}
OWNER_OPS = {"CHEDA", "MONDA", "HOCJO", "IRZMA", "BAIRO", "SMITR2", "SMITR3", "HULWI", "HULWIL2"}
EXCLUDE = OWNER_OPS | {"CALLI"}
APU_PREFIX = "660"  # only idle in APU trucks (unit numbers starting 660) counts
# Local driver, paid per trip: flat monthly amount by safety tier, nothing tied to miles dispatched,
# no idle rule, clean week = no events and FLAT_DAYS+ driving days, not eligible for most improved,
# no 2,000-mile minimum for biggest decline.
FLAT = {"WEHDA"}
FLAT_TIERS = [[0, 0], [94, 20], [97, 40]]
FLAT_DAYS = 3
SITE = "https://charlesdcassity-bit.github.io/WLX-scorecard/"
STREAK_PAY = IMPROVED_PAY = 100.0

work, as_of, out = sys.argv[1], dt.date.fromisoformat(sys.argv[2]), sys.argv[3]
if "--month" in sys.argv:
    y, m = map(int, sys.argv[sys.argv.index("--month") + 1].split("-"))
    M = dt.date(y, m, 1)
else:
    M = (as_of.replace(day=1) - dt.timedelta(1)).replace(day=1)
PREV = (M - dt.timedelta(1)).replace(day=1)
CUR = as_of.replace(day=1)
if CUR <= M:
    sys.exit("AS_OF must be after the month being closed.")

def last_day(d): return d.replace(day=calendar.monthrange(d.year, d.month)[1])
def code(s): return (s or "").upper()
def local(ts): return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(TZ)

events, idle_raw, drive_raw, pages = {}, {}, {}, collections.defaultdict(list)
for path in glob.glob(os.path.join(work, "*")):
    if os.path.basename(path).startswith(("summary_", "paid_miles", "idle_hours")):
        continue
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    for key in ("driver_performance_events", "speeding_events", "idle_events", "driving_periods"):
        if key not in d:
            continue
        total = (d.get("pagination") or d).get("total")
        rows = [r[key[:-1]] for r in d[key]]
        pages[key].append((total, path, [r["id"] for r in rows]))
        for e in rows:
            {"idle_events": idle_raw, "driving_periods": drive_raw}.get(key, events).__setitem__((key, e["id"]), e)
for key, items in pages.items():  # every query must have been paged to the end
    by_total = collections.defaultdict(set)
    for total, _, ids in items:
        by_total[total].update(ids)
    for total, ids in by_total.items():
        if len(ids) < total:
            sys.exit("Incomplete %s: have %d of %d" % (key, len(ids), total))
OVERRIDE = os.path.join(work, "idle_hours.json")  # optional: {"CODE": {"YYYY-MM": hours}}
for key in ("driver_performance_events", "speeding_events", "idle_events"):
    if not pages[key] and not (key == "idle_events" and os.path.exists(OVERRIDE)):
        sys.exit("Missing " + key)

counted = collections.defaultdict(dict)  # driver -> event id -> event
for (key, _), e in events.items():
    drv = e.get("driver") or {}
    c = code(drv.get("driver_company_id"))
    if not c or e.get("coaching_status") in ("uncoachable", "recognized", "deserves_recognition"):
        continue
    if key == "speeding_events":
        kind, label, sev, place = "speeding", "Speeding", (e.get("metadata") or {}).get("severity", ""), ""
    else:
        if e["type"] not in CAMERA:
            continue
        kind, label = CAMERA[e["type"]]
        sev, place = "", e.get("location") or ""
    t = local(e["start_time"])
    counted[c][(key, e["id"])] = {"day": t.date(), "sort": t, "kind": kind, "type": label, "sev": sev, "place": place,
                                  "date": t.date().isoformat(), "time": t.strftime("%I:%M %p").lstrip("0")}

idle = collections.Counter()
for e in idle_raw.values():
    if not str((e.get("vehicle") or {}).get("number") or "").startswith(APU_PREFIX):
        continue
    drv = e.get("driver") or {}
    c = code(drv.get("driver_company_id"))
    day = local(e["start_time"]).date()
    if c and e.get("end_time") and day <= as_of:
        idle[c, day.replace(day=1)] += (local(e["end_time"]) - local(e["start_time"])).total_seconds() / 3600

if os.path.exists(OVERRIDE):
    with open(OVERRIDE, encoding="utf-8") as f:
        idle = collections.Counter({(c, dt.date.fromisoformat(m + "-01")): h
                                    for c, v in json.load(f).items() for m, h in v.items()})

drive_days = collections.defaultdict(set)  # driver -> local dates with driving
for e in drive_raw.values():
    c = code((e.get("driver") or {}).get("driver_company_id"))
    if c and e.get("type") == "driving":
        drive_days[c].add(local(e["start_time"]).date())

names = {}
def miles(a, b):
    path = os.path.join(work, "summary_%s_%s.json" % (a, b))
    if not os.path.exists(path):
        sys.exit("Missing " + os.path.basename(path))
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if d["pagination"]["total"] > len(d["driver_performance_rollups"]):
        sys.exit("Summary not complete: " + path)
    res = collections.Counter()
    for r in d["driver_performance_rollups"]:
        r = r["driver_performance_rollup"]
        drv = r.get("driver")
        if drv and drv.get("driver_company_id"):
            c = code(drv["driver_company_id"])
            res[c] += r["total_kilometers"] * 0.621371
            names[c] = "%s %s." % (drv["first_name"].strip().title(), drv["last_name"].strip()[0].upper())
    return res

month_miles = {PREV: miles(PREV, last_day(PREV)), M: miles(M, last_day(M)), CUR: miles(CUR, as_of)}

def weeks(month):
    """(monday, sunday) for completed weeks whose Sunday falls in the month."""
    sunday = month + dt.timedelta((6 - month.weekday()) % 7)
    res = []
    while sunday.month == month.month and sunday <= as_of:
        res.append((sunday - dt.timedelta(6), sunday))
        sunday += dt.timedelta(7)
    return res

week_miles = {w: miles(*w) for month in (M, CUR) for w in weeks(month)}

with open(os.path.join(work, "paid_miles.json"), encoding="utf-8") as f:
    q = json.load(f)
if q.get("truncated"):
    sys.exit("Paid miles query was truncated.")
paid = collections.Counter()
for row in q["rows"]:
    r = dict(zip(q["columns"], row))
    paid[code(r["payee_id"]), int(r["mo"])] += float(r["pay_miles"] or 0)

def events_in(c, a, b):
    return sorted((e for e in counted[c].values() if a <= e["day"] <= b), key=lambda e: e["sort"])

def stats(c, month):
    end = min(last_day(month), as_of)
    mi = month_miles[month][c]
    if mi <= 0:
        return None
    ev = events_in(c, month, end)
    n = {k: sum(e["kind"] == k for e in ev) for k in KINDS}
    lost = {k: WEIGHT[k] * n[k] * 1000 / mi for k in KINDS}
    return {"score": round(max(0.0, 100 - sum(lost.values())), 1), "miles": mi, "counts": n, "lost": lost, "events": ev}

def public(ev):
    return [{k: e[k] for k in ("date", "time", "type", "place", "sev")} for e in ev]

def rates(c, month, s):
    if c in FLAT:
        amount = [amt for floor, amt in FLAT_TIERS if s["score"] >= floor][-1]
        return {"score": s["score"], "flat_amount": amount, "paid_miles": int(round(paid[c, month.month])),
                "idle_per_1k": round(idle[c, month] * 1000 / s["miles"], 1), "idle_share": 1, "safety_cpm": 0, "cpm": 0,
                "idle_hours": round(idle[c, month], 1), "counts": s["counts"], "events": public(s["events"])}, amount
    hrs = idle[c, month]
    per_k = hrs * 1000 / s["miles"]
    safety = 1.0 if s["score"] >= 97 else 0.5 if s["score"] >= 94 else 0
    share = 0 if per_k > 20 else 0.5 if per_k > 10 else 1
    pm = int(round(paid[c, month.month]))
    cpm = safety * share
    return {"score": s["score"], "idle_per_1k": round(per_k, 1), "idle_hours": round(hrs, 1), "paid_miles": pm,
            "safety_cpm": safety, "idle_share": share, "cpm": cpm, "counts": s["counts"], "events": public(s["events"])}, cpm * pm / 100

def streak(c, month):
    run = best = 0
    note, broke = "", []
    for a, b in weeks(month):
        ev, mi = events_in(c, a, b), week_miles[(a, b)][c]
        days = len([x for x in drive_days[c] if a <= x <= b])
        if not ev and (days >= FLAT_DAYS if c in FLAT else mi >= 1000):
            run += 1
            best = max(best, run)
        else:
            run = 0
            broke = public(ev)
            label = "Week of %s to %s" % (a.strftime("%b %d"), b.strftime("%b %d"))
            note = label + (": counted events" if ev else ": drove %d days (%d needed)" % (days, FLAT_DAYS) if c in FLAT
                             else ": only %d miles (1,000 needed)" % round(mi))
    return {"n": min(run, 4), "of": 4, "earned": best >= 4, "note": note if run < 4 else "", "broke": broke if run < 4 else []}

codes = sorted(c for c in {code(k[0]) for k in paid} if c not in EXCLUDE and paid[c, M.month] + paid[c, CUR.month] > 0)
flags = []
for c in codes:
    if c not in names:
        flags.append("%s has paid miles but no Motive record" % c)
codes = [c for c in codes if c in names]
S = {c: {mm: stats(c, mm) for mm in (PREV, M, CUR)} for c in codes}

if FLAT & set(codes) and not pages["driving_periods"]:
    sys.exit("Missing driving_periods")
both = [c for c in codes if S[c][PREV] and S[c][M]
        and (c in FLAT or (S[c][PREV]["miles"] >= 2000 and S[c][M]["miles"] >= 2000))]
change = {c: round(S[c][M]["score"] - S[c][PREV]["score"], 1) for c in both}
drops = [c for c in both if change[c] < 0]
decliner = min(drops, key=lambda c: (change[c], S[c][M]["score"])) if drops else None
gains = [c for c in both if c not in FLAT and c != decliner and change[c] > 0 and S[c][M]["score"] >= 94]  # FLAT drivers cannot win
winner = max(gains, key=lambda c: (change[c], S[c][M]["score"])) if gains else None

os.makedirs(os.path.join(out, "drivers"), exist_ok=True)
for old in glob.glob(os.path.join(out, "drivers", "*.json")):
    os.remove(old)
payroll, last_rows, cur_rows, event_rows = [], [], [], []
days_in = last_day(CUR).day
for c in codes:
    if not S[c][M] and not S[c][CUR]:
        flags.append("%s has no Motive miles" % c)
        continue
    flat_driver = c in FLAT
    d = {"id": c, "name": names[c], "as_of": as_of.isoformat(), "updated": dt.datetime.now(TZ).date().isoformat(),
         "scoreboard_url": SITE, "tiers": TIERS, "flat": flat_driver, "flat_tiers": FLAT_TIERS, "flat_days": FLAT_DAYS}
    for month, slot in ((M, "last_month"), (CUR, "this_month")):
        s = S[c][month]
        if not s:
            d[slot] = None
            continue
        r, amount = rates(c, month, s)
        r["label"] = month.strftime("%B %Y")
        amount = round(amount, 2)
        r["streak"] = streak(c, month)
        if slot == "last_month":
            st = 0 if c == decliner or not r["streak"]["earned"] else STREAK_PAY
            imp = IMPROVED_PAY if c == winner else 0
            r.update(bonus=round(amount, 2), streak_bonus=st, improved_bonus=imp, total=round(amount + st + imp, 2),
                     improved=c == winner, change=change.get(c),
                     coaching=None)
            if c == decliner:
                r["coaching"] = [{"label": LOSS[k], "points": round(v, 1)} for k, v in
                                 sorted(s["lost"].items(), key=lambda kv: -kv[1])[:3] if v > 0]
            r["streak_blocked"] = c == decliner
            for kind, amt in (("MILE", r["bonus"]), ("STREAK", st), ("IMPROVED", imp)):
                if amt > 0:
                    payroll.append([M.strftime("%B %Y"), d["name"], c, {"MILE": "Flat monthly safety bonus" if flat_driver else "Per-mile safety bonus", "STREAK": "Clean streak", "IMPROVED": "Most improved"}[kind], "%.2f" % amt])
            diff = abs(r["paid_miles"] - s["miles"]) > 0.15 * s["miles"]
            flag = []
            if flat_driver: flag.append("Local driver: flat monthly amount, not per mile.")
            if diff: flag.append("Paid miles (%d) differ from Motive miles (%d) by more than 15%%." % (r["paid_miles"], s["miles"]))
            if c == decliner: flag.append("Biggest decline (%.1f points): coaching conversation and 30-day plan." % change[c])
            if not flat_driver and any(abs(r["idle_per_1k"] - cut) <= 0.2 for cut in (10, 20)):
                flag.append("Idle is within 0.2 of the %d hrs per 1,000 mi cutoff. Check before paying." % round(r["idle_per_1k"], -1))
            if not flat_driver and r["idle_hours"] == 0: flag.append("No idle counted in an APU truck.")
            if c == winner: flag.append("Most improved (+%.1f points)." % change[c])
            if st: flag.append("Clean streak winner.")
            last_rows.append({"mcleod_id": c, "driver": d["name"], "paid_miles": r["paid_miles"], "motive_miles": int(round(s["miles"])),
                "score": r["score"], "idle_per_1k": r["idle_per_1k"], "safety_rate_cpm": r["safety_cpm"],
                "idle_share_pct": int(r["idle_share"] * 100), "bonus_rate_cpm": r["cpm"], "base_label": "Flat monthly safety bonus" if flat_driver else "Per-mile safety bonus",
                "mile_bonus_usd": "%.2f" % r["bonus"], "streak_usd": "%.2f" % st, "improved_usd": "%.2f" % imp,
                "bonus_usd": "%.2f" % r["total"], **s["counts"], "flag": " ".join(flag)})
        else:
            elapsed = as_of.day
            prev = S[c][M]
            r.update(through=as_of.strftime("%b %d").replace(" 0", " "), days_elapsed=elapsed, days_in_month=days_in,
                     earned=round(amount, 2), projected=amount if flat_driver else round(amount * days_in / elapsed, 2),
                     change=round(s["score"] - prev["score"], 1) if prev else None)
            cur_rows.append({"mcleod_id": c, "driver": d["name"], "paid_miles": r["paid_miles"], "score": r["score"],
                "idle_per_1k": r["idle_per_1k"], "rate_cpm": r["cpm"], "earned_usd": "%.2f" % r["earned"],
                "projected_usd": "%.2f" % r["projected"], "clean_weeks": r["streak"]["n"]})
        d[slot] = r
        for e in s["events"]:
            event_rows.append({"mcleod_id": c, "driver": d["name"], "month": month.strftime("%b %Y"), "date": e["date"],
                               "time": e["time"], "type": e["type"], "place": e["place"], "severity": e["sev"]})
    with open(os.path.join(out, "drivers", c + ".json"), "w") as f:
        json.dump(d, f)

def write(name, rows, header=None):
    with open(os.path.join(out, name), "w", newline="", encoding="utf-8") as f:
        if header:
            w = csv.writer(f); w.writerow(header); w.writerows(rows)
        elif rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

# Payroll enters the pay in McLeod themselves: no pay codes or transaction dates here.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bonus-config.json")) as f:
    SHADOW = json.load(f).get("shadow", True)
total = sum(float(p[4]) for p in payroll)
write("payroll_%s%s.csv" % (M.strftime("%Y-%m"), "_SHADOW" if SHADOW else ""),
      payroll + [["Total", "", "", "", "%.2f" % total]] + ([["SHADOW (not payable)", "", "", "", ""]] if SHADOW else []),
      ["Pay month", "Driver", "McLeod ID", "Bonus type", "Amount"])
write("last_month.csv", sorted(last_rows, key=lambda r: -float(r["bonus_usd"])))
write("current_month.csv", sorted(cur_rows, key=lambda r: -float(r["earned_usd"])))
write("events.csv", event_rows) if event_rows else write("events.csv", [], ["mcleod_id", "driver", "month", "date", "time", "type", "place", "severity"])
won = [r["driver"] for r in last_rows if float(r["streak_usd"]) > 0]
write("recap_summary.csv", [{"month_name": M.strftime("%B %Y"), "month_key": M.strftime("%b %Y"), "pay_in": as_of.strftime("%B"),
    "current_name": as_of.strftime("%B %Y"), "current_key": as_of.strftime("%b %Y"), "through": "%s %d" % (as_of.strftime("%b"), as_of.day),
    "streak_winners": ", ".join(won) or "None", "improved_driver": names[winner] if winner else "None",
    "improved_points": "%+.1f" % change[winner] if winner else "", "decline_driver": names[decliner] if decliner else "None",
    "decline_points": "%.1f" % change[decliner] if decliner else ""}])
summary = {"month": M.strftime("%Y-%m"), "as_of": as_of.isoformat(), "drivers": len(last_rows),
           "owed_total": round(total, 2),
           "most_improved": winner and [names[winner], change[winner]],
           "biggest_decline": decliner and [names[decliner], change[decliner]], "flags": flags}
with open(os.path.join(out, "summary.json"), "w") as f:
    json.dump(summary, f)
print(json.dumps(summary))
