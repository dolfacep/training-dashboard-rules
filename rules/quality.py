"""quality.py -- a guardrail against a purely reactive readiness gate drifting toward 'always easy'. Pure function.

If a quality session (e.g. the weekly threshold/sweet-spot slot) has been downgraded N times running, the next one is
forced back to full prescription, unless that day is genuinely red: safety always wins over the owed-session override.
The counter keeps accumulating and tries again next time.
"""

FORCE_AFTER_N_DOWNGRADES = 3


def should_force_quality(recent_downgrades, tier, n=FORCE_AFTER_N_DOWNGRADES):
    """recent_downgrades: the last occurrences' 'was downgraded' flags, OLDEST first, as actually logged. A short
    history (early in a plan) never forces anything."""
    if tier == "red":
        return False
    if len(recent_downgrades) < n:
        return False
    return all(recent_downgrades[-n:])
