"""readiness.py -- a recovery score gates a day's workout. Pure functions.

The split that matters: the PLAN sets a ceiling for the day; the readiness gate can only pull it DOWN. It never
pushes a day above the ceiling. Thresholds and scales below are placeholders in the conventional green/yellow/red
shape: tune them to your own recovery source and read its documentation (the 67/34 cut-offs are the ones the
author's recovery tracker uses for its colour bands; check yours).
"""

GREEN_MIN = 67
YELLOW_MIN = 34

# one step down per tier below green; red always drops straight to the easiest shape
SHAPE_DOWNGRADE = {"sweetspot": "tempo", "tempo": "long", "long": "long"}
EASIEST_SHAPE = "long"
DURATION_SCALE = {"green": 1.0, "yellow": 0.80, "red": 0.60, "unknown": 0.85}


def tier_for_recovery(score, green_min=GREEN_MIN, yellow_min=YELLOW_MIN):
    """None (no score synced yet) is its own tier, 'unknown', not green: a plan should not assume best case."""
    if score is None:
        return "unknown"
    if score >= green_min:
        return "green"
    if score >= yellow_min:
        return "yellow"
    return "red"


def downgrade_shape(shape, tier):
    if tier == "green":
        return shape
    if tier == "red":
        return EASIEST_SHAPE
    return SHAPE_DOWNGRADE.get(shape, shape)      # yellow / unknown: one step down


def prescribe(ceiling_tss, shape, tier):
    """-> (tss, shape). Never above the ceiling, whatever the tier."""
    return round(ceiling_tss * min(1.0, DURATION_SCALE[tier]), 1), downgrade_shape(shape, tier)


def should_push_today(score_found, standing_cleared=None):
    """The gate. No recovery score -> no workout (the 'unknown, push a reduced one anyway' behaviour was removed after
    it produced workouts on mornings when the data simply had not arrived).
    standing_cleared: your own 'is the athlete cleared for the full plan' flag. If that flag is missing or unreadable,
    pass None and the gate FAILS CLOSED (restricted) rather than assuming it is fine."""
    if standing_cleared is None:
        return False
    return bool(score_found) and bool(standing_cleared)
