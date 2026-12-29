from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "metric_bench.py"


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class MetricBenchTest(unittest.TestCase):
    def test_values_p90_baseline_and_target_lower_is_better(self) -> None:
        proc = _run_cli(
            "--values",
            "210,220,240,250,260,270,280,290,300,310",
            "--stat",
            "p90",
            "--unit",
            "s",
            "--direction",
            "lower",
            "--baseline",
            "360",
            "--target",
            "300",
            "--min-gain-pct",
            "5",
            "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["count"], 10)
        self.assertEqual(data["unit"], "s")
        self.assertAlmostEqual(data["p90"], 301.0, places=2)
        self.assertAlmostEqual(data["current"], 301.0, places=2)
        self.assertTrue(data["improved"])
        self.assertFalse(data["target_met"])
        self.assertGreater(data["gain_pct"], 15.0)

    def test_noise_gain_below_threshold_is_not_improved(self) -> None:
        proc = _run_cli(
            "--values",
            "99,99,99",
            "--baseline",
            "100",
            "--direction",
            "lower",
            "--min-gain-pct",
            "3",
            "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertFalse(data["improved"])
        self.assertAlmostEqual(data["gain_pct"], 1.0, places=2)

    def test_higher_is_better_and_target_met(self) -> None:
        proc = _run_cli(
            "--values",
            "55,58,60",
            "--direction",
            "higher",
            "--baseline",
            "45",
            "--target",
            "58",
            "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["improved"])
        self.assertTrue(data["target_met"])
        self.assertAlmostEqual(data["delta"], 13.0, places=2)

    def test_cmd_regex_extraction_with_warmup(self) -> None:
        cmd = f'"{sys.executable}" -c "print(\'bundle_kb=184.5\')"'
        proc = _run_cli(
            "--cmd",
            cmd,
            "--runs",
            "3",
            "--warmup",
            "1",
            "--regex",
            r"bundle_kb=([0-9.]+)",
            "--unit",
            "KB",
            "--baseline",
            "240",
            "--target",
            "200",
            "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["count"], 3)
        self.assertEqual(data["unit"], "KB")
        self.assertAlmostEqual(data["median"], 184.5, places=2)
        self.assertTrue(data["improved"])
        self.assertTrue(data["target_met"])

    def test_cmd_wall_clock_and_nonzero_exit(self) -> None:
        ok_cmd = f'"{sys.executable}" -c "pass"'
        ok = _run_cli("--cmd", ok_cmd, "--runs", "2", "--json")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        data = json.loads(ok.stdout)
        self.assertEqual(data["unit"], "ms")
        self.assertEqual(data["count"], 2)
        self.assertGreaterEqual(data["min"], 0.0)

        bad_cmd = f'"{sys.executable}" -c "import sys; sys.exit(3)"'
        bad = _run_cli("--cmd", bad_cmd, "--runs", "1")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("exit=3", bad.stderr)


if __name__ == "__main__":
    unittest.main()
