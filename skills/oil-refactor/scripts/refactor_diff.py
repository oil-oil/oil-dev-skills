#!/usr/bin/env python3
"""refactor_check 的只读 Git 范围解析与 --color-moved 搬移统计辅助模块（仅用 Python 3.10+ 标准库）。"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

DIFF_COMMON = ["--no-color", "--no-ext-diff", "--find-renames"]
# 显式锁定全部 diff / moved ANSI 配色与路径格式，彻底免疫用户 ~/.gitconfig 自定义配色或 diff.noprefix
MOVED_COLOR_ARGS = [
    "-c", "diff.noprefix=false",
    "-c", "diff.mnemonicPrefix=false",
    "-c", "color.diff.meta=normal",
    "-c", "color.diff.frag=normal",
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
MOVED_ADDED_ANSI_CODES = {"36", "33"}
MOVED_DELETED_ANSI_CODES = {"35", "34"}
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


def resolve_file_limits(profile: dict[str, Any] | None) -> tuple[int, int]:
    if profile:
        for raw in profile.get("file_limit", []):
            match = re.search(r"\b(\d+)\b", str(raw))
            if match:
                val = int(match.group(1))
                if 50 <= val <= 100_000:
                    return val, val
    return DEFAULT_FILE_LINE_LIMIT, DEFAULT_NEW_FILE_LINE_LIMIT


def is_test_path(rel_path: str) -> bool:
    parts = Path(rel_path).parts
    if any(seg.lower() in TEST_DIR_TOKENS for seg in parts[:-1]):
        return True
    return bool(TEST_NAME_RE.search(Path(rel_path).stem))


def module_bucket(rel_path: str) -> str:
    parts = Path(rel_path).parts
    if len(parts) <= 1:
        return "(root)"
    return parts[0] if len(parts) == 2 else f"{parts[0]}/{parts[1]}"


def run_git(root: Path, args: list[str]) -> tuple[int, str, str]:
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


def count_lines(path: Path) -> int:
    try:
        return len(path.read_bytes()[:512_000].decode("utf-8", errors="ignore").splitlines())
    except OSError:
        return 0


def parse_numstat_z(out: str) -> dict[str, dict[str, Any]]:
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


def parse_name_status_z(out: str) -> dict[str, dict[str, Any]]:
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


def parse_color_moved_counts(colored_diff: str) -> dict[str, int]:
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
        # "diff --git " 恒为新文件头；"+++ "/"--- " 只在 hunk 外认文件头，避免 hunk 内以 "+++ " 开头的内容行丢弃后续计数。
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
            if codes & MOVED_ADDED_ANSI_CODES:
                counts["moved_added"] += 1
            else:
                counts["non_moved_added"] += 1
        else:
            if codes & MOVED_DELETED_ANSI_CODES:
                counts["moved_deleted"] += 1
            else:
                counts["non_moved_deleted"] += 1
    return counts


def collect_diff(root: Path, range_args: list[str]) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    _, numstat_out, _ = run_git(root, ["diff", *DIFF_COMMON, "--numstat", "-z", *range_args])
    _, status_out, _ = run_git(root, ["diff", *DIFF_COMMON, "--name-status", "-z", *range_args])
    _, moved_out, _ = run_git(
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

    stats = parse_numstat_z(numstat_out)
    statuses = parse_name_status_z(status_out)
    moved_counts = parse_color_moved_counts(moved_out)

    files: dict[str, dict[str, Any]] = {}
    for path in sorted(set(stats) | set(statuses)):
        info: dict[str, Any] = {"added": 0, "deleted": 0}
        info.update(stats.get(path, {}))
        info.update(statuses.get(path, {"status": "modified"}))
        files[path] = info
    return files, moved_counts


def resolve_diff(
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
            rc_check, _, _ = run_git(root, ["rev-parse", "--verify", "--quiet", base])
            if rc_check != 0:
                return None, [], {}, {}, f"指定的基准分支或提交不存在：{base}", False
            if base.startswith(("HEAD~", "HEAD^")):
                range_args = [f"{base}..HEAD"]
                scope = f"{base}..HEAD"
            else:
                _, cur_branch, _ = run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
                rc_mb, mb_out, _ = run_git(root, ["merge-base", base, "HEAD"])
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
        rc_head, _, _ = run_git(root, ["rev-parse", "--verify", "--quiet", "HEAD"])
        range_args = ["HEAD"] if rc_head == 0 else ["--cached"]
        scope = "working-tree"
        collect_untracked = include_untracked

    parsed, moved_counts = collect_diff(root, range_args)

    if collect_untracked:
        _, untracked_out, _ = run_git(root, ["ls-files", "-z", "--others", "--exclude-standard"])
        for rel in (p for p in untracked_out.split("\0") if p):
            full = root / rel
            if full.is_file() and not full.is_symlink():
                n = count_lines(full)
                parsed.setdefault(
                    rel,
                    {"added": n, "deleted": 0, "status": "untracked", "untracked": True},
                )

    auto_fallback = False
    if not parsed and not staged and not base:
        for main_name in ("main", "master"):
            if run_git(root, ["rev-parse", "--verify", "--quiet", main_name])[0] == 0:
                rc_cnt, cnt_out, _ = run_git(root, ["rev-list", "--count", f"{main_name}..HEAD"])
                if rc_cnt == 0 and int(cnt_out.strip() or "0") > 0:
                    range_args = [f"{main_name}...HEAD"]
                    parsed, moved_counts = collect_diff(root, range_args)
                    scope = f"auto:{main_name}...HEAD"
                    auto_fallback = bool(parsed)
                    break
        if not parsed and run_git(root, ["rev-parse", "--verify", "--quiet", "HEAD~1"])[0] == 0:
            range_args = ["HEAD~1..HEAD"]
            parsed, moved_counts = collect_diff(root, range_args)
            if parsed:
                scope = "auto:HEAD~1..HEAD"
                auto_fallback = True

    return scope, range_args, parsed, moved_counts, None, auto_fallback
