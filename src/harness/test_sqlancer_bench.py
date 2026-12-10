"""Unit tests for src/harness/sqlancer_bench.py."""
from __future__ import annotations

import csv
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import sqlancer_bench as sb  # noqa: E402


class TestSqlancerBench(unittest.TestCase):
    def test_build_cmd_and_dry_run(self):
        with tempfile.TemporaryDirectory() as td:
            rep_dir = Path(td) / "rep1"
            meta = sb.run_single_rep(
                jar=Path("/opt/sqlancer/target/sqlancer-2.0.0.jar"),
                engine="tidb",
                oracle="NoREC",
                rep_dir=rep_dir,
                timeout_seconds=600,
                dry_run=True,
            )
            self.assertTrue((rep_dir / "meta.json").exists())
            self.assertEqual(meta["engine"], "tidb")
            self.assertEqual(meta["oracle"], "NoREC")
            self.assertIn("--log-each-select", meta["raw_command"])
            self.assertIn("--num-threads", meta["raw_command"])
            self.assertIn("4000", meta["raw_command"])

    def test_refuses_long_run_without_flag(self):
        with tempfile.TemporaryDirectory() as td:
            old_argv = sys.argv
            sys.argv = [
                "sqlancer_bench.py",
                "run",
                "--jar",
                str(Path(td) / "sqlancer.jar"),
                "--engine",
                "mysql",
                "--oracle",
                "NoREC",
                "--timeout-seconds",
                "43200",
                "--dry-run",
            ]
            try:
                with self.assertRaises(SystemExit):
                    sb.main()
            finally:
                sys.argv = old_argv

    def test_analyze_qps_dedup_and_known_issue_match(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rep1 = root / "rep1"
            rep2 = root / "rep2"
            (rep1 / "logs" / "tidb").mkdir(parents=True)
            (rep2 / "logs" / "tidb").mkdir(parents=True)

            (rep1 / "meta.json").write_text(
                json.dumps({
                    "engine": "tidb",
                    "oracle": "WHERE",
                    "elapsed_seconds": 10.0,
                    "started_epoch": 1000.0,
                })
            )
            (rep2 / "meta.json").write_text(
                json.dumps({
                    "engine": "tidb",
                    "oracle": "WHERE",
                    "elapsed_seconds": 10.0,
                    "started_epoch": 2000.0,
                })
            )

            # database0-cur.log has 1 DBSTMT (skipped), 2 setup, 3 SELECTs => 5 total statements
            cur_log = "\n".join([
                "-- comment",
                "USE database0;",
                "CREATE TABLE t0(c0 INT); -- 5ms;",
                "INSERT INTO t0 VALUES (1); -- 3ms;",
                "SELECT * FROM t0 WHERE c0 = 1; -- 12ms;",
                "SELECT * FROM t0 WHERE NOT (c0 = 1); -- 10ms;",
                "WITH cte AS (SELECT 1) SELECT * FROM cte; -- 10ms;",
            ])
            (rep1 / "logs" / "tidb" / "database0-cur.log").write_text(cur_log)
            (rep2 / "logs" / "tidb" / "database0-cur.log").write_text(cur_log)

            # Bug matching known TiDB #74145 shape + same duplicate signature across rep1 and rep2
            bug1 = "\n".join([
                "-- java.lang.AssertionError: the content of the query result is different!",
                "CREATE TABLE t1(id INT PRIMARY KEY, k INT);",
                "CREATE TABLE t2(id INT PRIMARY KEY, k INT, a INT, KEY ix0(((a IS NULL))));",
                "SELECT t1.id FROM t1 LEFT JOIN t2 ON t1.k = t2.k WHERE (t2.a IS NULL) = 1;",
            ])
            p1 = rep1 / "logs" / "tidb" / "database0.log"
            p2 = rep2 / "logs" / "tidb" / "database1.log"
            p1.write_text(bug1)
            p2.write_text(bug1.replace("t1", "t9"))
            os.utime(p1, (1042.5, 1042.5))
            os.utime(p2, (2100.0, 2100.0))

            smoke_dir = root / "smoke_out"
            csv_out = root / "out.csv"
            report = sb.analyze_directory(root, copy_smoke_dir=smoke_dir)
            sb.write_results_csv(report["unique_bugs"], csv_out)

            self.assertEqual(len(report["reps"]), 2)
            self.assertEqual(report["reps"][0]["total_statements"], 5)
            self.assertEqual(report["reps"][0]["select_queries"], 3)
            self.assertEqual(report["reps"][0]["qps"], 0.5)
            self.assertEqual(report["total_raw_bug_logs"], 2)
            # Duplicate across rep1 & rep2 collapses to 1 unique bug (earliest at 42.5s)
            self.assertEqual(len(report["unique_bugs"]), 1)
            u = report["unique_bugs"][0]
            self.assertEqual(u["matched_issue"], "74145")
            self.assertEqual(u["relation"], "rediscovery")
            self.assertEqual(u["ours"], "true")
            self.assertEqual(u["time_found_sec"], 42.5)
            self.assertTrue((smoke_dir / "tidb" / "WHERE" / "rep1" / "database0.log").exists())

            with open(csv_out) as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["matched_issue"], "74145")

            self.assertEqual(len(report["by_config"]), 1)
            cfg = report["by_config"][0]
            self.assertEqual(cfg["per_rep_unique"], [1, 1])
            self.assertEqual(cfg["median_unique_bugs"], 1.0)
            self.assertEqual(cfg["median_qps"], 0.5)
            self.assertEqual(len(cfg["bugs_over_time"]), 1)
            self.assertEqual(cfg["bugs_over_time"][0]["time_sec"], 42.5)

            tex = sb.format_rq2_latex_table(report["by_config"])
            self.assertIn("tidb & WHERE & 1, 1 & 1.0 & 0.5", tex)


if __name__ == "__main__":
    unittest.main()
