"""checks.py -- data-health checks for a training dashboard. Pure functions: you supply the data, they return a verdict.

Three families: (1) is a source stale or failing, (2) does my own CTL/ATL/TSB agree with a reference, (3) is any
ride missing from the table the dashboard reads. Alert delivery is deliberately NOT here (see RULES.md section 7).
"""
import datetime as dt
import statistics

STALE_AFTER_HOURS = 48
FAIL_ALERT_AFTER = 2


# -- 1. staleness and consecutive failures ------------------------------------------------------------------------

def is_stale(last_success, now, max_age_hours=STALE_AFTER_HOURS):
    """last_success / now: datetimes. A source that has never succeeded (None) is stale."""
    return last_success is None or (now - last_success) > dt.timedelta(hours=max_age_hours)


def next_failure_state(streak, ok):
    """Track consecutive failures. -> (new_streak, should_alert). Alert only on the run that reaches the threshold
    (not on every failure after it), and a success resets the streak. A single failed pull is noise: tokens refresh,
    APIs hiccup."""
    if ok:
        return 0, False
    streak += 1
    return streak, streak == FAIL_ALERT_AFTER


# -- 2. drift against a reference ---------------------------------------------------------------------------------

def evaluate_drift(rows, ctl_gap_band, tsb_gap_max, min_days=2):
    """rows: [{"own_ctl","ref_ctl","own_atl","ref_atl","own_tsb","ref_tsb"}] for the last few COMPLETE days.
    Compares the MEAN gap (own - reference). ctl_gap_band = (lo, hi): a band, not a single number, because a
    structural gap is normal (e.g. you count moving time, the reference counts elapsed time). ATL is logged, never
    alerted on. Too few comparable days -> 'insufficient', which is NOT 'ok'.
    Calibrate the band on your own history first (mean and spread of the gap over ~60 days); no default is given."""
    if len(rows) < min_days:
        return {"status": "insufficient", "n": len(rows), "reasons": [f"only {len(rows)} comparable day(s)"]}
    ctl = statistics.mean(r["own_ctl"] - r["ref_ctl"] for r in rows)
    atl = statistics.mean(r["own_atl"] - r["ref_atl"] for r in rows)
    tsb = statistics.mean(r["own_tsb"] - r["ref_tsb"] for r in rows)
    lo, hi = ctl_gap_band
    reasons = []
    if not lo <= ctl <= hi:
        reasons.append(f"CTL gap {ctl:+.1f} outside {lo:+.1f}..{hi:+.1f}")
    if abs(tsb) > tsb_gap_max:
        reasons.append(f"TSB gap {tsb:+.1f} beyond +-{tsb_gap_max:g}")
    return {"status": "drift" if reasons else "ok", "n": len(rows), "ctl_gap": round(ctl, 2),
            "atl_gap": round(atl, 2), "tsb_gap": round(tsb, 2), "reasons": reasons}


# -- 3. reconcile: every ride on the platform must be in the table the dashboard reads ------------------------------

def find_missing(rides, rows, today, window_days=14, min_ride_s=600, min_tss_ride_s=1800):
    """rides: [{"date","name","moving_time"}] from the platform. rows: [{"date","name","tss"}] the dashboard reads.
    Looks at the last window_days COMPLETE days (today is excluded: the day is not over). Returns {issue_key: text}.
      * a day with rides but no row                 -> missing
      * a day with fewer rows than rides            -> fewer
      * a ride of >= min_tss_ride_s whose day's row has no TSS (None/0) -> no_tss
    Rides under min_ride_s are ignored. Issue keys are stable so a caller can alert once per new issue."""
    lo = (today - dt.timedelta(days=window_days)).isoformat()
    hi = (today - dt.timedelta(days=1)).isoformat()
    rides_by, rows_by = {}, {}
    for r in rides:
        if lo <= r["date"] <= hi and (r.get("moving_time") or 0) >= min_ride_s:
            rides_by.setdefault(r["date"], []).append(r)
    for r in rows:
        rows_by.setdefault(r["date"], []).append(r)
    issues = {}
    for d in sorted(rides_by):
        n, have = len(rides_by[d]), rows_by.get(d, [])
        if not have:
            issues[f"{d}:missing"] = f"{d}: {n} ride(s) on the platform, no row"
            continue
        if len(have) < n:
            issues[f"{d}:fewer"] = f"{d}: {n} rides but {len(have)} row(s)"
        if any((r.get("moving_time") or 0) >= min_tss_ride_s for r in rides_by[d]):
            for row in have:
                if not row.get("tss") or row["tss"] <= 0:
                    issues[f"{d}:no_tss:{row.get('name', '')}"] = f"{d}: '{row.get('name', '')}' has no TSS"
    return issues
