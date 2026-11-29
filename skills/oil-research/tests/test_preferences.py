from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "preferences.py"
SPEC = importlib.util.spec_from_file_location("research_preferences", SCRIPT_PATH)
assert SPEC and SPEC.loader
preferences = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preferences)


def run_cli(home: Path | None, *args: str, env_home: Path | None = None, stdin: str | None = None) -> tuple[int, dict]:
    env = {k: v for k, v in os.environ.items() if k != preferences.HOME_ENV}
    cmd = [sys.executable, str(SCRIPT_PATH)]
    if home is not None:
        cmd += ["--home", str(home)]
    if env_home is not None:
        env[preferences.HOME_ENV] = str(env_home)
    proc = subprocess.run([*cmd, *args], capture_output=True, text=True, env=env, input=stdin, check=False)
    return proc.returncode, json.loads(proc.stdout)


class ResearchPreferencesTest(unittest.TestCase):
    def test_set_get_and_unset_oil_research_preferences(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            code, payload = run_cli(
                home,
                "set",
                "oil-research",
                "--all-hosts",
                "--text",
                "长调研报告统一保存到 ~/.oil-dev/research/。\n并行调研子 Agent 最多 3 个。",
            )
            self.assertEqual(code, 0, payload)
            self.assertEqual(payload["skill"], "oil-research")

            code, payload = run_cli(
                home,
                "set",
                "oil-research",
                "--host",
                "agy",
                "--text",
                "- 用 research 子 Agent 并行查证，动态页面交给 browser。",
            )
            self.assertEqual(code, 0, payload)
            self.assertEqual(payload["host"], "antigravity")

            _, fetched = run_cli(home, "get", "oil-research", "--host", "antigravity")
            self.assertTrue(fetched["configured"])
            self.assertIn("~/.oil-dev/research/", fetched["shared"])
            self.assertIn("browser", fetched["host_text"])

            _, shown = run_cli(home, "show")
            self.assertIn("oil-research", shown["skills"])

            code, removed = run_cli(home, "unset", "oil-research", "--host", "agy")
            self.assertEqual(code, 0, removed)
            self.assertTrue(removed["removed"])
            _, after = run_cli(home, "get", "oil-research", "--host", "antigravity")
            self.assertEqual(after["host_text"], "")
            self.assertIn("最多 3 个", after["shared"])


if __name__ == "__main__":
    unittest.main()
