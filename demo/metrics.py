#!/usr/bin/env python3
"""只读展示五轮 getpid 基准。读取原始样本，按项目的配对规则重算每项指标。"""
import argparse
import json
import math
import statistics
import sys
from pathlib import Path

MODES = {"baseline": 0, "inert": 0, "entry": 1, "return": 2, "uprobe": 1}
TITLES = {
    "baseline": "无探针基线", "inert": "仅附加会话，未安装探针",
    "entry": "用户态入口", "return": "用户态入口与返回",
    "kernel": "内核 uprobe 与用户态入口", "attach": "附加会话",
    "insert": "插入探针", "remove": "移除探针",
    "detach": "分离会话", "cleanup": "完整清理",
}
LATENCY = ("attach", "insert", "remove", "detach", "cleanup")
ROUNDS = range(1, 6)
COUNT = 1_000_000


def read(path, label="来源"):
    if path.is_dir():
        path = next((path / filename for filename in
                     ("benchmark.json", "benchmark/benchmark.json", "benchmark.log", "11-benchmark.log")
                     if (path / filename).is_file()), path / "benchmark.json")
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        doc = json.loads(text)
        env = doc.get("environment", {})
        if doc.get("parse_errors") or doc.get("skipped") or doc.get("process_returncode", 0) != 0:
            raise ValueError("原始记录含解析异常、跳过项或进程失败")
        records = doc["samples"]
        note = "  ".join(str(x) for x in (env.get("machine"), env.get("date")) if x)
        failed = doc.get("passed") is False
    else:
        records, note, failed = [], "", False
        for line in text.splitlines():
            if line.startswith("SAMPLE "):
                records.append(dict(s.split("=", 1) for s in line.split()[1:]))
            elif line.startswith("SKIP ") or line.startswith("exit_code:") and line.strip() != "exit_code: 0":
                raise ValueError("原始日志包含跳过项或进程失败")
            elif line.startswith("status:") and line.strip() != "status: PASS":
                failed = True
    print(label + "  " + str(path))
    if note:
        print(note)
    samples = {}
    for s in records:
        mode, rnd = s["mode"], int(str(s["round"]))
        key = mode, rnd
        if mode not in MODES or rnd not in ROUNDS or key in samples:
            raise ValueError(f"无效或重复的样本 {mode} / 第 {rnd} 轮")
        if s["status"] != "PASS" or any(int(str(s[k])) for k in ("drops", "missed", "stops")):
            raise ValueError(f"{mode} 第 {rnd} 轮失败，有丢失、遗漏或运行期停止")
        if int(str(s["iterations"])) != COUNT or int(str(s["events"])) != MODES[mode] * COUNT:
            raise ValueError(f"{mode} 第 {rnd} 轮调用次数或事件数不符合五轮百万次配置")
        times = {name: float(s[name]) for name in ("ns_per_call", *(k + "_ms" for k in LATENCY))}
        total = int(str(s["total_ns"]))
        if total <= 0 or any(not math.isfinite(v) or v < 0 for v in times.values()):
            raise ValueError(f"{mode} 第 {rnd} 轮存在无效计时")
        if abs(total / COUNT - times["ns_per_call"]) > 0.000501:
            raise ValueError(f"{mode} 第 {rnd} 轮总时长与单次均值不符")
        if mode == "inert":
            times.update({k: int(str(s[k])) for k in ("iterations", "events", "stops")})
        samples[key] = times
    missing = [(m, r) for m in MODES for r in ROUNDS if (m, r) not in samples]
    if missing:
        raise ValueError("缺少样本 " + "、".join(f"{m} 第 {r} 轮" for m, r in missing))
    return samples, failed


def show(samples, item):
    print(f"\n{TITLES[item]}  |  每种模式 5 轮，每轮 1,000,000 次 getpid")
    def series(mode, field="ns_per_call"):
        return [samples[mode, r][field] for r in ROUNDS]

    def diff(mode):
        return [x - y for x, y in zip(series(mode), series("baseline"))]

    median = statistics.median
    value, limit = None, None
    if item in LATENCY:
        rows = list(zip(series("entry", item + "_ms"), series("return", item + "_ms")))
        print("轮次    仅入口 / ms    入口与返回 / ms")
        for rnd, (entry, both) in enumerate(rows, 1):
            print(f"  {rnd}   {entry:12.3f}   {both:16.3f}")
        value = max(max(row) for row in rows)
        print(f"10 个样本的最大值    {value:.3f} ms")
        if item in ("insert", "remove", "cleanup"):
            limit = (10, "ms")
        elif item in ("attach", "detach"):
            print("该阶段单独展示，不设独立达标阈值。")
        if item == "cleanup":
            print("从移除开始至分离结束，包含入口恢复校验。")
    elif item == "baseline":
        print("轮次    每轮总时长 / ms    平均耗时 / (ns/次)")
        for rnd, x in enumerate(series("baseline"), 1):
            # 此处每轮恰为一百万次，因此总毫秒数与平均纳秒数数值相同。
            print(f"  {rnd}   {x:16.3f}    {x:18.3f}")
        print(f"无探针耗时中位数    {median(series('baseline')):.3f} ns/次")
    elif item == "inert":
        print("轮次     未附加       仅附加     同轮差值  (ns/次)")
        delta = diff(item)
        for rnd, (base, attached, extra) in enumerate(zip(series("baseline"), series(item), delta), 1):
            print(f"  {rnd}   {base:8.3f}    {attached:9.3f}   {extra:+10.3f}")
        print(f"差值中位数  {median(delta):+.3f} ns/次    差值 = 仅附加 − 未附加")
        print(f"仅附加时累计调用 {sum(series(item, 'iterations')):,} 次    探针事件 {sum(series(item, 'events'))} 条"
              f"    运行期跟踪停止 {sum(series(item, 'stops'))} 次")
        # An inert sample passes only if the entry bytes match before and after the loop.
        print(f"入口字节核验  {len(delta)}/{len(ROUNDS)} 轮通过    getpid 入口未增加探针跳转")
    elif item == "kernel":
        print("采集方式    内核 uprobe 采样 IP 和 TID    LUDP 记录函数入口事件")
        print("轮次    基线      内核耗时   内核增量     用户态入口增量  (ns/次)")
        for rnd, (b, k, dk, du) in enumerate(zip(series("baseline"), series("uprobe"),
                                                  diff("uprobe"), diff("entry")), 1):
            print(f"  {rnd}  {b:8.3f}  {k:10.3f}  {dk:+10.3f}   {du:+12.3f}")
        kernel, entry = increment(samples, "uprobe"), increment(samples, "entry")
        print(f"增量中位数    内核 {kernel:+.3f}    用户态入口 {entry:+.3f} ns/次")
        if kernel > 0 and entry >= 0:
            change = (entry - kernel) / kernel
            if abs(change) < 0.0005:
                print("getpid 单次额外开销    两项中位数相差不足 0.1%")
            else:
                direction = "降低" if change < 0 else "增加"
                print(f"getpid 单次额外开销    LUDP 入口相比内核 uprobe {direction} {abs(change):.1%}")
        else:
            print("增量中位数不适合计算百分比，请比较两项纳秒读数。")
    else:
        print("轮次    基线      本模式耗时   同轮增量  (ns/次)")
        for rnd, (b, x, dx) in enumerate(zip(series("baseline"), series(item), diff(item)), 1):
            print(f"  {rnd}  {b:8.3f}   {x:10.3f}   {dx:+9.3f}")
        value = increment(samples, item)
        print(f"耗时中位数    {median(series(item)):.3f} ns/次    同轮增量中位数    {value:+.3f} ns/次")
        limit = (1000, "ns/次")
    if limit:
        print(f"本项要求    < {limit[0]} {limit[1]}    {'达标' if value < limit[0] else '未达标'}")
    return over_limit(samples)


def increment(samples, mode):
    return statistics.median(samples[mode, r]["ns_per_call"] - samples["baseline", r]["ns_per_call"]
                             for r in ROUNDS)


def over_limit(samples):
    for mode in ("entry", "return"):
        if increment(samples, mode) >= 1000:
            return True
        if any(samples[mode, r][k] >= 10 for k in ("insert_ms", "remove_ms", "cleanup_ms") for r in ROUNDS):
            return True
    return False


def show_summary(first, second):
    """两批分别按同轮基线计算增量，不混合不同批次的样本。"""
    def measures(samples):
        def longest(field):
            return max(samples[m, r][field] for m in ("entry", "return") for r in ROUNDS)

        entry, kernel = increment(samples, "entry"), increment(samples, "uprobe")
        reduction = f"{(kernel - entry) / kernel:.1%}" if kernel > 0 and entry >= 0 else "—"
        return (f"{kernel:.3f}", f"{entry:.3f}", f"{increment(samples, 'return'):.3f}", reduction,
                f"{longest('insert_ms'):.3f}", f"{longest('cleanup_ms'):.3f}")

    print("\n百万次调用与探针开销小结  ·  getpid")
    print("指标                          第一批      第二批")
    labels = ("内核 uprobe 增量中位数 (ns) ", "仅入口增量中位数 (ns)       ",
              "入口与返回增量中位数 (ns)   ", "入口相对内核的开销降幅      ",
              "最大插入延迟 (ms)           ", "最大完整清理延迟 (ms)       ")
    for label, a, b in zip(labels, measures(first), measures(second)):
        print(f"{label}{a:>8}    {b:>8}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="包含 benchmark.json 的目录，或 JSON、SAMPLE 日志文件")
    parser.add_argument("item", choices=TITLES, help="选择要核算的性能指标")
    parser.add_argument("--summary", type=Path, metavar="FIRST",
                        help="在第二批完整清理结果后，附上与第一批基准的对比表")
    args = parser.parse_args()
    if args.summary is not None and args.item != "cleanup":
        parser.error("--summary 仅用于 cleanup")
    try:
        samples, failed = read(args.source, "第二批来源" if args.summary is not None else "来源")
        exceeds = show(samples, args.item)
        if args.summary is not None:
            first, first_failed = read(args.summary, "第一批来源")
            if first == samples:
                raise ValueError("请提供两批独立测量的样本")
            show_summary(first, samples)
            failed |= first_failed
            exceeds |= over_limit(first)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, AttributeError) as exc:
        print(f"无法核算，{exc}。请检查本轮原始数据。", file=sys.stderr)
        return 2
    if failed or exceeds:
        print("注意    该批基准存在失败或未达标项，不能据本页认定整批通过。")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
