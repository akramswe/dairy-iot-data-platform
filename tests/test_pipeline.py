import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from dairy.generate import generate
from dairy.quality import read_batch, validate, write_rejections
from dairy.report import report
from dairy.warehouse import load_local, build_local, render_sql


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "events.jsonl"
        self.db = self.root / "warehouse.sqlite"
        generate(self.source, cows=7, days=3)
        self.batch = read_batch(self.source)

    def test_batch_accounting(self):
        self.assertEqual(len(self.batch.rows), 504)
        self.assertEqual(self.batch.duplicates, 1)
        self.assertEqual(len(self.batch.rejected), 3)
        self.assertEqual(self.batch.total, 508)
        path = self.root / "rejects.jsonl"
        write_rejections(path, self.batch)
        self.assertEqual(len(path.read_text().splitlines()), 3)

    def test_reproducible_generator(self):
        other = self.root / "other.jsonl"
        generate(other, cows=7, days=3)
        self.assertEqual(self.source.read_bytes(), other.read_bytes())

    def test_validation(self):
        row = self.batch.rows[0]
        for change in ({"temperature_c": 100}, {"activity_steps": True}, {"rumination_minutes": 1.2},
                       {"event_ts": "2025-01-01T10:00:00"}, {"cow_id": " "}, {"water_liters": float("nan")}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate({**row, **change})
        normalized = validate({**row, "event_ts": "2025-01-01T01:00:00+01:00"})
        self.assertEqual(normalized["event_ts"], "2025-01-01T00:00:00+00:00")

    def test_conflicting_duplicate(self):
        first = self.batch.rows[0]
        path = self.root / "conflict.jsonl"
        path.write_text(json.dumps(first) + "\n" + json.dumps({**first, "temperature_c": 40}) + "\n")
        batch = read_batch(path)
        self.assertEqual(batch.rows, [first])
        self.assertIn("conflicting duplicate", batch.rejected[0]["reason"])

    def test_replay_models_and_report(self):
        self.assertEqual(load_local(self.batch.rows, self.db), 504)
        self.assertEqual(load_local(self.batch.rows, self.db), 0)
        counts = build_local(self.db)
        self.assertEqual(counts, {"stg_sensor_events": 504, "dim_cows": 7, "fct_cow_daily": 21, "fct_farm_daily": 9})
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(con.execute("select sum(reading_count) from fct_farm_daily").fetchone()[0], 504)
            self.assertGreater(con.execute("select sum(review_flag) from fct_cow_daily").fetchone()[0], 0)
        output = self.root / "report.html"
        report(self.db, output)
        self.assertIn("504", output.read_text())
        self.assertEqual(build_local(self.db), counts)

    def test_second_batch(self):
        load_local(self.batch.rows, self.db)
        generate(self.source, cows=7, days=1, start="2025-01-04", inject_errors=False)
        self.assertEqual(load_local(read_batch(self.source).rows, self.db), 168)
        self.assertEqual(build_local(self.db)["fct_cow_daily"], 28)

    def test_empty_batch(self):
        self.assertEqual(load_local([], self.db), 0)
        self.assertTrue(all(v == 0 for v in build_local(self.db).values()))

    def test_sql_renderer_rejects_unknown_jinja(self):
        with self.assertRaises(ValueError):
            render_sql("select {{ unsupported() }}")


if __name__ == "__main__":
    unittest.main()
