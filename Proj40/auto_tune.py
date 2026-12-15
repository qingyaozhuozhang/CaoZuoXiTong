#!/usr/bin/env python3
"""自动实测 bulk I/O 的两条实现路径，选择正确且插入延迟较低的一条。"""
import argparse
import json
from pathlib import Path
import statistics
import sys

from evaluation_support import create_output, evaluation_environment, rebuild, run_logged

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="远程内存复制路径自动调优")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--iterations", type=int, default=1_000_000)
    parser.add_argument("--output", type=Path, default=ROOT.parent / "artifacts" / "tuning",
                        help="结果父目录；每次执行创建独立时间目录")
    parser.add_argument("--apply", action="store_true", help="将推荐值写入本地 .ludp_tuning.env")
    args = parser.parse_args()
    if not 2 <= args.rounds <= 100 or not 1 <= args.iterations <= 2_000_000:
        parser.error("rounds 在 2..100 且 iterations 在 1..2000000 范围内")
    try:
        return tune(args)
    except (RuntimeError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"调优失败：{exc}；已生成的原始日志保留在本次调优目录。", file=sys.stderr)
        return 1


def tune(args):
    out = create_output(args.output)
    print(f"本次调优目录：{out}", flush=True)
    build_env = evaluation_environment()
    if rebuild(out, build_env):
        print("重新构建失败，停止性能调优；见 build.log", file=sys.stderr)
        return 1
    results = {}
    for name, val in (("process_vm 批量复制", "1"), ("传统 /proc/pid/mem", "0")):
        env = build_env.copy()
        env["LUDP_BULK_IO"] = val
        path = out / f"bulk-{val}"
        path.mkdir()
        if run_logged(["make", "check"], path / "tests.log", env):
            print(f"[{name}] 正确性回归未通过，停止调优；证据：{path}", file=sys.stderr)
            return 1
        cmd = [sys.executable, "benchmark.py", "--rounds", str(args.rounds),
               "--iterations", str(args.iterations), "--output", str(path)]
        returncode = run_logged(cmd, path / "benchmark-run.log", env)
        print(f"[{name}] 退出码 {returncode}")
        if not (path / "benchmark.json").exists():
            print(f"[{name}] 缺少 benchmark.json；见 {path / 'benchmark-run.log'}", file=sys.stderr)
            return 1
        data = json.loads((path / "benchmark.json").read_text(encoding="utf-8"))
        valid = returncode == 0 and data["correctness"] and data["performance"]
        slots = [s["insert_ms"] for s in data["samples"] if s["mode"] == "return"]
        results[val] = {"name": name, "valid": bool(valid and slots),
                        "return_insert_median_ms": statistics.median(slots) if slots else None,
                        "entry_overhead_ns": data["paired_overhead_ns"].get("entry"),
                        "return_overhead_ns": data["paired_overhead_ns"].get("return"),
                        "skipped": data["skipped"],
                        "evidence": str(path.relative_to(out))}
    candidates = [v for v in ("0", "1") if results[v]["valid"]]
    if not candidates:
        print("所有候选均不满足正确性和性能要求，不修改默认设置", file=sys.stderr)
        return 1
    best = min(candidates, key=lambda v: results[v]["return_insert_median_ms"])
    # 小于 0.2ms 的差异视为噪声，优先采用 process_vm 快速路径。
    if "1" in candidates and results["1"]["return_insert_median_ms"] <= results[best]["return_insert_median_ms"] + 0.2:
        best = "1"
    lines = ["# 远程内存复制路径调优报告", "", f"基准：每轮 {args.iterations:,} 次 getpid，共 {args.rounds} 轮。", "",
             "| 测试路径 | 正确性与阈值 | 返回探针插入延迟中位数(ms) | 入口开销(ns) | 入口与返回开销(ns) |",
             "|---|---|---:|---:|---:|"]
    for val in ("0", "1"):
        x = results[val]
        values = ['未测' if x[key] is None else f'{x[key]:.3f}' for key in
                  ('return_insert_median_ms', 'entry_overhead_ns', 'return_overhead_ns')]
        lines.append(f"| {x['name']} | {'通过' if x['valid'] else '失败'} | " + ' | '.join(values) + ' |')
    lines += ["", f"**建议：`LUDP_BULK_IO={best}`。**", "",
              "参数只影响 tracer 侧大块跨进程内存读写；探针触发路径的汇编代码相同。",
              "该选择仅针对本机当次采样，不保证迁移到另一台机器后仍最优。",
              "两条路径分别执行正确性回归，完整日志及基准原始样本保存在 bulk-0/ 与 bulk-1/。", ""]
    (out / "memory_io_tuning.md").write_text("\n".join(lines), encoding="utf-8")
    (out / "memory_io_tuning.json").write_text(json.dumps({"recommended": best, "candidates": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.apply:
        (ROOT / ".ludp_tuning.env").write_text(f"export LUDP_BULK_IO={best}\n", encoding="utf-8")
        print("已写入 .ludp_tuning.env，可执行：source .ludp_tuning.env")
    print(f"推荐配置：LUDP_BULK_IO={best}；完整报告：{out / 'memory_io_tuning.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
