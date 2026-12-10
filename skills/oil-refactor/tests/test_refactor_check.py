from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "refactor_check.py"
SPEC = importlib.util.spec_from_file_location("refactor_check", SCRIPT_PATH)
assert SPEC and SPEC.loader
refactor_check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(refactor_check)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True)


def _init_repo(root: Path) -> None:
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.email", "dev@example.com")
    _git(root, "config", "user.name", "Dev")
    _git(root, "config", "commit.gpgsign", "false")


class RefactorCheckTest(unittest.TestCase):
    def test_detects_pure_move_lines_and_shrunk_oversized_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            (root / "src" / "core").mkdir(parents=True)
            (root / "AGENTS.md").write_text(
                "# Rules\n\n## 开发约定（oil-dev）\n"
                "- 静态：`ruff check`\n"
                "- 快测：`pytest -q {target}`\n"
                "- 门禁：`make ci`\n"
                "- 验收：`make acceptance`\n"
                "- 文件上限：`100`\n",
                encoding="utf-8",
            )
            moved_block = "\n".join(
                f"def compute_metric_item_{i}(values, weight):\n    return sum(v * weight for v in values) + {i}"
                for i in range(15)
            )
            filler = "\n".join(f"CONST_{i} = {i}" for i in range(90))
            (root / "src" / "core" / "monolith.py").write_text(
                moved_block + "\n" + filler + "\n", encoding="utf-8"
            )
            _git(root, "add", ".")
            _git(root, "commit", "-m", "init")

            # A 类纯搬移：把 moved_block 原样移到新模块
            _git(root, "checkout", "-b", "refactor/split-metrics")
            (root / "src" / "core" / "monolith.py").write_text(
                "from .metrics import compute_metric_item_0\n" + filler + "\n", encoding="utf-8"
            )
            (root / "src" / "core" / "metrics.py").write_text(moved_block + "\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "refactor: pure move metrics")

            report = refactor_check.analyze_refactor(root, base="main")
            self.assertEqual(report["status"], "OK")
            mv = report["move_analysis"]
            self.assertGreaterEqual(mv["moved_added"], 25)
            self.assertGreaterEqual(mv["moved_deleted"], 25)
            self.assertEqual(mv["non_moved_added"], 1)  # 仅新增 1 行 import
            self.assertEqual(mv["non_moved_deleted"], 0)
            self.assertGreater(mv["moved_ratio"], 0.95)
            self.assertFalse(mv["untracked_excluded_from_color_moved"])

            # 超限大文件拆减被识别，同时开发约定含新增的静态与验收字段
            shrunk_paths = [f["path"] for f in report["shrunk_oversized_files"]]
            self.assertEqual(shrunk_paths, ["src/core/monolith.py"])
            self.assertEqual(report["dev_profile"]["static_check"], ["ruff check"])
            self.assertEqual(report["dev_profile"]["acceptance"], ["make acceptance"])

    def test_flags_deleted_tests_and_logic_edits_and_untracked_notice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            (root / "src").mkdir()
            (root / "tests").mkdir()
            (root / "src" / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
            (root / "tests" / "test_app.py").write_text(
                "def test_one():\n    assert True\n\ndef test_two():\n    assert True\n",
                encoding="utf-8",
            )
            _git(root, "add", ".")
            _git(root, "commit", "-m", "init")

            # 修改源码逻辑、删除既有测试文件、并留一个未跟踪文件
            (root / "src" / "app.py").write_text("def run():\n    return 2\n", encoding="utf-8")
            _git(root, "rm", "-q", "tests/test_app.py")
            (root / "src" / "new_part.py").write_text("x = 1\n", encoding="utf-8")

            report = refactor_check.analyze_refactor(root)
            self.assertEqual(report["status"], "OK")
            self.assertEqual(report["move_analysis"]["moved_added"], 0)
            self.assertGreaterEqual(report["move_analysis"]["non_moved_added"], 1)
            self.assertTrue(report["move_analysis"]["untracked_excluded_from_color_moved"])
            self.assertEqual(report["tests"]["deleted_files"], ["tests/test_app.py"])
            self.assertEqual(len(report["tests"]["warnings"]), 2)

    def test_handles_missing_workspace_and_non_git_dir(self) -> None:
        missing = refactor_check.analyze_refactor(Path("/nonexistent/oil-refactor-test-dir"))
        self.assertEqual(missing["status"], "ERROR")
        with tempfile.TemporaryDirectory() as tmp:
            non_git = refactor_check.analyze_refactor(Path(tmp))
            self.assertEqual(non_git["status"], "ERROR")


class RefactorCheckRegressionTest(unittest.TestCase):
    def test_color_moved_parser_keeps_lines_after_content_starting_with_plusplus(self) -> None:
        # hunk 内新增行内容以 "+++ " 开头时不得被误判为文件头而丢弃其后整段计数（ANSI 32=新增绿）。
        colored = (
            "diff --git a/a.py b/a.py\n"
            "@@ -1,1 +1,2 @@\n"
            "\x1b[32m+++ looks-like-header\x1b[m\n"
            "\x1b[32m+next-added\x1b[m\n"
            "\x1b[36m+moved-added\x1b[m\n"
        )
        counts = refactor_check._parse_color_moved_counts(colored)
        self.assertEqual(counts["non_moved_added"], 2)
        self.assertEqual(counts["moved_added"], 1)

    def test_base_equal_current_branch_includes_dirty_worktree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            (root / "a.py").write_text("x = 1\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "init")
            (root / "a.py").write_text("x = 2\n", encoding="utf-8")
            report = refactor_check.analyze_refactor(root, base="main")
            self.assertEqual(report["status"], "OK")
            self.assertEqual(report["summary"]["changed_files"], 1)
            self.assertEqual(report["files"][0]["path"], "a.py")

    def test_color_moved_ignores_custom_git_color_and_diff_config(self) -> None:
        """自定义 git color.diff.* 颠倒配色或关闭 color.ui 时，仍能靠显式 -c 锁定精准识别搬移行。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            # 在仓库本地配置里故意颠倒所有 diff / moved 颜色并开启 noprefix
            for key, val in (
                ("color.ui", "never"),
                ("color.diff.old", "cyan"),
                ("color.diff.new", "magenta"),
                ("color.diff.oldMoved", "green"),
                ("color.diff.newMoved", "red"),
                ("color.diff.oldMovedDimmed", "red"),
                ("color.diff.newMovedDimmed", "green"),
                ("color.diff.oldMovedAlternative", "green"),
                ("color.diff.newMovedAlternative", "red"),
                ("diff.noprefix", "true"),
            ):
                _git(root, "config", key, val)

            moved_block = "\n".join(
                f"def transform_record_{i}(payload, scale):\n    return [entry * scale + {i} for entry in payload]"
                for i in range(10)
            )
            (root / "origin.py").write_text(moved_block + "\nVALUE = 1\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "init")

            _git(root, "checkout", "-b", "refactor/custom-color")
            (root / "origin.py").write_text("from target import transform_record_0\nVALUE = 1\n", encoding="utf-8")
            (root / "target.py").write_text(moved_block + "\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "refactor: pure move under custom git colors")

            report = refactor_check.analyze_refactor(root, base="main")
            self.assertEqual(report["status"], "OK")
            mv = report["move_analysis"]
            self.assertGreaterEqual(mv["moved_added"], 18)
            self.assertGreaterEqual(mv["moved_deleted"], 18)
            self.assertEqual(mv["non_moved_added"], 1)
            self.assertEqual(mv["non_moved_deleted"], 0)
            self.assertTrue(mv["color_moved_available"])
            self.assertEqual(len(mv["non_moved_lines"]), 1)
            self.assertEqual(mv["non_moved_lines"][0]["path"], "origin.py")
            self.assertTrue(any("from target import transform_record_0" in ln for ln in mv["non_moved_lines"][0]["lines"]))

    def test_invalid_range_returns_error_and_nonzero_exit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            (root / "a.py").write_text("x = 1\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "init")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = refactor_check.main(["--workspace", str(root), "--base", "nonexistent_ref..HEAD", "--json"])
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["status"], "ERROR")
            self.assertTrue(payload["error"])

    def test_color_moved_failure_degrades_explicitly_without_faking_zero_ratio(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            (root / "a.py").write_text("x = 1\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "init")
            (root / "a.py").write_text("x = 2\n", encoding="utf-8")

            orig_run_git = refactor_check._diff.run_git

            def fake_run_git(r: Path, args: list[str]) -> tuple[int, str, str]:
                if any("--color-moved" in a for a in args):
                    return 129, "", "error: unknown option `color-moved=dimmed-zebra'"
                return orig_run_git(r, args)

            with mock.patch.object(refactor_check._diff, "run_git", side_effect=fake_run_git):
                report = refactor_check.analyze_refactor(root)
            self.assertEqual(report["status"], "OK")
            mv = report["move_analysis"]
            self.assertFalse(mv["color_moved_available"])
            self.assertIn("color-moved", mv["color_moved_error"])
            self.assertIsNone(mv["moved_ratio"])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                refactor_check._print_human(report)
            self.assertIn("Git 2.19+", buf.getvalue())

    def test_git_mv_with_import_edit_reports_renamed_files_and_non_moved_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            body = "\n".join(f"def fn_{i}():\n    return {i}" for i in range(15))
            (root / "old_mod.py").write_text("import os\n" + body + "\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "init")

            _git(root, "mv", "old_mod.py", "new_mod.py")
            (root / "new_mod.py").write_text("import sys\n" + body + "\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "refactor: rename module")

            report = refactor_check.analyze_refactor(root, base="HEAD~1..HEAD")
            self.assertEqual(report["status"], "OK")
            mv = report["move_analysis"]
            self.assertEqual(mv["renamed_files"], 1)
            self.assertTrue(any(item["path"] == "new_mod.py" for item in mv["non_moved_lines"]))
            all_lines = [ln for item in mv["non_moved_lines"] for ln in item["lines"]]
            self.assertTrue(any("import sys" in ln for ln in all_lines))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                refactor_check._print_human(report)
            human = buf.getvalue()
            self.assertIn("另有 1 个重命名文件主体已由 Git 折叠", human)
            self.assertIn("import sys", human)
            self.assertIn("供人在彩色终端复核", human)

    def test_historical_range_uses_commit_snapshot_not_dirty_worktree_for_prior_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _init_repo(root)
            (root / "AGENTS.md").write_text("## 开发约定（oil-dev）\n- 文件上限：`50`\n", encoding="utf-8")
            (root / "big.py").write_text("\n".join(f"v_{i} = {i}" for i in range(70)) + "\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "c1")
            c1 = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(root), text=True).strip()

            # c2 把大文件从 70 行拆减到 40 行
            (root / "big.py").write_text("\n".join(f"v_{i} = {i}" for i in range(40)) + "\n", encoding="utf-8")
            _git(root, "add", ".")
            _git(root, "commit", "-m", "c2")
            c2 = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(root), text=True).strip()

            # 后续工作区把 big.py 改到 10 行（不应污染 c1..c2 的历史行数计算）
            (root / "big.py").write_text("\n".join(f"v_{i} = {i}" for i in range(10)) + "\n", encoding="utf-8")

            report = refactor_check.analyze_refactor(root, base=f"{c1}..{c2}")
            self.assertEqual(report["status"], "OK")
            entry = next(f for f in report["files"] if f["path"] == "big.py")
            self.assertEqual(entry["total_lines"], 40)
            self.assertEqual(len(report["shrunk_oversized_files"]), 1)
            self.assertEqual(report["shrunk_oversized_files"][0]["prior_lines"], 70)
            self.assertEqual(report["shrunk_oversized_files"][0]["total_lines"], 40)


if __name__ == "__main__":
    unittest.main()
