import unittest
from pathlib import Path

import pandas as pd

from feed_check import check_all, check_feed, load_config, render_sql
from feed_check.drill import detect_stale

EX = Path(__file__).resolve().parents[1] / "examples"


def by_id(results):
    return {(r.subject, r.control_id): r.status for r in results}


class FeedTests(unittest.TestCase):
    def setUp(self):
        self.feeds = load_config(EX / "feeds.yaml")

    def test_fresh_feed_passes_freshness(self):
        res = by_id(check_all(self.feeds, as_of="2026-11-30T12:00:00Z"))
        self.assertEqual(res[("supplier_lead_time", "FEED-01")], "pass")

    def test_old_feed_fails_freshness(self):
        res = by_id(check_all(self.feeds, as_of="2026-12-02T12:00:00Z"))
        self.assertEqual(res[("supplier_lead_time", "FEED-01")], "fail")
        self.assertEqual(res[("machine_sensors", "FEED-01")], "fail")

    def test_missing_values_and_duplicate_keys(self):
        results = check_all(self.feeds, as_of="2026-11-30T12:00:00Z")
        fails = [r.detail for r in results if r.subject == "supplier_lead_time" and r.status == "fail"]
        self.assertTrue(any("lead_time_days" in d for d in fails))
        self.assertTrue(any("duplicate" in d for d in fails))

    def test_stuck_feed_detected_on_second_load(self):
        state = {}
        check_all(self.feeds, as_of="2026-11-30T12:00:00Z", state=state)
        res = by_id(check_all(self.feeds, as_of="2026-11-30T13:00:00Z", state=state))
        self.assertEqual(res[("supplier_lead_time", "FEED-06")], "fail")

    def test_missing_timestamp_column(self):
        df = pd.DataFrame({"a": [1]})
        res = check_feed(df, {"id": "x", "timestamp_column": "ts"})
        self.assertEqual(res[0].status, "fail")

    def test_sql_rendering(self):
        sql = render_sql(self.feeds[0])
        self.assertIn("FEED-01", sql)
        self.assertIn('"lead_time_days" IS NULL', sql)
        self.assertIn("GROUP BY", sql)
        self.assertIn("DATEDIFF", render_sql(self.feeds[0], dialect="sqlserver"))

    def test_drill_adapter(self):
        t = pd.date_range("2026-11-01", periods=24, freq="h", tz="UTC")
        batch = pd.DataFrame({"timestamp": t, "x": range(24)})
        batch.attrs["as_of"] = t[-1] + pd.Timedelta(hours=1)
        state = {}
        self.assertFalse(detect_stale(batch, batch, state))
        late = batch.copy(); late.attrs["as_of"] = t[-1] + pd.Timedelta(hours=60)
        self.assertTrue(detect_stale(late, batch, {}))


if __name__ == "__main__":
    unittest.main()
