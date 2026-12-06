import tempfile
import unittest
import sqlite3
from pathlib import Path
from pipeline import run

FIXTURES = Path(__file__).with_name("fixtures")
FILES = [FIXTURES / "batch_1.csv", FIXTURES / "batch_2.csv"]

class PipelineTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "crm.sqlite"

    def test_idempotent_replay(self):
        a = run(FILES, self.db)
        b = run(FILES, self.db)
        self.assertEqual(a["batch"], dict(read=11, inserted=7, duplicate=1, late=1, rejected=3))
        self.assertEqual(b["batch"]["inserted"], 0)
        self.assertEqual(b["batch"]["duplicate"], 8)
        self.assertEqual(a["metrics"], b["metrics"])
        self.assertEqual(b["metrics"]["quarantined_distinct"], 3)

    def test_late_events_count_in_funnel_but_do_not_rewind_deal(self):
        metrics = run(FILES, self.db)["metrics"]
        self.assertEqual(metrics["funnel_deals_ever_at_stage"]["qualified"], 1)
        self.assertEqual(metrics["current_stage_counts"]["proposal"], 1)
        self.assertEqual(metrics["open_pipeline_cents"], 200000)
        self.assertEqual(metrics["closed_win_rate"], 0.5)

    def test_conflict_does_not_override_original_event(self):
        run(FILES, self.db)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("select amount_cents from events where event_id='e04'").fetchone()[0], 200000)
            self.assertEqual(db.execute("select count(*) from quarantine").fetchone()[0], 3)

    def test_invalid_file_leaves_prior_batch_intact(self):
        run(FILES[:1], self.db)
        bad = self.db.with_suffix(".csv")
        bad.write_text("bad_header\nvalue\n")
        with self.assertRaisesRegex(ValueError, "Missing CSV headers"):
            run([bad], self.db)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("select count(*) from events").fetchone()[0], 5)

