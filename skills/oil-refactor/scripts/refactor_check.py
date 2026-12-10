#!/usr/bin/env python3
"""采集重构改动的客观事实：纯搬移 vs 新增修改行统计、受影响模块与文件行数变化、测试文件增减提示（仅用 Python 3.10+ 标准库）。"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

if sys.version_info < (3, 10):
    sys.stderr.write("错误：需要 Python 3.10 或更高版本。\n")
    raise SystemExit(2)

CONTRACT_VERSION = 1
DIFF_COMMON = ["--no-color", "--no-ext-diff", "--find-renames"]
MOVED_COLOR_ARGS = [
    "-c", "color.diff.old=red",
    "-c", "color.diff.new=green",
    "-c", "color.diff.oldMoved=magenta",
    "-c", "color.diff.newMoved=cyan",
    "-c", "color.diff.oldMovedAlternative=blue",
    "-c", "color.diff.newMovedAlternative=yellow",
    "-c", "color.diff.oldMovedDimmed=magenta",
    "-c", "color.diff.newMovedDimmed=cyan",
    "-c", "color.diff.oldMovedAlternativeDimmed=blue",
    "-c", "color.diff.newMovedAlternativeDimmed=yellow",
]
ANSI_RE = re.compile(r"\x1b\[([0-9;]*)m")
STATUS_NAMES = {
    "A": "added",
    "M": "modified",
    "D": "deleted",
    "R": "renamed",
    "C": "copied",
    "T": "typechange",
    "U": "unmerged",
}
DEFAULT_FILE_LINE_LIMIT = 500
DEFAULT_NEW_FILE_LINE_LIMIT = 400
DATA_OR_DOC_EXTS = {
    ".md", ".mdx", ".json", ".lock", ".yaml", ".yml", ".toml",
    ".svg", ".txt", ".csv", ".strings", ".stringsdict",
}
TEST_DIR_TOKENS = ("test", "tests", "__tests__", "spec", "specs", "e2e")
TEST_NAME_RE = re.compile(r"(?:^|[._-])(?:test|tests|spec|e2e)(?:[._-]|$)", re.IGNORECASE)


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


def _run_git(root: Path, args: list[str]) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotePath=false", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except OSError as exc:
        return 1, "", str(exc)


def _count_lines(path: Path) -> int:
    try:
        return len(path.read_bytes()[:512_000].decode("utf-8", errors="ignore").splitlines())
    except OSError:
        return 0


def _resolve_file_limits(profile: dict[str, Any] | None) -> tuple[int, int]:
    if profile:
        for raw in profile.get("file_limit", []):
            match = re.search(r"\b(\d+)\b", str(raw))
            if match:
                val = int(match.group(1))
                if 50 <= val <= 100_000:
                    return val, val
    return DEFAULT_FILE_LINE_LIMIT, DEFAULT_NEW_FILE_LINE_LIMIT


def _is_test_path(rel_path: str) -> bool:
    parts = Path(rel_path).parts
    if any(seg.lower() in TEST_DIR_TOKENS for seg in parts[:-1]):
        return True
    stem = Path(rel_path).stem
    return bool(TEST_NAME_RE.search(stem))


def _module_bucket(rel_path: str) -> str:
    parts = Path(rel_path).parts
    if len(parts) <= 1:
        return "(root)"
    if len(parts) == 2:
        return parts[0]
    return f"{parts[0]}/{parts[1]}"


def _parse_numstat_z(out: str) -> dict[str, dict[str, Any]]:
    stats: dict[str, dict[str, Any]] = {}
    tokens = out.split("\0")
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if not token:
            i += 1
            continue
        parts = token.split("\t", 2)
        if len(parts) != 3:
            i += 1
            continue
        added, deleted, path = parts
        if path == "" and i + 2 < len(tokens):
            path = tokens[i + 2]
            i += 3
        else:
            i += 1
        binary = added == "-" or deleted == "-"
        stats[path] = {
            "added": 0 if binary else int(added or 0),
            "deleted": 0 if binary else int(deleted or 0),
            "binary": binary,
        }
    return stats


def _parse_name_status_z(out: str) -> dict[str, dict[str, Any]]:
    statuses: dict[str, dict[str, Any]] = {}
    tokens = out.split("\0")
    i = 0
    while i < len(tokens):
        code = tokens[i]
        if not code:
            i += 1
            continue
        letter = code[0]
        if letter in "RC" and i + 2 < len(tokens):
            statuses[tokens[i + 2]] = {"status": STATUS_NAMES[letter], "old_path": tokens[i + 1]}
            i += 3
        elif i + 1 < len(tokens):
            statuses[tokens[i + 1]] = {"status": STATUS_NAMES.get(letter, "modified")}
            i += 2
        else:
            i += 1
    return statuses


def _parse_color_moved_counts(colored_diff: str) -> dict[str, int]:
    """根据锁定的 color.diff.* ANSI 颜色统计纯搬移行与新增/修改行。"""
    counts = {
        "moved_added": 0,
        "moved_deleted": 0,
        "non_moved_added": 0,
        "non_moved_deleted": 0,
    }
    in_hunk = False
    for raw in colored_diff.splitlines():
        plain = ANSI_RE.sub("", raw)
        # "diff --git" 恒新文件头（hunk 内 +/- 行以符号开头不会误判）；"+++/---" 只在 hunk 外认文件头，
        # 否则新增行内容以 "+++ " 开头会被误当文件头并丢弃整段后续计数。
        if plain.startswith("diff --git "):
            in_hunk = False
            continue
        if not in_hunk and plain.startswith(("+++ ", "--- ")):
            continue
        if plain.startswith("@@ "):
            in_hunk = True
            continue
        if not in_hunk or not plain or plain[0] not in "+-":
            continue
        first_match = ANSI_RE.match(raw)
        codes = set(first_match.group(1).split(";")) if first_match else set()
        if plain[0] == "+":
            if codes & {"36", "33"}:
                counts["moved_added"] += 1
            else:
                counts["non_moved_added"] += 1
        else:
            if codes & {"35", "34"}:
                counts["moved_deleted"] += 1
            else:
                counts["non_moved_deleted"] += 1
    return counts


def _collect_diff(root: Path, range_args: list[str]) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    _, numstat_out, _ = _run_git(root, ["diff", *DIFF_COMMON, "--numstat", "-z", *range_args])
    _, status_out, _ = _run_git(root, ["diff", *DIFF_COMMON, "--name-status", "-z", *range_args])
    _, moved_out, _ = _run_git(
        root,
        [
            *MOVED_COLOR_ARGS,
            "diff",
            "--no-ext-diff",
            "--find-renames",
            "--color=always",
            "--color-moved=dimmed-zebra",
            "--color-moved-ws=ignore-space-change",
            "--unified=0",
            *range_args,
        ],
    )

    stats = _parse_numstat_z(numstat_out)
    statuses = _parse_name_status_z(status_out)
    moved_counts = _parse_color_moved_counts(moved_out)

    files: dict[str, dict[str, Any]] = {}
    for path in sorted(set(stats) | set(statuses)):
        info: dict[str, Any] = {"added": 0, "deleted": 0}
        info.update(stats.get(path, {}))
        info.update(statuses.get(path, {"status": "modified"}))
        files[path] = info
    return files, moved_counts


def _resolve_diff(
    root: Path,
    base: str | None,
    staged: bool,
    include_untracked: bool,
) -> tuple[str | None, list[str], dict[str, dict[str, Any]], dict[str, int], str | None, bool]:
    collect_untracked = False

    if staged:
        range_args = ["--cached"]
        scope = "staged"
    elif base:
        if ".." in base:
            range_args = [base]
            scope = base
        else:
            rc_check, _, _ = _run_git(root, ["rev-parse", "--verify", "--quiet", base])
            if rc_check != 0:
                return None, [], {}, {}, f"指定的基准分支或提交不存在：{base}", False
            if base.startswith(("HEAD~", "HEAD^")):
                range_args = [f"{base}..HEAD"]
                scope = f"{base}..HEAD"
            else:
                _, cur_branch, _ = _run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
                rc_mb, mb_out, _ = _run_git(root, ["merge-base", base, "HEAD"])
                merge_base = mb_out.strip() if rc_mb == 0 else ""
                if cur_branch.strip() != base and merge_base:
                    range_args = [merge_base]
                    scope = f"{base}..working-tree"
                    collect_untracked = include_untracked
                elif cur_branch.strip() == base:
                    # 恰站在基准分支上：三点式 base...HEAD 会漏掉未提交改动，改用基准点到工作区的 diff。
                    range_args = [merge_base] if merge_base else [base]
                    scope = f"{merge_base or base}..working-tree"
                    collect_untracked = include_untracked
                else:
                    range_args = [f"{base}...HEAD"]
                    scope = f"{base}...HEAD"
    else:
        rc_head, _, _ = _run_git(root, ["rev-parse", "--verify", "--quiet", "HEAD"])
        range_args = ["HEAD"] if rc_head == 0 else ["--cached"]
        scope = "working-tree"
        collect_untracked = include_untracked

    parsed, moved_counts = _collect_diff(root, range_args)

    if collect_untracked:
        _, untracked_out, _ = _run_git(root, ["ls-files", "-z", "--others", "--exclude-standard"])
        for rel in (p for p in untracked_out.split("\0") if p):
            full = root / rel
            if full.is_file() and not full.is_symlink():
                n = _count_lines(full)
                parsed.setdefault(
                    rel,
                    {
                        "added": n,
                        "deleted": 0,
                        "status": "untracked",
                        "untracked": True,
                    },
                )

    auto_fallback = False
    if not parsed and not staged and not base:
        for main_name in ("main", "master"):
            if _run_git(root, ["rev-parse", "--verify", "--quiet", main_name])[0] == 0:
                rc_cnt, cnt_out, _ = _run_git(root, ["rev-list", "--count", f"{main_name}..HEAD"])
                if rc_cnt == 0 and int(cnt_out.strip() or "0") > 0:
                    range_args = [f"{main_name}...HEAD"]
                    parsed, moved_counts = _collect_diff(root, range_args)
                    scope = f"auto:{main_name}...HEAD"
                    auto_fallback = bool(parsed)
                    break
        if not parsed and _run_git(root, ["rev-parse", "--verify", "--quiet", "HEAD~1"])[0] == 0:
            range_args = ["HEAD~1..HEAD"]
            parsed, moved_counts = _collect_diff(root, range_args)
            if parsed:
                scope = "auto:HEAD~1..HEAD"
                auto_fallback = True

    return scope, range_args, parsed, moved_counts, None, auto_fallback


def analyze_refactor(
    workspace: Path,
    base: str | None = None,
    staged: bool = False,
    include_untracked: bool = True,
) -> dict[str, Any]:
    root = workspace.expanduser().resolve()
    if not root.is_dir():
        return {"contract_version": CONTRACT_VERSION, "status": "ERROR", "error": f"找不到目录：{workspace}"}

    rc, _, err = _run_git(root, ["rev-parse", "--is-inside-work-tree"])
    if rc != 0:
        return {"contract_version": CONTRACT_VERSION, "status": "ERROR", "error": f"不是 Git 仓库：{err.strip() or root}"}

    scope, range_args, parsed, moved_counts, diff_err, auto_fallback = _resolve_diff(
        root, base, staged, include_untracked
    )
    if diff_err or scope is None:
        return {"contract_version": CONTRACT_VERSION, "status": "ERROR", "error": diff_err or "无法读取 Git 改动"}

    profile = _load_dev_profile(root)
    existing_limit, new_limit = _resolve_file_limits(profile)

    files: list[dict[str, Any]] = []
    module_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"files": 0, "added": 0, "deleted": 0})
    shrunk_oversized: list[dict[str, Any]] = []
    growing_oversized: list[dict[str, Any]] = []
    untracked_files: list[str] = []

    test_added_files: list[str] = []
    test_modified_files: list[str] = []
    test_deleted_files: list[str] = []
    test_lines_added = 0
    test_lines_deleted = 0

    for rel in sorted(parsed):
        info = parsed[rel]
        full = root / rel
        total_lines = _count_lines(full) if full.is_file() else 0
        net = info["added"] - info["deleted"]
        is_test = _is_test_path(rel)
        entry: dict[str, Any] = {
            "path": rel,
            "status": info.get("status", "modified"),
            "added": info["added"],
            "deleted": info["deleted"],
            "net_lines": net,
            "total_lines": total_lines,
            "is_test": is_test,
        }
        if info.get("old_path"):
            entry["old_path"] = info["old_path"]
        if info.get("binary"):
            entry["binary"] = True
        if info.get("untracked"):
            entry["untracked"] = True
            untracked_files.append(rel)
        files.append(entry)

        bucket = _module_bucket(rel)
        module_stats[bucket]["files"] += 1
        module_stats[bucket]["added"] += info["added"]
        module_stats[bucket]["deleted"] += info["deleted"]

        if is_test:
            test_lines_added += info["added"]
            test_lines_deleted += info["deleted"]
            if entry["status"] == "deleted":
                test_deleted_files.append(rel)
            elif entry["status"] in {"added", "untracked"}:
                test_added_files.append(rel)
            else:
                test_modified_files.append(rel)

        ext = Path(rel).suffix.lower()
        if entry["status"] != "deleted" and not entry.get("binary") and ext and ext not in DATA_OR_DOC_EXTS:
            prior_lines = max(0, total_lines - net)
            if entry["status"] in {"added", "untracked"} and total_lines > new_limit:
                growing_oversized.append(
                    {"path": rel, "total_lines": total_lines, "net_lines": net, "reason": "new_file_over_limit"}
                )
            elif total_lines > existing_limit and net > 0:
                growing_oversized.append(
                    {"path": rel, "total_lines": total_lines, "net_lines": net, "reason": "oversized_file_growing"}
                )
            elif prior_lines > existing_limit and net < 0:
                shrunk_oversized.append(
                    {"path": rel, "prior_lines": prior_lines, "total_lines": total_lines, "net_lines": net}
                )

    tracked_changed_lines = (
        moved_counts["moved_added"]
        + moved_counts["moved_deleted"]
        + moved_counts["non_moved_added"]
        + moved_counts["non_moved_deleted"]
    )
    moved_total = moved_counts["moved_added"] + moved_counts["moved_deleted"]
    moved_ratio = round(moved_total / tracked_changed_lines, 3) if tracked_changed_lines else 0.0

    test_warnings: list[str] = []
    if test_deleted_files:
        test_warnings.append(f"删除了 {len(test_deleted_files)} 个测试文件，需确认测试总数未减少")
    if test_lines_deleted > test_lines_added:
        test_warnings.append(
            f"测试文件净删 {test_lines_deleted - test_lines_added} 行（+{test_lines_added}/-{test_lines_deleted}），需核对未删除或放宽既有测试"
        )

    modules = [
        {"module": mod, "files": st["files"], "added": st["added"], "deleted": st["deleted"], "net": st["added"] - st["deleted"]}
        for mod, st in sorted(module_stats.items(), key=lambda kv: (-kv[1]["files"], kv[0]))
    ]

    verify_cmd = "git diff --color-moved=dimmed-zebra --color-moved-ws=ignore-space-change"
    if range_args:
        verify_cmd += " " + " ".join(range_args)

    return {
        "contract_version": CONTRACT_VERSION,
        "status": "OK",
        "workspace": str(root),
        "scope": scope,
        "auto_fallback": auto_fallback,
        "color_moved_command": verify_cmd,
        "summary": {
            "changed_files": len(files),
            "deleted_files": sum(1 for f in files if f["status"] == "deleted"),
            "total_added": sum(f["added"] for f in files),
            "total_deleted": sum(f["deleted"] for f in files),
            "untracked_files": untracked_files,
        },
        "move_analysis": {
            **moved_counts,
            "moved_ratio": moved_ratio,
            "untracked_excluded_from_color_moved": bool(untracked_files),
        },
        "modules": modules,
        "file_line_limit": existing_limit,
        "shrunk_oversized_files": shrunk_oversized,
        "growing_oversized_files": growing_oversized,
        "tests": {
            "added_files": test_added_files,
            "modified_files": test_modified_files,
            "deleted_files": test_deleted_files,
            "lines_added": test_lines_added,
            "lines_deleted": test_lines_deleted,
            "warnings": test_warnings,
        },
        "dev_profile": profile,
        "files": files,
    }


def _print_human(report: dict[str, Any]) -> None:
    if report.get("status") != "OK":
        print(f"[ERROR] {report.get('error')}")
        return
    s = report["summary"]
    mv = report["move_analysis"]
    print(f"# 重构改动事实核对（范围：{report['scope']}）")
    if report.get("auto_fallback"):
        print("- 注意：工作区无未提交改动，已自动回退核对上述已提交范围；如需其他范围请传 `--base`。")
    print(f"- 改动总览：{s['changed_files']} 个文件（删除 {s['deleted_files']} 个），+{s['total_added']} / -{s['total_deleted']} 行")
    pct = round(mv["moved_ratio"] * 100, 1)
    print(
        f"- 搬移统计（git color-moved）：纯搬移 +{mv['moved_added']}/-{mv['moved_deleted']} 行（占已跟踪变动行 {pct}%），"
        f"非搬移 +{mv['non_moved_added']}/-{mv['non_moved_deleted']} 行"
    )
    if mv.get("untracked_excluded_from_color_moved"):
        print(
            f"- 提示：存在 {len(s['untracked_files'])} 个未跟踪新文件，未纳入 color-moved 配对；"
            "如需 A 类纯搬移精确配对，可先 `git add -N` 或提交后再跑核对"
        )
    print(f"- A 类纯搬移复核命令：`{report['color_moved_command']}`")

    if report["modules"]:
        mods = ", ".join(f"`{m['module']}` ({m['files']} 文件, {m['net']:+d})" for m in report["modules"][:10])
        print(f"- 受影响模块：{mods}")

    if report["shrunk_oversized_files"]:
        shrunk = ", ".join(
            f"`{f['path']}` ({f['prior_lines']}→{f['total_lines']} 行)" for f in report["shrunk_oversized_files"][:10]
        )
        print(f"- 超限文件拆减（可检查是否同步下调棘轮基线）：{shrunk}")
    if report["growing_oversized_files"]:
        grow = ", ".join(
            f"`{f['path']}` ({f['total_lines']} 行, {f['net_lines']:+d})" for f in report["growing_oversized_files"][:10]
        )
        print(f"- [文件膨胀提醒] 超上限（{report['file_line_limit']} 行）且净增或新增超限：{grow}")

    tests = report["tests"]
    print(
        f"- 测试文件变动：新增 {len(tests['added_files'])}、修改 {len(tests['modified_files'])}、"
        f"删除 {len(tests['deleted_files'])}（+{tests['lines_added']} / -{tests['lines_deleted']} 行）"
    )
    for warn in tests["warnings"]:
        print(f"- [测试风险提醒] {warn}")

    profile = report.get("dev_profile")
    if profile:
        parts = [
            f"{DEV_PROFILE_LABELS[k]} `{profile[k][0]}`"
            for k in ("static_check", "quick_test", "merge_gate", "acceptance")
            if profile.get(k)
        ]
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
    report = analyze_refactor(
        Path(args.workspace),
        base=args.base,
        staged=args.staged,
        include_untracked=not args.no_untracked,
    )
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_human(report)
    return 0 if report.get("status") == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())
