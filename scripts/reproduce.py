#!/usr/bin/env python3
"""Validate a source snapshot on GitHub Actions or from a source export."""

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import sys
import tempfile

from event_merge_demo import verify_streams
from merge_events import merge_events, parse_events
from source_identity import describe_sources, source_digest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Proj40"))
from benchmark import assess_samples, parse_output

CI_RESULTS = ROOT / "artifacts/ci-results"
ARCHES = {"x86_64": "x86_64", "aarch64": "arm64", "arm64": "arm64"}
PROFILES = {
    "full": ("-O2 -g -Wall -Wextra -Werror -fno-strict-aliasing -pthread", "-pthread",
             ["--full", "--require-kernel", "--require-merge", "--rounds", "5"]),
    "ubsan": ("-O1 -g -Wall -Wextra -Werror -fno-strict-aliasing -fno-omit-frame-pointer "
              "-fsanitize=undefined -fno-sanitize-recover=all -pthread",
              "-pthread -fsanitize=undefined -fno-sanitize-recover=all", ["--correctness-only"]),
}
COMMON = set("""preflight 01-build source-integrity 02-entry-return 03-lifecycle
04-multiprobe 05-threads 06-decoder 07-abi 08-api 08-aslr 09-advanced 10-callback
10-event-stream""".split())
REQUIREMENTS = "F1 F2 F3 F4 F5 F6 F7 A1 A2 A3 A4 A5".split()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def checksums(folder):
    lines = []
    for path in sorted(folder.rglob("*")):
        check(not path.is_symlink(), f"结果包含符号链接 {path}")
        if path.is_file() and path != folder / "SHA256SUMS":
            name = path.relative_to(folder).as_posix()
            lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {name}\n")
    return "".join(lines)


def seal(folder):
    (folder / "SHA256SUMS").write_text(checksums(folder), encoding="utf-8")


def verify_files(folder):
    actual = checksums(folder)
    expected = (folder / "SHA256SUMS").read_text(encoding="utf-8")
    check(actual and sorted(actual.splitlines()) == sorted(expected.splitlines()),
          f"{folder} 文件清单或 SHA-256 不匹配")


def new_folder(prefix):
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    dest = ROOT / "artifacts" / "reproduction" / f"{prefix}-{stamp}"
    dest.mkdir(parents=True)
    return dest


def pipeline_info():
    keys = ("GITHUB_SHA", "GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT")
    check(all(os.environ.get(k) for k in keys), "缺少 GitHub Actions 运行标识")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    check(head == os.environ["GITHUB_SHA"], "实际检出版本与本轮测试提交不同")
    return {key: os.environ[key] for key in keys}


def run_native(expected=None, sudo_full=False):
    arch = ARCHES.get(platform.machine())
    check(platform.system() == "Linux" and arch, "需要原生 Linux x86_64 或 ARM64")
    identity = describe_sources(ROOT)
    if expected:
        check(expected == arch, f"Runner 架构错误，要求 {expected}，实际为 {arch}")
        dest = CI_RESULTS / arch
        dest.mkdir(parents=True)
        write_json(dest / "pipeline.json", pipeline_info())
    else:
        dest = new_folder(arch)
    print(f"本机结果目录 {dest}", flush=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("LUDP_")
           and k not in ("CPPFLAGS", "UBSAN_OPTIONS", "MAKEFILES", "MAKEFLAGS", "GNUMAKEFLAGS")}
    env.update(CC="cc", AR="ar")
    # Build isolated snapshots. Neither profile can pick up the other's binaries.
    exits = {}
    for profile, (cflags, ldflags, args) in PROFILES.items():
        print(f"\n>>> {arch} / {profile}", flush=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            work = Path(tmp)
            for name in identity["source_sha256"]:
                (work / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, work / name)
            check(describe_sources(work) == identity, "复制期间源码发生变化")
            settings = dict(env, CFLAGS=cflags, LDFLAGS=ldflags)
            if profile == "ubsan":
                settings["UBSAN_OPTIONS"] = "print_stacktrace=1:halt_on_error=1"
            cmd = [sys.executable, "-B", "scripts/run_demo.py", *args,
                   "--evidence-only", "--output", str(dest / profile)]
            if sudo_full and profile == "full":
                # Explicitly requested only on ephemeral GitHub-hosted Linux runners.
                cmd = ["sudo", "-n", "env", "PYTHONDONTWRITEBYTECODE=1",
                       f"CFLAGS={cflags}", f"LDFLAGS={ldflags}", *cmd]
            exits[profile] = subprocess.run(cmd, env=settings, cwd=work).returncode
            if exits[profile] in (130, 143):
                break
    write_json(dest / "run.json", {"architecture": arch, "exit_codes": exits, **identity})
    seal(dest)
    print(f"本机结果目录 {dest}", flush=True)
    check(not any(exits.values()), f"存在未通过的配置 {exits}，请查阅相应 summary.json")
    inspect_arch(dest, arch, identity)
    print(f"{arch} 严格模式与 UBSan 复测通过。")


def check_identity(data, identity, folder):
    check(all(data[k] == v for k, v in identity.items()), f"{folder} 版本或源码清单不一致")


def inspect_full(folder, arch, identity):
    bench = folder / "benchmark"
    data = read_json(bench / "benchmark.json")
    check_identity(data, identity, bench)
    samples, skipped, errors = parse_output((bench / "benchmark.log").read_text(encoding="utf-8"))
    result = assess_samples(samples, 5, 1_000_000, data["process_returncode"], True, errors)
    check(result["passed"] and not skipped and not data["skipped"] and all(data[k] == v for k, v in result.items())
          and ARCHES[data["environment"]["machine"]] == arch,
          f"{bench} 五轮基准未通过或统计与原始样本不符")

    events = folder / "event-merge"
    stream = read_json(events / "summary.json")
    check_identity(stream, identity, events)
    meta = stream["collector"]
    check(stream["status"] == "PASS" and stream["required"] is True
          and stream["evidence_kind"] == "native_live_capture" and stream["trace_clock"] == "mono"
          and stream["kernel_event"] == "syscalls:sys_enter_getpid" and ARCHES[stream["architecture"]] == arch
          and meta["calls"] == 100 and meta["events"] == 200 and stream["clock_tolerance_ns"] == 100_000
          and not any(meta[k] for k in ("overflow", "return_missed", "runtime_stops")),
          f"{events} 真实合流记录不完整")
    stats = dict(line.split(":", 1) for line in
                 (events / "kernel-buffer-stats.txt").read_text(encoding="utf-8").splitlines() if ":" in line)
    check(all(int(stats[k]) == 0 for k in ("overrun", "commit overrun", "dropped events")),
          f"{events} 内核缓冲区存在丢失")
    ludp_text = (events / "ludp.perf").read_text(encoding="utf-8")
    raw = (events / "collector.log").read_text(encoding="utf-8")
    body, marker, tail = raw.partition("SUMMARY ")
    check(marker and json.loads(tail) == meta and body.partition("\n")[2] == ludp_text,
          f"{events} 采集日志与事件或摘要不符")
    ludp = parse_events(ludp_text, "ludp", "perf")
    kernel = parse_events((events / "kernel.ftrace").read_text(encoding="utf-8"), "kernel", "ftrace")
    metrics = verify_streams(ludp, kernel, meta, 100_000)
    merged = "".join(event.perf_line() for event in merge_events(ludp, kernel))
    check(metrics == stream["metrics"]
          and merged == (events / "merged.perf").read_text(encoding="utf-8").partition("\n")[2],
          f"{events} 事件重算与原结果不一致")
    totals = {mode: median(s["total_ns"] for s in samples if s["mode"] == mode) / 1e6
              for mode in result["median_ns"]}
    return dict(total_ms=totals, median_ns=result["median_ns"], overhead_ns=result["paired_overhead_ns"],
                max_latency_ms=result["max_latency_ms"],
                samples=len(samples), event_metrics=metrics)


ARCH_NAMES = {"x86_64": "x86_64", "arm64": "ARM64"}
STRICT_ONLY = {"11-benchmark", "kernel-uprobe", "12-event-merge"}
REPORT_ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.CalledProcessError)


def inspect_arch(folder, arch, identity):
    reports = {}
    for profile, (cflags, ldflags, _) in PROFILES.items():
        path = folder / profile
        data = read_json(path / "summary.json")
        check_identity(data, identity, path)
        check(data["source_sha256_after_build"] == identity["source_sha256"]
              and data["source_digest_after_build"] == identity["source_digest"],
              f"{path} 构建前后摘要不一致")
        full = profile == "full"
        env = data["environment"]
        check(ARCHES[env["machine"]] == arch and data["status"] == "PASS"
              and data["mode"] == ("full" if full else "correctness-only")
              and env["build_variables"]["CFLAGS"] == cflags and env["build_variables"]["LDFLAGS"] == ldflags,
              f"{path} 架构、构建参数或运行状态不符合要求")
        expected = COMMON | STRICT_ONLY if full else COMMON
        steps = data["steps"]
        check(len(steps) == len(expected) and
              {s["id"]: s["status"] for s in steps} == dict.fromkeys(expected, "PASS"),
              f"{path} 必测步骤缺失、重复、失败或跳过")
        for step in steps:
            if step["id"] in {"preflight", "source-integrity", "kernel-uprobe"}:
                continue
            check(step["exit_code"] == 0 and step["log"] == step["id"] + ".log"
                  and (path / step["log"]).read_text(encoding="utf-8").endswith(
                      f"\nexit_code: 0\nstatus: PASS\nelapsed_seconds: {step['elapsed_seconds']}\n"),
                  f"{path} 步骤 {step['id']} 日志与退出状态不符")
        required = set(REQUIREMENTS) - ({"A1"} if full else {"A1", "A3"})
        items = data["requirements"]
        check(len(items) == len(required) and
              {r["id"]: r["status"] for r in items} == dict.fromkeys(required, "PASS"),
              f"{path} 功能判定不完整")
        reports[profile] = dict(passed=len(steps), total=len(expected), finished_at=data["finished_at"],
                                path=f"{profile}/summary.json")
        if full:
            reports.update(cpu=env["cpu"], platform=env["platform"], **inspect_full(path, arch, identity))
    return reports


def inspect_inputs(inputs, identity, pipeline):
    sources = {}
    for folder in inputs:
        verify_files(folder)
        run = read_json(folder / "run.json")
        check_identity(run, identity, folder)
        arch = run["architecture"]
        check(arch in ARCH_NAMES and arch not in sources, "需要两种不同的原生架构")
        if pipeline:
            check(arch == folder.name and read_json(folder / "pipeline.json") == pipeline,
                  f"{folder} 的架构或流水线来源不匹配")
        check(run["exit_codes"] == {"full": 0, "ubsan": 0}, f"{arch} 有失败或未执行的配置")
        sources[arch] = folder
    check(set(sources) == set(ARCH_NAMES), "缺少原生架构记录")
    results = {arch: inspect_arch(sources[arch], arch, identity) for arch in ARCH_NAMES}
    return sources, results


# Only rendered after both native profiles, raw benchmark and event streams are verified.
FUNCTIONS = [
    ("F1", "动态库函数探针，命中时不触发 trap", "入口使用用户态跳转，核对命中事件与停顿计数", "02-entry-return.log"),
    ("F2", "按目标 ABI 读取至少前 6 个参数", "逐项比对六个整数类参数", "02-entry-return.log"),
    ("F3", "捕获函数返回值", "核对正常返回值及入口与返回事件配对", "02-entry-return.log"),
    ("F4", "恢复原始指令，无内存泄漏", "比对入口字节，检查会话映射回收及反复装卸", "03-lifecycle.log"),
    ("F5", "动态启用与禁用探针", "在安全点切换并核对事件与入口状态", "03-lifecycle.log"),
    ("F6", "同一进程至少 16 个并发探针", "验证 16 个不同地址及同址多探针", "04-multiprobe.log"),
    ("F7", "多线程运行无崩溃或死锁", "覆盖活动线程、阻塞线程及并发控制", "05-threads.log"),
    ("A1", "同时支持 x86_64 与 ARM64", "相同源码在两种原生架构完成严格模式和 UBSan", "summary.json"),
    ("A2", "按参数条件过滤", "验证单参数条件的匹配与拒绝", "09-advanced.log"),
    ("A3", "与 perf / ftrace 事件流合流", "使用 CLOCK_MONOTONIC，核对 perf-script 兼容输出与真实 ftrace 事件", "event-merge/summary.json"),
    ("A4", "探针内调用目标进程函数", "核对受约束回调及上下文恢复", "10-callback.log"),
    ("A5", "热更新探针", "在安全点更新配置，检查新配置生效和失败时旧配置保留", "09-advanced.log"),
]
CORRECTNESS = [
    ("上下文保存与恢复", "按架构检查通用寄存器、标志寄存器、浮点与向量状态", "07-abi.log"),
    ("多线程并发安全", "检查并发命中、线程暂停与恢复", "05-threads.log"),
    ("ASLR / PIE 兼容", "独立启动 PIE 进程，验证随机布局下的符号定位", "08-aslr.log"),
    ("信号安全", "检查控制期间的信号递送与恢复", "05-threads.log"),
]


def evidence_links(path):
    return " | ".join(f"[通过]({arch}/full/{path})" for arch in ARCH_NAMES)


def report_text(bundle):
    results = bundle["architectures"]
    finished = max(info[p]["finished_at"] for info in results.values() for p in PROFILES)
    lines = ["# proj40 轻量级用户态动态探针 · 赛题验收总报告", "",
             f"被测版本 **{bundle['project_version']}** · 实测完成时间 {finished}", ""]
    if bundle["kind"] == "archive-replay":
        lines += ["**离线复核通过。** 本次根据归档日志、样本和事件重新计算，未运行新测试。", ""]
    lines += ["**双架构自动验收通过。** F1–F7、A1–A5 和四项正确性检查均有实测证据。"
              "两种架构的用户态增量与插入、清理延迟均低于赛题上限。结论限于下列环境和用例。", "",
              "| 原生架构 | 严格模式（通过 / 必测） | UBSan（通过 / 必测） |",
              "| --- | ---: | ---: |"]
    for arch, name in ARCH_NAMES.items():
        info = results[arch]
        links = [f"[{p['passed']} / {p['total']}]({arch}/{p['path']})" for p in (info["full"], info["ubsan"])]
        lines.append(f"| {name} | {' | '.join(links)} |")
    lines += ["", "严格模式执行全部正确性检查、百万次基准、内核 uprobe 对照和真实 ftrace 合流。"
              "UBSan 使用未定义行为检测重新构建并复测正确性。每列按各自必测清单统计，任一必测项缺失或跳过均无法通过。", "",
              "## 1. 基础与进阶功能", "",
              "| 编号 | 赛题要求 | x86_64 | ARM64 | 验证范围 |",
              "| --- | --- | --- | --- | --- |"]
    for item, goal, detail, path in FUNCTIONS:
        lines.append(f"| {item} | {goal} | {evidence_links(path)} | {detail} |")
    lines += ["", "## 2. 正确性", "",
              "| 赛题要求 | x86_64 | ARM64 | 检查内容 |", "| --- | --- | --- | --- |"]
    for goal, detail, path in CORRECTNESS:
        lines.append(f"| {goal} | {evidence_links(path)} | {detail} |")
    lines += ["", "寄存器与信号检查覆盖已执行的 ABI 和线程场景。资源回收结论限于受测会话和映射。", "",
              "## 3. 性能指标对照", "",
              "| 指标 | 赛题要求 | x86_64 | ARM64 | 判定 |", "| --- | --- | ---: | ---: | --- |"]
    for label, group, key, limit, unit in (
        ("单次入口探针增量", "overhead_ns", "entry", 1000, "ns"),
        ("单次入口与返回合计增量", "overhead_ns", "return", 1000, "ns"),
        ("最大插入延迟", "max_latency_ms", "insert", 10, "ms"),
        ("最大完整清理延迟", "max_latency_ms", "cleanup", 10, "ms"),
    ):
        values = " | ".join(f"{results[a][group][key]:.3f} {unit}" for a in ARCH_NAMES)
        lines.append(f"| {label} | < {limit:,} {unit} | {values} | 通过 |")
    lines += ["| 无探针触发时的开销 | 零额外执行路径 | 入口未改写，零事件 | 入口未改写，零事件 | 路径检查通过 |", "",
              "插入与完整清理取所有用户态有效样本的最大值。完整清理包括移除、入口校验和分离。"
              "零开销按仅附加、未安装探针时的入口字节与事件计数核验。计时差包含系统噪声，不据此断言测量值恒为零，"
              "也不外推到已安装且过滤拒绝的情况。", "",
              "## 4. 百万次 getpid 标准基准", "",
              "每种模式每轮调用 `getpid` 1,000,000 次，共 5 轮。总耗时和单次成本分别取中位数。"
              "额外开销先逐轮减去同轮无探针成本，再取差值中位数。", "",
              "| 架构 | 模式 | 百万次总耗时（ms） | 单次成本（ns） | 额外开销（ns/次） |",
              "| --- | --- | ---: | ---: | ---: |"]
    for arch, name in ARCH_NAMES.items():
        info = results[arch]
        for mode, title in (("baseline", "无探针"), ("uprobe", "内核 uprobe"), ("entry", "用户态入口"),
                            ("return", "用户态入口与返回"), ("inert", "仅附加，未安装探针")):
            delta = "—" if mode == "baseline" else f"{info['overhead_ns'][mode]:+.3f}"
            lines.append(f"| {name} | {title} | {info['total_ms'][mode]:.3f} | {info['median_ns'][mode]:.3f} | {delta} |")
    lines += ["", "赛题给出的内核 uprobe 开销约 1,500–3,000 ns，仅作为参考范围。表中使用本轮实测值。", "",
              "## 5. 测试环境与复核材料", ""]
    for arch, name in ARCH_NAMES.items():
        info = results[arch]
        lines.append(f"- {name} · {info['cpu']} · `{info['platform']}` · [基准样本]({arch}/full/benchmark/benchmark.json)")
    if bundle.get("pipeline"):
        lines.append("- " + pipeline_link(bundle["pipeline"]))
    lines += ["", f"被测源码 SHA-256 `{bundle['source_digest']}`", "",
              "[结构化结果](summary.json) · [文件校验清单](SHA256SUMS)"]
    return "\n".join(lines) + "\n"


def pipeline_link(pipeline):
    job = f"https://github.com/{pipeline['GITHUB_REPOSITORY']}/actions/runs/{pipeline['GITHUB_RUN_ID']}"
    return f"[GitHub Actions 运行记录]({job}) · 第 {pipeline['GITHUB_RUN_ATTEMPT']} 次执行"


def verify_bundle(folder, bundle, identity):
    check_identity(bundle, identity, folder)
    check(bundle["status"] == "PASS" and bundle["kind"] == "native-merge", "本轮未通过，详见归档总报告")
    sources, results = inspect_inputs([folder / a for a in ARCH_NAMES], identity, bundle["pipeline"])
    check(bundle["architectures"] == results and bundle["requirements"] == dict.fromkeys(REQUIREMENTS, "PASS"),
          "汇总与原始记录不一致")
    check((folder / "report.md").read_text(encoding="utf-8") == report_text(bundle),
          "总报告与结构化数据不一致")
    return sources, results


def replay_identity(bundle, local):
    """Only an explicitly recorded re-render may use a different report generator."""
    if "report_generator_sha256" not in bundle:
        return local
    measured = bundle["source_sha256"]
    digest = source_digest(measured)
    expected = measured.copy()
    script = "scripts/reproduce.py"
    check(script in measured, "归档缺少原始报告生成脚本的摘要")
    expected[script] = bundle["report_generator_sha256"]
    check(expected == local["source_sha256"], "本地源码或报告生成脚本与归档不符")
    return dict(project_version=local["project_version"], source_sha256=measured, source_digest=digest)


def combine(inputs, pipeline=None):
    archived = not inputs
    identity = describe_sources(ROOT)
    if archived:
        archive = ROOT / "docs/archive/current"
        verify_files(archive)
        bundle = read_json(archive / "summary.json")
        identity = replay_identity(bundle, identity)
        sources, results = verify_bundle(archive, bundle, identity)
    else:
        sources, results = inspect_inputs(inputs, identity, pipeline)
    dest = CI_RESULTS if pipeline else new_folder("replay" if archived else "combined")
    if not pipeline:
        for arch, folder in sources.items():
            check(dest not in folder.resolve().parents and folder.resolve() not in dest.parents,
                  "输入和输出目录不能嵌套")
            shutil.copytree(folder, dest / arch, symlinks=True)
            verify_files(dest / arch)
            check(checksums(dest / arch) == checksums(folder), "复制期间结果发生变化")
    if archived:
        summary = dict(bundle, kind="archive-replay", architectures=results)
    else:
        summary = dict(pipeline=pipeline, kind="native-merge", status="PASS",
                       requirements=dict.fromkeys(REQUIREMENTS, "PASS"), architectures=results, **identity)
    write_json(dest / "summary.json", summary)
    (dest / "report.md").write_text(report_text(summary), encoding="utf-8")
    seal(dest)
    print(f"{'离线复核' if archived else '双架构原生验证'}通过，被测版本 {identity['project_version']}。报告 {dest / 'report.md'}")


def ci_report():
    pipeline = pipeline_info()
    CI_RESULTS.mkdir(parents=True, exist_ok=True)
    try:
        combine([CI_RESULTS / arch for arch in ARCH_NAMES], pipeline)
    except REPORT_ERRORS as exc:
        identity = describe_sources(ROOT)
        lines = ["# proj40 轻量级用户态动态探针 · 赛题验收总报告", "",
                 f"被测版本 **{identity['project_version']}** · **双架构验收未通过**", "",
                 f"核验失败，{exc}", "", pipeline_link(pipeline), "",
                 "未完成核验的项目不计为通过。请根据本轮记录定位失败步骤。", "",
                 "| 架构 | 模式 | 作业状态 | 未通过步骤 |", "| --- | --- | --- | --- |"]
        for arch, name in ARCH_NAMES.items():
            for profile in PROFILES:
                path = CI_RESULTS / arch / profile / "summary.json"
                try:
                    data = read_json(path)
                    state = f"[{data['status']}]({arch}/{profile}/summary.json)"
                    issues = [f"{s['id']} ({s['status']})" for s in data["steps"] if s["status"] != "PASS"]
                    detail = "、".join(issues) or "—"
                except REPORT_ERRORS:
                    state, detail = "无有效记录", "请查阅作业日志"
                lines.append(f"| {name} | {profile} | {state} | {detail} |")
        lines += ["", "验收要求包括 F1–F7、A1–A5、上下文与信号、线程安全及 ASLR/PIE。"
                  "每种架构须完成五轮百万次 getpid 对照和真实合流。用户态增量须低于 1,000 ns，"
                  "插入与清理均须低于 10 ms，未安装探针时入口不得增加执行路径。"]
        (CI_RESULTS / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        write_json(CI_RESULTS / "summary.json", dict(status="FAIL", reason=str(exc), pipeline=pipeline,
                                                     **identity))
        seal(CI_RESULTS)
        raise


def main():
    parser = argparse.ArgumentParser(description="从源码生成双架构报告或离线复核归档，无需联网")
    modes = parser.add_subparsers(dest="mode", required=True)
    run = modes.add_parser("run", help="在本机依次运行严格完整验证和 UBSan")
    run.add_argument("--ci-arch", choices=("x86_64", "arm64"), help="GitHub 托管作业的预期架构")
    run.add_argument("--sudo-full", action="store_true", help="仅在临时托管运行器上以 sudo 执行严格模式")
    modes.add_parser("ci-report", help="核验同一源码快照和同一轮 Actions 的两份产物")
    merge = modes.add_parser("merge", help="合并两种架构的本机结果，核对当前源码、日志和原始样本")
    merge.add_argument("folders", nargs=2, type=Path, metavar="DIR")
    modes.add_parser("replay", help="校验并重算随仓库交付的归档，不运行探针")
    args = parser.parse_args()
    try:
        if args.mode == "run":
            if args.sudo_full and not (args.ci_arch and os.getenv("LUDP_RUNNER") == "github-hosted"):
                parser.error("--sudo-full 仅用于 GitHub 托管运行器")
            run_native(args.ci_arch, args.sudo_full)
        elif args.mode == "ci-report":
            ci_report()
        else:
            combine(args.folders if args.mode == "merge" else None)
    except REPORT_ERRORS as exc:
        parser.exit(1, f"复现失败，{exc}\n")


if __name__ == "__main__":
    main()
