#!/usr/bin/env python3
"""refactor_check 的只读 Git 范围解析与 --color-moved 搬移统计辅助模块（仅用 Python 3.10+ 标准库）。"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

DIFF_COMMON = ["--no-color", "--no-ext-diff", "--find-renames"]
# 显式锁定全部 diff / moved ANSI 配色与路径格式，免疫用户 ~/.gitconfig 自定义配色或 diff.noprefix
MOVED_COLOR_ARGS = [
    x
    for kv in (
        "diff.noprefix=false", "diff.mnemonicPrefix=false",
        "color.diff.meta=normal", "color.diff.frag=normal",
        "color.diff.old=red", "color.diff.new=green",
        "color.diff.oldMoved=magenta", "color.diff.newMoved=cyan",
        "color.diff.oldMovedAlternative=blue", "color.diff.newMovedAlternative=yellow",
        "color.diff.oldMovedDimmed=magenta", "color.diff.newMovedDimmed=cyan",
        "color.diff.oldMovedAlternativeDimmed=blue", "color.diff.newMovedAlternativeDimmed=yellow",
    )
    for x in ("-c", kv)
]
MOVED_ADDED_ANSI_CODES, MOVED_DELETED_ANSI_CODES = {"36", "33"}, {"35", "34"}
ANSI_RE = re.compile(r"\x1b\[([0-9;]*)m")
HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")
MAX_NON_MOVED_FILES, MAX_NON_MOVED_PER_FILE, MAX_NON_MOVED_TOTAL, MAX_LINE_PREVIEW = 20, 10, 50, 160
STATUS_NAMES = {
    "A": "added", "M": "modified", "D": "deleted", "R": "renamed",
    "C": "copied", "T": "typechange", "U": "unmerged",
}
DEFAULT_FILE_LINE_LIMIT, DEFAULT_NEW_FILE_LINE_LIMIT = 500, 400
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
            cwd=str(root), capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except OSError as exc:
        return 1, "", str(exc)


def count_lines(path: Path) -> int:
    try:
        return len(path.read_bytes()[:512_000].decode("utf-8", errors="ignore").splitlines())
    except OSError:
        return 0


def resolve_end_ref(range_args: list[str]) -> str | None:
    """返回 diff 右侧快照引用（None=工作区，':'=暂存区，否则为提交/分支引用）。"""
    if not range_args:
        return None
    arg = range_args[0]
    if arg == "--cached":
        return ":"
    for sep in ("...", ".."):
        if sep in arg:
            return arg.split(sep, 1)[1] or "HEAD"
    return None


def count_lines_at(root: Path, rel: str, end_ref: str | None) -> int:
    if end_ref is None:
        full = root / rel
        return count_lines(full) if full.is_file() else 0
    spec = f":{rel}" if end_ref == ":" else f"{end_ref}:{rel}"
    rc, out, _ = run_git(root, ["show", spec])
    return len(out[:512_000].splitlines()) if rc == 0 else 0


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
        stats[path] = {"added": 0 if binary else int(added or 0), "deleted": 0 if binary else int(deleted or 0), "binary": binary}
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


def _strip_diff_path(raw: str, prefix: str) -> str | None:
    path = raw.rstrip("\t").strip()
    if path == "/dev/null":
        return None
    if len(path) >= 2 and path[0] == '"' and path[-1] == '"':
        path = path[1:-1]
    return path.removeprefix(prefix)


def parse_color_moved(colored_diff: str) -> dict[str, Any]:
    """根据锁定的 color.diff.* ANSI 颜色统计纯搬移行，并采集各文件的非搬移改动行明细。"""
    counts = {"moved_added": 0, "moved_deleted": 0, "non_moved_added": 0, "non_moved_deleted": 0}
    per_file: dict[str, list[str]] = {}
    per_file_total: dict[str, int] = {}
    total_kept = 0
    truncated = False
    in_hunk = False
    cur_old: str | None = None
    cur_new: str | None = None
    cur_path = "(unknown)"
    old_ln = new_ln = 0

    for raw in colored_diff.splitlines():
        plain = ANSI_RE.sub("", raw)
        if plain.startswith("diff --git "):
            in_hunk, cur_old, cur_new = False, None, None
            continue
        if not in_hunk:
            if plain.startswith("--- "):
                cur_old = _strip_diff_path(plain[4:], "a/")
                continue
            if plain.startswith("+++ "):
                cur_new = _strip_diff_path(plain[4:], "b/")
                continue
        if plain.startswith("@@ "):
            m = HUNK_HEADER_RE.match(plain)
            old_ln, new_ln = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
            cur_path = cur_new or cur_old or "(unknown)"
            in_hunk = True
            continue
        if not in_hunk or not plain or plain[0] not in "+-":
            continue
        first_match = ANSI_RE.match(raw)
        codes = set(first_match.group(1).split(";")) if first_match else set()
        if plain[0] == "+":
            ln, new_ln = new_ln, new_ln + 1
            is_moved = bool(codes & MOVED_ADDED_ANSI_CODES)
            counts["moved_added" if is_moved else "non_moved_added"] += 1
        else:
            ln, old_ln = old_ln, old_ln + 1
            is_moved = bool(codes & MOVED_DELETED_ANSI_CODES)
            counts["moved_deleted" if is_moved else "non_moved_deleted"] += 1
        if not is_moved:
            per_file_total[cur_path] = per_file_total.get(cur_path, 0) + 1
            can_add_file = cur_path in per_file or len(per_file) < MAX_NON_MOVED_FILES
            if can_add_file and len(per_file.get(cur_path, [])) < MAX_NON_MOVED_PER_FILE and total_kept < MAX_NON_MOVED_TOTAL:
                body = plain[1:]
                if len(body) > MAX_LINE_PREVIEW:
                    body = body[:MAX_LINE_PREVIEW] + "…"
                per_file.setdefault(cur_path, []).append(f"{plain[0]}{ln}: {body}")
                total_kept += 1
            else:
                truncated = True

    non_moved_lines = [
        {"path": p, "lines": ls, "total": per_file_total[p], "truncated": len(ls) < per_file_total[p]}
        for p, ls in per_file.items()
    ]
    return {**counts, "non_moved_lines": non_moved_lines, "non_moved_lines_truncated": truncated}


def parse_color_moved_counts(colored_diff: str) -> dict[str, int]:
    res = parse_color_moved(colored_diff)
    return {k: res[k] for k in ("moved_added", "moved_deleted", "non_moved_added", "non_moved_deleted")}


def collect_diff(root: Path, range_args: list[str]) -> tuple[dict[str, dict[str, Any]], dict[str, Any], str | None]:
    rc_num, numstat_out, numstat_err = run_git(root, ["diff", *DIFF_COMMON, "--numstat", "-z", *range_args])
    if rc_num != 0:
        return {}, {}, f"Git diff 读取失败（{' '.join(range_args)}）：{numstat_err.strip() or f'exit {rc_num}'}"
    rc_st, status_out, status_err = run_git(root, ["diff", *DIFF_COMMON, "--name-status", "-z", *range_args])
    if rc_st != 0:
        return {}, {}, f"Git 状态读取失败（{' '.join(range_args)}）：{status_err.strip() or f'exit {rc_st}'}"
    rc_mv, moved_out, moved_err = run_git(
        root,
        [
            *MOVED_COLOR_ARGS,
            "diff", "--no-ext-diff", "--find-renames", "--color=always",
            "--color-moved=dimmed-zebra", "--color-moved-ws=ignore-space-change", "--unified=0",
            *range_args,
        ],
    )
    stats = parse_numstat_z(numstat_out)
    statuses = parse_name_status_z(status_out)
    if rc_mv == 0:
        moved_info = parse_color_moved(moved_out)
        moved_info["color_moved_available"] = True
        moved_info["color_moved_error"] = None
    else:
        moved_info = {
            "moved_added": 0, "moved_deleted": 0, "non_moved_added": 0, "non_moved_deleted": 0,
            "non_moved_lines": [], "non_moved_lines_truncated": False,
            "color_moved_available": False,
            "color_moved_error": moved_err.strip() or f"git diff --color-moved 退出码 {rc_mv}",
        }

    files: dict[str, dict[str, Any]] = {}
    for path in sorted(set(stats) | set(statuses)):
        info: dict[str, Any] = {"added": 0, "deleted": 0}
        info.update(stats.get(path, {}))
        info.update(statuses.get(path, {"status": "modified"}))
        files[path] = info
    moved_info["renamed_files"] = sum(1 for f in files.values() if f.get("status") == "renamed")
    return files, moved_info, None


def resolve_diff(
    root: Path,
    base: str | None,
    staged: bool,
    include_untracked: bool,
) -> tuple[str | None, list[str], dict[str, dict[str, Any]], dict[str, Any], str | None, bool]:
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

    parsed, moved_info, err = collect_diff(root, range_args)
    if err:
        return None, [], {}, {}, err, False

    if collect_untracked:
        _, untracked_out, _ = run_git(root, ["ls-files", "-z", "--others", "--exclude-standard"])
        for rel in (p for p in untracked_out.split("\0") if p):
            full = root / rel
            if full.is_file() and not full.is_symlink():
                n = count_lines(full)
                parsed.setdefault(rel, {"added": n, "deleted": 0, "status": "untracked", "untracked": True})

    auto_fallback = False
    if not parsed and not staged and not base:
        for main_name in ("main", "master"):
            if run_git(root, ["rev-parse", "--verify", "--quiet", main_name])[0] == 0:
                rc_cnt, cnt_out, _ = run_git(root, ["rev-list", "--count", f"{main_name}..HEAD"])
                if rc_cnt == 0 and int(cnt_out.strip() or "0") > 0:
                    fb_args = [f"{main_name}...HEAD"]
                    fb_parsed, fb_moved, fb_err = collect_diff(root, fb_args)
                    if not fb_err and fb_parsed:
                        range_args, parsed, moved_info = fb_args, fb_parsed, fb_moved
                        scope = f"auto:{main_name}...HEAD"
                        auto_fallback = True
                    break
        if not parsed and run_git(root, ["rev-parse", "--verify", "--quiet", "HEAD~1"])[0] == 0:
            fb_args = ["HEAD~1..HEAD"]
            fb_parsed, fb_moved, fb_err = collect_diff(root, fb_args)
            if not fb_err and fb_parsed:
                range_args, parsed, moved_info = fb_args, fb_parsed, fb_moved
                scope = "auto:HEAD~1..HEAD"
                auto_fallback = True

    return scope, range_args, parsed, moved_info, None, auto_fallback
