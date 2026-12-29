#!/usr/bin/env python3
"""可量化优化基准采样与前后对照工具（仅依赖 Python 3.10+ 标准库）。"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

if sys.version_info < (3, 10):
    sys.stderr.write("错误：需要 Python 3.10 或更高版本。\n")
    raise SystemExit(2)


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        raise ValueError("采样列表不能为空")
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (len(sorted_values) - 1) * (pct / 100.0)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return sorted_values[low]
    weight = rank - low
    return sorted_values[low] * (1.0 - weight) + sorted_values[high] * weight


def summarize_samples(
    samples: list[float],
    *,
    unit: str,
    direction: str,
    stat_key: str = "median",
    baseline: float | None = None,
    target: float | None = None,
    min_gain_pct: float = 0.0,
) -> dict[str, Any]:
    if not samples:
        raise ValueError("至少需要 1 个有效采样值")
    ordered = sorted(samples)
    summary: dict[str, Any] = {
        "count": len(ordered),
        "unit": unit,
        "direction": direction,
        "stat": stat_key,
        "min": round(ordered[0], 4),
        "median": round(statistics.median(ordered), 4),
        "p90": round(_percentile(ordered, 90.0), 4),
        "max": round(ordered[-1], 4),
        "mean": round(statistics.fmean(ordered), 4),
        "samples": [round(v, 4) for v in samples],
    }
    current = summary[stat_key]
    summary["current"] = current

    if baseline is not None:
        delta = round(current - baseline, 4)
        if baseline == 0:
            delta_pct: float | None = None
            gain_pct: float | None = None
        else:
            delta_pct = round(((current - baseline) / abs(baseline)) * 100.0, 2)
            gain_pct = round((-delta_pct) if direction == "lower" else delta_pct, 2)
        if direction == "lower":
            improved = current < baseline and (gain_pct is None or gain_pct >= min_gain_pct)
        else:
            improved = current > baseline and (gain_pct is None or gain_pct >= min_gain_pct)
        summary["baseline"] = round(baseline, 4)
        summary["delta"] = delta
        summary["delta_pct"] = delta_pct
        summary["gain_pct"] = gain_pct
        summary["min_gain_pct"] = min_gain_pct
        summary["improved"] = improved

    if target is not None:
        summary["target"] = round(target, 4)
        summary["target_met"] = (current <= target) if direction == "lower" else (current >= target)

    return summary


def _parse_values(raw: str) -> list[float]:
    parts = [part.strip() for part in re.split(r"[\s,]+", raw.strip()) if part.strip()]
    if not parts:
        raise ValueError("--values 不能为空")
    values: list[float] = []
    for part in parts:
        val = float(part)
        if not math.isfinite(val):
            raise ValueError(f"非法数值：{part!r}")
        values.append(val)
    return values


def _extract_metric(text: str, pattern: str) -> float:
    regex = re.compile(pattern, re.MULTILINE)
    match = regex.search(text)
    if not match:
        raise ValueError(f"命令输出未匹配正则：{pattern!r}")
    raw = match.group(1) if match.lastindex else match.group(0)
    val = float(raw.strip())
    if not math.isfinite(val):
        raise ValueError(f"正则提取到非法数值：{raw!r}")
    return val


def _run_command_samples(
    cmd: str,
    *,
    cwd: Path,
    runs: int,
    warmup: int,
    regex: str | None,
    timeout: float | None,
) -> tuple[list[float], str]:
    if runs < 1:
        raise ValueError("--runs 必须 >= 1")
    if warmup < 0:
        raise ValueError("--warmup 不能为负数")
    samples: list[float] = []
    total = warmup + runs
    for idx in range(total):
        start = time.perf_counter()
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        if proc.returncode != 0:
            err_tail = (proc.stderr or proc.stdout).strip().splitlines()[-5:]
            detail = "\n".join(err_tail) if err_tail else "(无输出)"
            raise RuntimeError(
                f"第 {idx + 1}/{total} 次执行失败（exit={proc.returncode}）：\n{detail}"
            )
        if idx < warmup:
            continue
        if regex:
            combined = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
            samples.append(_extract_metric(combined, regex))
        else:
            samples.append(elapsed_ms)
    unit = "value" if regex else "ms"
    return samples, unit


def _format_text(result: dict[str, Any]) -> str:
    unit = result["unit"]
    lines = [
        f"采样统计（n={result['count']}, 单位={unit}, 口径={result['stat']}, 方向={result['direction']}）",
        f"- min={result['min']}  median={result['median']}  p90={result['p90']}  max={result['max']}  mean={result['mean']}",
    ]
    if "baseline" in result:
        pct = f"{result['delta_pct']:+.2f}%" if result["delta_pct"] is not None else "n/a"
        verdict = "改善（保留）" if result["improved"] else "未显著改善（建议回滚）"
        lines.append(
            f"- 对比基线：{result['baseline']} -> {result['current']}（delta={result['delta']:+.4f}, {pct}）=> {verdict}"
        )
    if "target" in result:
        met = "已达标" if result["target_met"] else "未达标"
        lines.append(f"- 目标线：{result['target']}（当前 {result['current']}）=> {met}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="运行基准命令或汇总观测数值，输出稳定统计口径与基线对照结论。"
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--cmd", help="要重复采样的 shell 命令（默认测 wall-clock 毫秒）")
    source.add_argument("--values", help="直接传入逗号或空格分隔的真实观测数值（如 CI 历史耗时）")
    parser.add_argument("--cwd", default=".", help="执行 --cmd 时的工作目录（默认当前目录）")
    parser.add_argument("--runs", type=int, default=3, help="正式采样次数（默认 3，仅 --cmd 生效）")
    parser.add_argument("--warmup", type=int, default=0, help="跳过的前置热身次数（默认 0，仅 --cmd 生效）")
    parser.add_argument("--regex", help="可选：从 --cmd 输出提取单个数值的正则表达式（优先取第 1 捕获组）")
    parser.add_argument("--unit", help="指标单位标签（默认 --cmd 计时为 ms，其余为 value）")
    parser.add_argument(
        "--direction",
        choices=("lower", "higher"),
        default="lower",
        help="优化方向：lower 表示越小越好（默认），higher 表示越大越好",
    )
    parser.add_argument(
        "--stat",
        choices=("median", "p90", "mean", "min", "max"),
        default="median",
        help="用于基线和目标判定的主统计口径（默认 median）",
    )
    parser.add_argument("--baseline", type=float, help="可选：优化前基线值，用于计算净变化与是否改善")
    parser.add_argument("--target", type=float, help="可选：目标达标线")
    parser.add_argument(
        "--min-gain-pct",
        type=float,
        default=0.0,
        help="可选：判定显著改善所需的最小净收益百分比（默认 0.0）",
    )
    parser.add_argument("--timeout", type=float, help="可选：单次 --cmd 超时秒数")
    parser.add_argument("--json", action="store_true", help="输出结构化 JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.values is not None:
            samples = _parse_values(args.values)
            default_unit = "value"
        else:
            cwd = Path(args.cwd).expanduser().resolve()
            if not cwd.is_dir():
                raise ValueError(f"工作目录不存在：{cwd}")
            samples, default_unit = _run_command_samples(
                args.cmd,
                cwd=cwd,
                runs=args.runs,
                warmup=args.warmup,
                regex=args.regex,
                timeout=args.timeout,
            )
        result = summarize_samples(
            samples,
            unit=args.unit or default_unit,
            direction=args.direction,
            stat_key=args.stat,
            baseline=args.baseline,
            target=args.target,
            min_gain_pct=args.min_gain_pct,
        )
    except (ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        sys.stderr.write(f"错误：{exc}\n")
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(_format_text(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
