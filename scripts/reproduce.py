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
import subprocess
import sys
import tempfile

from event_merge_demo import verify_streams
from merge_events import merge_events, parse_events
from source_identity import describe_sources, read_version, source_digest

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
10-event-stream event-merge-validation""".split())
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
                   "--output", str(dest / profile / "ci")]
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
    check(not any(exits.values()), f"存在未通过的配置 {exits}，请查阅相应 report.md")
    inspect_arch(dest, arch, identity, False)
    print(f"{arch} 严格模式与 UBSan 复测通过。")


def check_identity(data, identity, folder):
    check(all(data[k] == v for k, v in identity.items()), f"{folder} 版本或源码清单不一致")


def inspect_full(folder, arch, identity):
    bench = folder / "benchmark"
    data = read_json(bench / "benchmark.json")
    check_identity(data, identity, bench)
    samples, skipped, errors = parse_output((bench / "benchmark.log").read_text(encoding="utf-8"))
    result = assess_samples(samples, 5, 1_000_000, data["process_returncode"], True, errors)
    check(result["passed"] and not skipped and all(data[k] == v for k, v in result.items())
          and ARCHES[data["environment"]["machine"]] == arch and (bench / "benchmark.md").is_file(),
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
    check(metrics == stream["metrics"] and (events / "report.md").is_file()
          and merged == (events / "merged.perf").read_text(encoding="utf-8").partition("\n")[2],
          f"{events} 事件重算与原结果不一致")
    return dict(median_ns=result["median_ns"], overhead_ns=result["paired_overhead_ns"],
                max_latency_ms=result["max_latency_ms"],
                samples=len(samples), event_metrics=metrics)


def inspect_arch(folder, arch, identity, legacy):
    reports = {}
    for profile, (cflags, ldflags, _) in PROFILES.items():
        summaries = list((folder / profile / "ci").glob("*/summary.json"))
        check(len(summaries) == 1, f"{folder}/{profile} 必须有且只有一份运行摘要")
        path = summaries[0].parent
        data = read_json(summaries[0])
        check_identity(data, identity, path)
        check(data["source_sha256_after_build"] == identity["source_sha256"]
              and data["source_digest_after_build"] == identity["source_digest"],
              f"{path} 构建前后摘要不一致")
        full = profile == "full"
        env = data["environment"]
        check(ARCHES[env["machine"]] == arch and data["status"] == "PASS"
              and data["mode"] == ("full" if full else "correctness-only")
              and env["build_variables"]["CFLAGS"] == cflags and env["build_variables"]["LDFLAGS"] == ldflags
              and (path / "report.md").is_file(), f"{path} 架构、构建参数、报告或运行状态不符合要求")
        passing = COMMON.copy()
        if legacy:
            passing.update(("evaluation-validation", "source-identity-validation"))
        missing = set()
        if full:
            passing.update(("11-benchmark", "kernel-uprobe", "12-event-merge"))
        else:
            missing.update(("benchmark", "kernel-uprobe", "12-event-merge"))
        expected = {k: "PASS" for k in passing}
        expected.update({k: "SKIP" for k in missing})
        steps = data["steps"]
        check(len(steps) == len(expected) and {s["id"]: s["status"] for s in steps} == expected,
              f"{path} 缺少必测步骤或包含失败、非预期跳过")
        for step in steps:
            if step["id"] in passing - {"preflight", "source-integrity", "kernel-uprobe"}:
                check(step["exit_code"] == 0 and step["log"] == step["id"] + ".log"
                      and (path / step["log"]).is_file(), f"{path} 步骤日志缺失或退出异常")
        required = {k: "SKIP" if k == "A1" or (not full and k == "A3") else "PASS"
                    for k in REQUIREMENTS}
        check({r["id"]: r["status"] for r in data["requirements"]} == required, f"{path} 功能判定不完整")
        reports[profile] = dict(passed=len(passing), skipped=len(missing),
                                path=(path / "report.md").relative_to(folder).as_posix())
        if full:
            reports.update(inspect_full(path, arch, identity))
    return reports


def combine(inputs, pipeline=None):
    archived = not inputs
    legacy = False
    sources = {}
    if archived:
        archive = ROOT / "docs/archive/current"
        verify_files(archive)
        sources = {a: archive / a for a in ("x86_64", "arm64")}
        legacy = (archive / "latest.json").is_file() and not (archive / "summary.json").is_file()
        first = list(sources["x86_64"].glob("full/ci/*/summary.json"))
        check(len(first) == 1, "归档缺少唯一的 x86_64 完整报告")
        data = read_json(first[0])
        identity = {key: data[key] for key in ("project_version", "source_digest", "source_sha256")}
        check(source_digest(identity["source_sha256"]) == identity["source_digest"], "归档源码摘要不符")
    else:
        identity = describe_sources(ROOT)
        for folder in inputs:
            verify_files(folder)
            run = read_json(folder / "run.json")
            check_identity(run, identity, folder)
            arch = run["architecture"]
            check(arch in ("x86_64", "arm64") and arch not in sources, "需要两种不同的原生架构")
            if pipeline:
                check(arch == folder.name and read_json(folder / "pipeline.json") == pipeline,
                      f"{folder} 的架构或流水线来源不匹配")
            check(run["exit_codes"] == {"full": 0, "ubsan": 0}, f"{folder} 有失败或未执行的配置")
            sources[arch] = folder

    results = {a: inspect_arch(sources[a], a, identity, legacy) for a in ("x86_64", "arm64")}
    if archived and not legacy:
        bundle = read_json(archive / "summary.json")
        check_identity(bundle, identity, archive)
        check(bundle["kind"] == "native-merge" and bundle["status"] == "PASS"
              and bundle["architectures"] == results
              and bundle["requirements"] == dict.fromkeys(REQUIREMENTS, "PASS"),
              "归档汇总与原始记录不一致")
        for arch, folder in sources.items():
            verify_files(folder)
            run = read_json(folder / "run.json")
            check_identity(run, identity, folder)
            check(run["architecture"] == arch and run["exit_codes"] == {"full": 0, "ubsan": 0}
                  and read_json(folder / "pipeline.json") == bundle["pipeline"],
                  f"{arch} 归档运行来源或状态不一致")
    kind = "归档数据离线复核" if archived else "原生复测汇总"
    dest = CI_RESULTS if pipeline else new_folder("replay" if archived else "combined")
    lines = [f"# LUDP 双架构{kind}", "",
             f"被测版本 `{identity['project_version']}` · 汇总工具版本 `{read_version(ROOT)}`", "",
             f"被测源码 SHA-256 `{identity['source_digest']}`", "",
             "本次仅读取已有记录，未重新执行探针或采集性能数据。" if archived else
             "本报告合并两台主机分别生成的实测数据，原始记录随报告保存。", "",
             "**核验通过**。各项结论仅适用于被测版本、记录的运行环境和已执行的用例。", "",
             "## 功能与正确性", "",
             "F1–F7、A2–A5 由各架构严格模式逐项核验。A1 由两架构相同源码及四份通过的报告联合判定。", "",
             "| 架构 | 严格模式 | UBSan | A3 核验调用数 | 最大区间偏差 (ns) |",
             "| --- | --- | --- | ---: | ---: |"]
    for arch, info in results.items():
        if not pipeline:
            check(dest not in sources[arch].resolve().parents and sources[arch].resolve() not in dest.parents,
                  "输入和输出目录不能嵌套")
            shutil.copytree(sources[arch], dest / arch, symlinks=True)
            check(checksums(dest / arch) == checksums(sources[arch]), "复制期间结果发生变化")
        links = [f"[{p['passed']} PASS / {p['skipped']} SKIP]({arch}/{p['path']})"
                 for p in (info["full"], info["ubsan"])]
        m = info["event_metrics"]
        lines.append(f"| {arch} | {' | '.join(links)} | {m['calls_verified']} | {m['maximum_interval_skew_ns']} |")
    lines += ["", "UBSan 的三项跳过为性能、内核对照与真实合流，均已在严格模式核验。",
              "", "## 五轮 getpid 基准", "",
              "每轮每种模式调用 1,000,000 次。增量取同轮减去基线后的中位数，延迟取用户态样本最大值。", "",
              "| 架构 | 基线 (ns) | 入口增量 (ns) | 入口加返回增量 (ns) | 内核增量 (ns) | 插入 (ms) | 移除 (ms) | 完整清理 (ms) |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for arch, info in results.items():
        ns, ms = info["overhead_ns"], info["max_latency_ms"]
        lines.append(f"| {arch} | {info['median_ns']['baseline']:.3f} | {ns['entry']:.3f} | {ns['return']:.3f} | {ns['uprobe']:.3f} | "
                     f"{ms['insert']:.3f} | {ms['remove']:.3f} | {ms['cleanup']:.3f} |")
    lines += ["", "两种用户态增量均须低于 1,000 ns，插入、移除和完整清理均须低于 10 ms。",
              "", "[结构化结果](summary.json) · [文件校验清单](SHA256SUMS)"]
    if pipeline:
        lines[2:2] = provenance(pipeline)
    write_json(dest / "summary.json", dict(pipeline=pipeline, kind="archive-replay" if archived else "native-merge",
               status="PASS", requirements=dict.fromkeys(REQUIREMENTS, "PASS"), architectures=results, **identity))
    (dest / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    seal(dest)
    print(f"{kind}通过，被测版本 {identity['project_version']}。报告 {dest / 'report.md'}")


REPORT_ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.CalledProcessError)


def provenance(pipeline):
    project = "https://github.com/" + pipeline["GITHUB_REPOSITORY"]
    sha = pipeline["GITHUB_SHA"]
    job = f"https://github.com/{pipeline['GITHUB_REPOSITORY']}/actions/runs/{pipeline['GITHUB_RUN_ID']}"
    return [f"[测试快照]({project}/commit/{sha}) `{sha}`", "",
            f"[GitHub Actions 运行记录]({job}) · 第 {pipeline['GITHUB_RUN_ATTEMPT']} 次执行", ""]


def ci_report():
    # Each upstream artifact contains a distinct architecture directory.
    pipeline = pipeline_info()
    CI_RESULTS.mkdir(parents=True, exist_ok=True)
    try:
        combine([CI_RESULTS / "x86_64", CI_RESULTS / "arm64"], pipeline)
    except REPORT_ERRORS as exc:
        lines = ["# LUDP 双架构验证未通过", "",
                 *provenance(pipeline),
                 f"核验失败，{exc}", "", "以下为本轮已收到的作业报告，缺失或失败的配置不计为通过。", ""]
        for arch in ("x86_64", "arm64"):
            for profile in PROFILES:
                reports = list((CI_RESULTS / arch / profile / "ci").glob("*/report.md"))
                link = (f"[查看报告]({reports[0].relative_to(CI_RESULTS).as_posix()})"
                        if len(reports) == 1 else "未收到唯一报告，请查看对应作业日志")
                lines.append(f"- {arch} / {profile} — {link}")
        (CI_RESULTS / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        write_json(CI_RESULTS / "summary.json", dict(status="FAIL", reason=str(exc), pipeline=pipeline,
                                               **describe_sources(ROOT)))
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
