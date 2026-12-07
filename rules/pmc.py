"""pmc.py -- the Performance Management Chart (CTL / ATL / TSB). Pure functions.

CTL = 42-day exponentially weighted average of daily TSS (fitness); ATL = the same over 7 days (fatigue).
CTL and ATL for a day are the values AFTER that day's TSS. TSB for a day is the form carried INTO the day:
yesterday's CTL minus yesterday's ATL. (The other definition, using today's post-session values, is also valid but
gives different numbers; pick one and keep it. Check against a reference such as TrainingPeaks or Intervals.icu.)
"""
import datetime as dt
import math

CTL_DAYS, ATL_DAYS = 42, 7


def compute_pmc(daily_tss, start, end, ctl_days=CTL_DAYS, atl_days=ATL_DAYS):
    """daily_tss: {"YYYY-MM-DD": tss}; missing days are rest days (0). start/end: datetime.date, inclusive.
    Starts from CTL = ATL = 0, so CTL under-reads until roughly ctl_days of history exist: rows in that
    window carry warmup=True and should be shaded or ignored. Oldest first."""
    kc, ka = 1 - math.exp(-1 / ctl_days), 1 - math.exp(-1 / atl_days)
    ctl = atl = 0.0
    rows, cur = [], start
    for i in range((end - start).days + 1):
        t = float(daily_tss.get(cur.isoformat(), 0.0))
        tsb = ctl - atl
        ctl += (t - ctl) * kc
        atl += (t - atl) * ka
        rows.append({"date": cur.isoformat(), "tss": round(t, 1), "ctl": round(ctl, 1), "atl": round(atl, 1),
                     "tsb": round(tsb, 1), "warmup": i < ctl_days})
        cur += dt.timedelta(days=1)
    return rows
