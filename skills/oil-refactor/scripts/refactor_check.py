#!/usr/bin/env python3
"""采集重构改动的客观事实：纯搬移 vs 新增修改行统计、受影响模块与文件行数变化、测试文件增减提示（仅用 Python 3.10+ 标准库）。"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

if sys.version_info < (3, 10):
    sys.stderr.write("错误：需要 Python 3.10 或更高版本。\n")
    raise SystemExit(2)


def _load_sibling_diff_module() -> Any:
    path = Path(__file__).resolve().with_name("refactor_diff.py")
    spec = importlib.util.spec_from_file_location("_oil_refactor_diff", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_diff = _load_sibling_diff_module()
_parse_color_moved_counts = _diff.parse_color_moved_counts
CONTRACT_VERSION = 1


# ---- 项目开发约定（oil-dev）解析：四个脚本各带一份逐字相同的副本，由仓库级测试校验 ----
DEV_PROFILE_FILES = ("AGENTS.md", "CLAUDE.md")
DEV_PROFILE_KEYS = {
    "静态": "static_check",
    "静态检查": "static_check",
    "static-check": "static_check",
    "快测": "quick_test",
    "快测命令": "quick_test",
    "quick-test": "quick_test",
    "重测": "full_test",
    "重测命令": "full_test",
    "full-test": "full_test",
    "门禁": "merge_gate",
    "合并门禁": "merge_gate",
    "merge-gate": "merge_gate",
    "验收": "acceptance",
    "真实环境验收": "acceptance",
    "acceptance": "acceptance",
    "高风险": "high_risk",
    "高风险目录": "high_risk",
    "high-risk": "high_risk",
    "禁改": "do_not_edit",
    "禁改目录": "do_not_edit",
    "do-not-edit": "do_not_edit",
    "重构建": "heavy_build",
    "重构建触发": "heavy_build",
    "heavy-build": "heavy_build",
    "文件上限": "file_limit",
    "file-limit": "file_limit",
}
DEV_PROFILE_LABELS = {
    "static_check": "静态",
    "quick_test": "快测",
    "full_test": "重测",
    "merge_gate": "门禁",
    "acceptance": "验收",
    "high_risk": "高风险",
    "do_not_edit": "禁改",
    "heavy_build": "重构建",
    "file_limit": "文件上限",
}
DEV_PROFILE_GLOB_KEYS = {"high_risk", "do_not_edit", "heavy_build"}
DEV_PROFILE_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
DEV_PROFILE_ITEM_RE = re.compile(r"^\s*[-*+]\s+([^:：]+?)\s*[:：]\s*(.*)$")
DEV_PROFILE_CODE_RE = re.compile(r"`([^`]+)`")


def _load_dev_profile(root: Path) -> dict[str, Any] | None:
    """读取 AGENTS.md（或 CLAUDE.md）里标题含 oil-dev 的开发约定小节；没有这一节时返回 None。"""
    for name in DEV_PROFILE_FILES:
        path = root / name
        if not path.is_file() or path.is_symlink():
            continue
        lines = path.read_bytes()[:200_000].decode("utf-8", errors="ignore").splitlines()
        level = 0
        start_line = 0
        in_fence = False
        values: dict[str, list[str]] = {}
        for line_no, line in enumerate(lines, start=1):
            if line.lstrip().startswith(("```", "~~~")):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            heading = DEV_PROFILE_HEADING_RE.match(line)
            if heading:
                depth = len(heading.group(1))
                if start_line and depth <= level:
                    break
                if not start_line and "oil-dev" in heading.group(2).lower():
                    level, start_line = depth, line_no
                continue
            item = DEV_PROFILE_ITEM_RE.match(line) if start_line else None
            if not item:
                continue
            key = DEV_PROFILE_KEYS.get(re.sub(r"[*`_]", "", item.group(1)).strip().lower())
            if not key:
                continue
            raw = item.group(2).strip()
            found = DEV_PROFILE_CODE_RE.findall(raw)
            if not found and raw:
                found = re.split(r"[、,，]", raw) if key in DEV_PROFILE_GLOB_KEYS else [raw]
            values.setdefault(key, []).extend(v.strip() for v in found if v.strip())
        if start_line:
            return {"source": f"{name}:{start_line}", **values}
    return None


def analyze_refactor(
    workspace: Path,
    base: str | None = None,
    staged: bool = False,
    include_untracked: bool = True,
) -> dict[str, Any]:
    root = workspace.expanduser().resolve()
    if not root.is_dir():
        return {"contract_version": CONTRACT_VERSION, "status": "ERROR", "error": f"找不到目录：{workspace}"}
    rc, _, err = _diff.run_git(root, ["rev-parse", "--is-inside-work-tree"])
    if rc != 0:
        return {"contract_version": CONTRACT_VERSION, "status": "ERROR", "error": f"不是 Git 仓库：{err.strip() or root}"}

    scope, range_args, parsed, moved_info, diff_err, auto_fallback = _diff.resolve_diff(
        root, base, staged, include_untracked
    )
    if diff_err or scope is None:
        return {"contract_version": CONTRACT_VERSION, "status": "ERROR", "error": diff_err or "无法读取 Git 改动"}

    profile = _load_dev_profile(root)
    existing_limit, new_limit = _diff.resolve_file_limits(profile)
    end_ref = _diff.resolve_end_ref(range_args)
    files: list[dict[str, Any]] = []
    module_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"files": 0, "added": 0, "deleted": 0})
    shrunk_oversized: list[dict[str, Any]] = []
    growing_oversized: list[dict[str, Any]] = []
    untracked_files: list[str] = []
    test_added, test_modified, test_deleted = [], [], []
    test_lines_added = test_lines_deleted = 0

    for rel in sorted(parsed):
        info = parsed[rel]
        total_lines = (
            0
            if info.get("status") == "deleted" or info.get("binary")
            else _diff.count_lines_at(root, rel, end_ref)
        )
        net = info["added"] - info["deleted"]
        is_test = _diff.is_test_path(rel)
        entry: dict[str, Any] = {
            "path": rel, "status": info.get("status", "modified"), "added": info["added"],
            "deleted": info["deleted"], "net_lines": net, "total_lines": total_lines, "is_test": is_test,
        }
        for opt in ("old_path", "binary", "untracked"):
            if info.get(opt):
                entry[opt] = info[opt]
        if info.get("untracked"):
            untracked_files.append(rel)
        files.append(entry)

        bucket = _diff.module_bucket(rel)
        module_stats[bucket]["files"] += 1
        module_stats[bucket]["added"] += info["added"]
        module_stats[bucket]["deleted"] += info["deleted"]

        if is_test:
            test_lines_added += info["added"]
            test_lines_deleted += info["deleted"]
            if entry["status"] == "deleted":
                test_deleted.append(rel)
            elif entry["status"] in {"added", "untracked"}:
                test_added.append(rel)
            else:
                test_modified.append(rel)

        ext = Path(rel).suffix.lower()
        if entry["status"] != "deleted" and not entry.get("binary") and ext and ext not in _diff.DATA_OR_DOC_EXTS:
            prior_lines = max(0, total_lines - net)
            if entry["status"] in {"added", "untracked"} and total_lines > new_limit:
                growing_oversized.append({"path": rel, "total_lines": total_lines, "net_lines": net, "reason": "new_file_over_limit"})
            elif total_lines > existing_limit and net > 0:
                growing_oversized.append({"path": rel, "total_lines": total_lines, "net_lines": net, "reason": "oversized_file_growing"})
            elif prior_lines > existing_limit and net < 0:
                shrunk_oversized.append({"path": rel, "prior_lines": prior_lines, "total_lines": total_lines, "net_lines": net})

    color_moved_ok = bool(moved_info.get("color_moved_available", True))
    tracked_changed = (
        moved_info["moved_added"] + moved_info["moved_deleted"]
        + moved_info["non_moved_added"] + moved_info["non_moved_deleted"]
    )
    moved_total = moved_info["moved_added"] + moved_info["moved_deleted"]
    moved_ratio = (round(moved_total / tracked_changed, 3) if tracked_changed else 0.0) if color_moved_ok else None
    test_warnings: list[str] = []
    if test_deleted:
        test_warnings.append(f"删除了 {len(test_deleted)} 个测试文件，需确认测试总数未减少")
    if test_lines_deleted > test_lines_added:
        test_warnings.append(f"测试文件净删 {test_lines_deleted - test_lines_added} 行（+{test_lines_added}/-{test_lines_deleted}），需核对未删除或放宽既有测试")

    verify_cmd = "git diff --color-moved=dimmed-zebra --color-moved-ws=ignore-space-change" + (
        f" {' '.join(range_args)}" if range_args else ""
    )
    return {
        "contract_version": CONTRACT_VERSION, "status": "OK", "workspace": str(root),
        "scope": scope, "auto_fallback": auto_fallback, "color_moved_command": verify_cmd,
        "summary": {
            "changed_files": len(files), "deleted_files": sum(1 for f in files if f["status"] == "deleted"),
            "total_added": sum(f["added"] for f in files), "total_deleted": sum(f["deleted"] for f in files),
            "untracked_files": untracked_files,
        },
        "move_analysis": {
            "color_moved_available": color_moved_ok,
            "color_moved_error": moved_info.get("color_moved_error"),
            "moved_added": moved_info["moved_added"], "moved_deleted": moved_info["moved_deleted"],
            "non_moved_added": moved_info["non_moved_added"], "non_moved_deleted": moved_info["non_moved_deleted"],
            "moved_ratio": moved_ratio,
            "renamed_files": moved_info.get("renamed_files", 0),
            "non_moved_lines": moved_info.get("non_moved_lines", []),
            "non_moved_lines_truncated": bool(moved_info.get("non_moved_lines_truncated", False)),
            "untracked_excluded_from_color_moved": bool(untracked_files),
        },
        "modules": [
            {"module": mod, **st, "net": st["added"] - st["deleted"]}
            for mod, st in sorted(module_stats.items(), key=lambda kv: (-kv[1]["files"], kv[0]))
        ],
        "file_line_limit": existing_limit, "shrunk_oversized_files": shrunk_oversized,
        "growing_oversized_files": growing_oversized,
        "tests": {
            "added_files": test_added, "modified_files": test_modified, "deleted_files": test_deleted,
            "lines_added": test_lines_added, "lines_deleted": test_lines_deleted, "warnings": test_warnings,
        },
        "dev_profile": profile, "files": files,
    }


def _print_human(report: dict[str, Any]) -> None:
    if report.get("status") != "OK":
        print(f"[ERROR] {report.get('error')}")
        return
    s, mv = report["summary"], report["move_analysis"]
    print(f"# 重构改动事实核对（范围：{report['scope']}）")
    if report.get("auto_fallback"):
        print("- 注意：工作区无未提交改动，已自动回退核对上述已提交范围；如需其他范围请传 `--base`。")
    print(f"- 改动总览：{s['changed_files']} 个文件（删除 {s['deleted_files']} 个），+{s['total_added']} / -{s['total_deleted']} 行")
    if not mv.get("color_moved_available", True):
        print(f"- 搬移统计不可用（需 Git 2.19+ 支持 --color-moved，请人工核对改动）：{mv.get('color_moved_error') or '未知错误'}")
    else:
        print(
            f"- 搬移统计（git color-moved）：纯搬移 +{mv['moved_added']}/-{mv['moved_deleted']} 行"
            f"（占已跟踪变动行 {round((mv['moved_ratio'] or 0.0) * 100, 1)}%），非搬移 +{mv['non_moved_added']}/-{mv['non_moved_deleted']} 行"
        )
    if mv.get("renamed_files"):
        print(f"- 提示：另有 {mv['renamed_files']} 个重命名文件主体已由 Git 折叠，不计入行级搬移占比")
    if mv.get("untracked_excluded_from_color_moved"):
        print(f"- 提示：存在 {len(s['untracked_files'])} 个未跟踪新文件，未纳入 color-moved 配对；如需精确配对可先 `git add -N` 或提交")
    if mv.get("non_moved_lines"):
        trunc_note = "（已截断，完整明细见 git diff）" if mv.get("non_moved_lines_truncated") else ""
        print(f"- 非搬移改动行明细（核对是否仅为 import/路径/可见性调整）{trunc_note}：")
        for item in mv["non_moved_lines"]:
            more = f"（仅展示前 {len(item['lines'])}/{item['total']} 行）" if item.get("truncated") else ""
            print(f"  - `{item['path']}`{more}")
            for line in item["lines"]:
                print(f"    {line}")
    print(f"- 供人在彩色终端复核的命令：`{report['color_moved_command']}`")
    if report["modules"]:
        print("- 受影响模块：" + ", ".join(f"`{m['module']}` ({m['files']} 文件, {m['net']:+d})" for m in report["modules"][:10]))
    if report["shrunk_oversized_files"]:
        print("- 超限文件拆减（可检查是否同步下调棘轮基线）：" + ", ".join(f"`{f['path']}` ({f['prior_lines']}→{f['total_lines']} 行)" for f in report["shrunk_oversized_files"][:10]))
    if report["growing_oversized_files"]:
        print(f"- [文件膨胀提醒] 超上限（{report['file_line_limit']} 行）且净增或新增超限：" + ", ".join(f"`{f['path']}` ({f['total_lines']} 行, {f['net_lines']:+d})" for f in report["growing_oversized_files"][:10]))
    tests = report["tests"]
    print(f"- 测试文件变动：新增 {len(tests['added_files'])}、修改 {len(tests['modified_files'])}、删除 {len(tests['deleted_files'])}（+{tests['lines_added']} / -{tests['lines_deleted']} 行）")
    for warn in tests["warnings"]:
        print(f"- [测试风险提醒] {warn}")
    profile = report.get("dev_profile")
    if profile:
        parts = [f"{DEV_PROFILE_LABELS[k]} `{profile[k][0]}`" for k in ("static_check", "quick_test", "merge_gate", "acceptance") if profile.get(k)]
        if parts:
            print(f"- 开发约定入口（`{profile['source']}`）：{'；'.join(parts)}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="采集重构改动的纯搬移统计、模块与文件行数变化及测试变动提示")
    parser.add_argument("--workspace", default=".", help="Git 仓库根目录")
    parser.add_argument("--base", help="对比基准分支或提交（如 main、HEAD~1）")
    parser.add_argument("--staged", action="store_true", help="仅核对暂存区改动")
    parser.add_argument("--no-untracked", action="store_true", help="不包含未跟踪的新文件")
    parser.add_argument("--json", action="store_true", dest="as_json", help="输出结构化 JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = analyze_refactor(Path(args.workspace), base=args.base, staged=args.staged, include_untracked=not args.no_untracked)
    print(json.dumps(report, ensure_ascii=False, indent=2)) if args.as_json else _print_human(report)
    return 0 if report.get("status") == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())
