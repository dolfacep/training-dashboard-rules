import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from rules import checks, pmc, quality, readiness, tss


class NormalizedPower(unittest.TestCase):
    def test_constant_power_is_that_power(self):
        np_w, active = tss.normalized_power([200] * 120)
        self.assertEqual(np_w, 200.0)
        self.assertEqual(active, 120)

    def test_too_short_is_none(self):
        self.assertEqual(tss.normalized_power([200] * 29), (None, None))
        self.assertEqual(tss.normalized_power([]), (None, None))

    def test_variable_power_scores_above_average(self):
        w = ([100] * 30 + [300] * 30) * 4
        np_w, _ = tss.normalized_power(w)
        self.assertGreater(np_w, sum(w) / len(w))

    def test_short_gap_is_forward_filled(self):
        times = list(range(0, 60)) + [70, 80, 90]      # 10 s gaps: smart recording, not pauses
        watts = [200] * len(times)
        np_w, active = tss.normalized_power(watts, times)
        self.assertEqual(np_w, 200.0)
        self.assertEqual(active, 91)                   # every second 0..90 counted

    def test_long_gap_is_a_pause_and_not_active_time(self):
        times = list(range(0, 60)) + [200]             # 140 s with no samples
        watts = [200] * len(times)
        np_w, active = tss.normalized_power(watts, times)
        # 60 s of samples + 60 s forward-filled (the gap rule is <= 60 s) + the last sample; seconds 120..199 are the pause
        self.assertEqual(active, 121)
        self.assertLess(np_w, 200.0)                   # zero-filled pause pulls the rolling mean down


class Tss(unittest.TestCase):
    def test_one_hour_at_ftp_is_100(self):
        self.assertEqual(tss.power_tss(200, 3600, 200), 100.0)

    def test_missing_inputs_are_none_not_zero(self):
        self.assertIsNone(tss.power_tss(None, 3600, 200))
        self.assertIsNone(tss.power_tss(200, 3600, None))
        self.assertIsNone(tss.hr_tss(None, 3600, 170))

    def test_hr_tss_at_threshold_is_100_per_hour(self):
        self.assertEqual(tss.hr_tss(170, 3600, 170), 100.0)

    def test_duration_prefers_moving_never_elapsed(self):
        self.assertEqual(tss.choose_duration(7000, 9000, 7100), 7000)
        self.assertEqual(tss.choose_duration(7000, 9000, None), 7000)

    def test_duration_uses_stream_only_when_it_exceeds_moving_by_5_percent(self):
        self.assertEqual(tss.choose_duration(7000, 9000, 7350), 7000)     # exactly +5%: not exceeded
        self.assertEqual(tss.choose_duration(7000, 9000, 7351), 7351)
        self.assertEqual(tss.choose_duration(None, 9000, None), 9000)     # last resort only

    def test_ftp_history_is_dated(self):
        hist = [("2026-04-16", 260), ("2026-03-14", 240), ("2026-04-11", 250)]
        self.assertIsNone(tss.ftp_on("2026-03-01", hist))
        self.assertEqual(tss.ftp_on("2026-03-14", hist), 240)
        self.assertEqual(tss.ftp_on("2026-04-12", hist), 250)
        self.assertEqual(tss.ftp_on("2026-09-01", hist), 260)

    def test_new_ftp_does_not_rewrite_old_rides(self):
        old = {"date": "2026-03-20", "np_watts": 180, "moving_s": 3600}
        before, _ = tss.activity_tss(old, [("2026-03-14", 240)], 170)
        after, _ = tss.activity_tss(old, [("2026-03-14", 240), ("2026-04-16", 260)], 170)
        self.assertEqual(before, after)

    def test_power_then_hr_then_none(self):
        hist = [("2026-01-01", 200)]
        self.assertEqual(tss.activity_tss({"date": "2026-02-01", "np_watts": 200, "moving_s": 3600}, hist, 170)[1], "power")
        self.assertEqual(tss.activity_tss({"date": "2026-02-01", "avg_hr": 150, "moving_s": 3600}, hist, 170)[1], "hr")
        self.assertEqual(tss.activity_tss({"date": "2026-02-01", "moving_s": 3600}, hist, 170), (None, "none"))

    def test_activity_before_first_ftp_falls_back_to_hr(self):
        a = {"date": "2020-01-01", "np_watts": 200, "avg_hr": 150, "moving_s": 3600}
        self.assertEqual(tss.activity_tss(a, [("2026-01-01", 200)], 170)[1], "hr")

    def test_empty_activity_cannot_claim_an_existing_row(self):
        self.assertIsNone(tss.select_row_to_update([("zwift", 80.0)], None))

    def test_closest_tss_row_is_chosen(self):
        self.assertEqual(tss.select_row_to_update([("a", 40.0), ("b", 150.0)], 140.0), ("b", 150.0))
        self.assertIsNone(tss.select_row_to_update([], 100.0))


class Pmc(unittest.TestCase):
    def test_constant_load_converges_to_that_load(self):
        d0 = dt.date(2026, 1, 1)
        daily = {(d0 + dt.timedelta(days=i)).isoformat(): 100.0 for i in range(400)}
        last = pmc.compute_pmc(daily, d0, d0 + dt.timedelta(days=399))[-1]
        self.assertAlmostEqual(last["ctl"], 100.0, delta=0.2)
        self.assertAlmostEqual(last["atl"], 100.0, delta=0.2)

    def test_tsb_is_yesterdays_form_not_todays(self):
        d0 = dt.date(2026, 1, 1)
        rows = pmc.compute_pmc({d0.isoformat(): 100.0}, d0, d0 + dt.timedelta(days=1))
        self.assertEqual(rows[0]["tsb"], 0.0)                         # before any training
        self.assertAlmostEqual(rows[1]["tsb"], rows[0]["ctl"] - rows[0]["atl"], delta=0.15)   # ctl/atl are rounded in the rows
        self.assertLess(rows[1]["tsb"], 0)                            # one hard day: fatigue > fitness

    def test_missing_days_are_rest_and_warmup_is_flagged(self):
        d0 = dt.date(2026, 1, 1)
        rows = pmc.compute_pmc({}, d0, d0 + dt.timedelta(days=50))
        self.assertTrue(all(r["tss"] == 0 for r in rows))
        self.assertTrue(rows[41]["warmup"])
        self.assertFalse(rows[42]["warmup"])


class Readiness(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(readiness.tier_for_recovery(None), "unknown")
        self.assertEqual(readiness.tier_for_recovery(67), "green")
        self.assertEqual(readiness.tier_for_recovery(66), "yellow")
        self.assertEqual(readiness.tier_for_recovery(34), "yellow")
        self.assertEqual(readiness.tier_for_recovery(33), "red")

    def test_gate_never_raises_above_the_ceiling(self):
        for tier in ("green", "yellow", "red", "unknown"):
            tss_, _ = readiness.prescribe(100, "sweetspot", tier)
            self.assertLessEqual(tss_, 100)

    def test_shape_downgrades(self):
        self.assertEqual(readiness.downgrade_shape("sweetspot", "green"), "sweetspot")
        self.assertEqual(readiness.downgrade_shape("sweetspot", "yellow"), "tempo")
        self.assertEqual(readiness.downgrade_shape("sweetspot", "unknown"), "tempo")
        self.assertEqual(readiness.downgrade_shape("sweetspot", "red"), "long")
        self.assertEqual(readiness.downgrade_shape("long", "yellow"), "long")

    def test_no_score_no_workout_and_fails_closed(self):
        self.assertFalse(readiness.should_push_today(False, True))
        self.assertFalse(readiness.should_push_today(True, None))     # unreadable standing flag -> restricted
        self.assertFalse(readiness.should_push_today(True, False))
        self.assertTrue(readiness.should_push_today(True, True))


class Quality(unittest.TestCase):
    def test_forces_after_three_downgrades(self):
        self.assertTrue(quality.should_force_quality([True, True, True], "yellow"))
        self.assertTrue(quality.should_force_quality([False, True, True, True], "green"))

    def test_red_always_wins(self):
        self.assertFalse(quality.should_force_quality([True, True, True], "red"))

    def test_short_or_broken_streak_never_forces(self):
        self.assertFalse(quality.should_force_quality([True, True], "green"))
        self.assertFalse(quality.should_force_quality([True, False, True], "green"))
        self.assertFalse(quality.should_force_quality([], "green"))


class Health(unittest.TestCase):
    def test_stale(self):
        now = dt.datetime(2026, 1, 10, 12)
        self.assertTrue(checks.is_stale(None, now))
        self.assertFalse(checks.is_stale(now - dt.timedelta(hours=48), now))
        self.assertTrue(checks.is_stale(now - dt.timedelta(hours=49), now))

    def test_failures_alert_once_on_the_second_in_a_row(self):
        s, a = checks.next_failure_state(0, False)
        self.assertEqual((s, a), (1, False))
        s, a = checks.next_failure_state(s, False)
        self.assertEqual((s, a), (2, True))
        s, a = checks.next_failure_state(s, False)
        self.assertEqual((s, a), (3, False))          # not repeated every run
        self.assertEqual(checks.next_failure_state(s, True), (0, False))


class Drift(unittest.TestCase):
    BAND, TSB = (-7.0, 1.5), 8.0

    def rows(self, ctl_gap, tsb_gap, n=3):
        return [{"own_ctl": 70 + ctl_gap, "ref_ctl": 70, "own_atl": 60, "ref_atl": 60,
                 "own_tsb": tsb_gap, "ref_tsb": 0} for _ in range(n)]

    def test_baseline_ok_and_boundaries_inclusive(self):
        self.assertEqual(checks.evaluate_drift(self.rows(-3.0, -1.0), self.BAND, self.TSB)["status"], "ok")
        self.assertEqual(checks.evaluate_drift(self.rows(-7.0, 0), self.BAND, self.TSB)["status"], "ok")
        self.assertEqual(checks.evaluate_drift(self.rows(1.5, 0), self.BAND, self.TSB)["status"], "ok")
        self.assertEqual(checks.evaluate_drift(self.rows(-7.1, 0), self.BAND, self.TSB)["status"], "drift")
        self.assertEqual(checks.evaluate_drift(self.rows(1.6, 0), self.BAND, self.TSB)["status"], "drift")

    def test_tsb_gap_either_direction(self):
        self.assertEqual(checks.evaluate_drift(self.rows(-3, 8.0), self.BAND, self.TSB)["status"], "ok")
        self.assertEqual(checks.evaluate_drift(self.rows(-3, -8.5), self.BAND, self.TSB)["status"], "drift")

    def test_too_few_days_is_insufficient_not_ok(self):
        self.assertEqual(checks.evaluate_drift(self.rows(-3, 0, n=1), self.BAND, self.TSB)["status"], "insufficient")

    def test_atl_alone_never_alerts(self):
        r = self.rows(-3, 0)
        for x in r:
            x["own_atl"] = 200
        v = checks.evaluate_drift(r, self.BAND, self.TSB)
        self.assertEqual(v["status"], "ok")
        self.assertGreater(v["atl_gap"], 100)


class Reconcile(unittest.TestCase):
    TODAY = dt.date(2026, 6, 15)

    def ride(self, d, secs=3600, name="r"):
        return {"date": d, "name": name, "moving_time": secs}

    def row(self, d, tss_=50.0, name="r"):
        return {"date": d, "name": name, "tss": tss_}

    def test_clean(self):
        self.assertEqual(checks.find_missing([self.ride("2026-06-10")], [self.row("2026-06-10")], self.TODAY), {})

    def test_missing_and_fewer(self):
        m = checks.find_missing([self.ride("2026-06-10")], [], self.TODAY)
        self.assertEqual(list(m), ["2026-06-10:missing"])
        f = checks.find_missing([self.ride("2026-06-10"), self.ride("2026-06-10", name="b")], [self.row("2026-06-10")], self.TODAY)
        self.assertEqual(list(f), ["2026-06-10:fewer"])

    def test_no_tss_only_for_long_rides_and_zero_counts(self):
        self.assertEqual(checks.find_missing([self.ride("2026-06-10", 1200)], [self.row("2026-06-10", None)], self.TODAY), {})
        k = checks.find_missing([self.ride("2026-06-10", 3600)], [self.row("2026-06-10", 0)], self.TODAY)
        self.assertEqual(list(k), ["2026-06-10:no_tss:r"])

    def test_tiny_rides_today_and_old_days_ignored(self):
        self.assertEqual(checks.find_missing([self.ride("2026-06-10", 300)], [], self.TODAY), {})
        self.assertEqual(checks.find_missing([self.ride("2026-06-15")], [], self.TODAY), {})
        self.assertEqual(checks.find_missing([self.ride("2026-05-01")], [], self.TODAY), {})

    def test_other_days_rows_do_not_mask_a_missing_ride(self):
        m = checks.find_missing([self.ride("2026-06-10")], [self.row("2026-06-11")], self.TODAY)
        self.assertEqual(list(m), ["2026-06-10:missing"])


if __name__ == "__main__":
    unittest.main()
