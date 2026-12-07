"""tss.py -- Training Stress Score rules. Pure functions: no I/O, no personal constants.

The rules, and the incident or reasoning behind each, are in RULES.md (section 1-3).
"""

SAMPLE_GAP_PAUSE_S = 60        # a gap longer than this between power samples is a real pause
STREAM_LONGER_TOLERANCE = 1.05  # the power stream may exceed moving time by this factor before it wins


def normalized_power(watts, times=None):
    """Coggan normalized power from a power stream. Returns (np_watts, active_seconds) or (None, None).

    watts: samples. times: elapsed-seconds offset per sample (same length), or None for a 1 Hz stream.
    Resampled to a 1-second grid first:
      * a gap of <= 60 s since the last sample is forward-filled (smart recording skips samples mid-effort)
      * a gap of  > 60 s is a pause: zero watts, and those seconds are NOT counted as active time
    Then: 30-second rolling mean -> mean of the 4th powers -> 4th root.
    """
    if not watts or len(watts) < 30:
        return None, None
    if times and len(times) == len(watts) and times[-1] > 0:
        total = int(times[-1])
        grid, active, j = [], 0, 0
        for s in range(total + 1):
            while j < len(times) - 1 and times[j + 1] <= s:
                j += 1
            if s - times[j] > SAMPLE_GAP_PAUSE_S:
                grid.append(0)
            else:
                grid.append(watts[j])
                active += 1
    else:
        grid = list(watts)
        active = len(grid)
    if len(grid) < 30:
        return None, None
    csum = [0.0]
    for w in grid:
        csum.append(csum[-1] + w)
    rolling = [(csum[i + 30] - csum[i]) / 30 for i in range(len(grid) - 29)]
    return round((sum(x ** 4 for x in rolling) / len(rolling)) ** 0.25, 1), active


def power_tss(np_watts, seconds, ftp):
    """TSS = seconds x NP x IF / (FTP x 3600) x 100, with IF = NP / FTP."""
    if not np_watts or not seconds or not ftp:
        return None
    return round(seconds * np_watts * (np_watts / ftp) / (ftp * 3600) * 100, 1)


def hr_tss(avg_hr, seconds, lthr):
    """Heart-rate fallback: hours x (avg HR / LTHR)^2 x 100. Rougher than power: average HR hides the shape of an effort."""
    if not avg_hr or not seconds or not lthr:
        return None
    return round((seconds / 3600) * (avg_hr / lthr) ** 2 * 100, 1)


def choose_duration(moving_s, elapsed_s, stream_active_s):
    """Which duration (seconds) feeds the TSS formula.

    moving_time by default. elapsed_time is NEVER used: it includes every stopped minute (cafe, mechanical, regrouping).
    The one exception: if the power stream recorded more than 5% MORE active time than moving_time, the platform's
    auto-pause under-counted real pedalling (slow technical terrain), so the stream's active time is used.
    elapsed_s is only the last resort when nothing else exists.
    """
    if moving_s and stream_active_s and stream_active_s > moving_s * STREAM_LONGER_TOLERANCE:
        return stream_active_s
    return moving_s or stream_active_s or elapsed_s


def ftp_on(date_str, ftp_history):
    """FTP in effect on date_str, from [("YYYY-MM-DD", watts), ...] in any order. None before the first entry.
    Each activity is scored with the FTP of ITS date, so changing FTP today never rewrites old rides."""
    best = None
    for d, w in sorted(ftp_history or []):
        if d <= date_str:
            best = w
    return best


def activity_tss(activity, ftp_history, lthr):
    """-> (tss, source). Power if the activity has a power stream/NP, else heart rate, else (None, "none").
    A missing value is None, never 0: callers must not let an activity with no TSS overwrite one that has it."""
    seconds = choose_duration(activity.get("moving_s"), activity.get("elapsed_s"), activity.get("stream_active_s"))
    v = power_tss(activity.get("np_watts"), seconds, ftp_on(activity.get("date", ""), ftp_history))
    if v is not None:
        return v, "power"
    v = hr_tss(activity.get("avg_hr"), seconds, lthr)
    if v is not None:
        return v, "hr"
    return None, "none"


def select_row_to_update(candidates, new_tss):
    """Which existing row (if any) a freshly computed TSS may be attached to. candidates: [(key, tss), ...].

    Returns None -> insert a new row. If new_tss is None the activity has nothing to contribute, so it must NOT claim
    an existing row (otherwise it wipes that row's values and its own stats are silently lost). Otherwise the
    candidate with the closest TSS wins.
    """
    if new_tss is None or not candidates:
        return None
    return min(candidates, key=lambda c: abs((c[1] or 0) - new_tss))
