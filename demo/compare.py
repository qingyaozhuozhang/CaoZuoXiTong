"""Run two self-contained, same-host comparisons against uftrace."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

import peer_view

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LAB = ROOT / "artifacts/scenarios"
MARKER = LAB / "peers.path"
sys.path.insert(0, str(ROOT / "scripts"))
from source_identity import describe_sources

MODES = ("baseline", "LUDP", "uftrace", "uftrace-ret")
ORDERS = ((0, 2, 1, 3), (2, 3, 0, 1), (3, 1, 2, 0), (1, 0, 3, 2), (3, 0, 1, 2))
N = 1_000_000
WARMUP = 10_000


def check(ok, message):
    if not ok:
        raise ValueError(message)


def environment():
    check(
        platform.system() == "Linux" and platform.machine() == "x86_64",
        "uftrace 补充实验使用 x86_64 Linux。",
    )
    env = dict(os.environ, LC_ALL="C")
    # An extracted Ubuntu package can be used without installing it system-wide.
    prefix = os.environ.get("LUDP_UFTRACE_PREFIX")
    options = []
    if prefix:
        base = Path(prefix).resolve()
        libs = base / "lib/x86_64-linux-gnu"
        exe = str(base / "bin/uftrace")
        env["LD_LIBRARY_PATH"] = str(libs)
        options = ["-L", str(libs / "uftrace")]
    else:
        exe = shutil.which("uftrace")
    check(
        exe and os.access(exe, os.X_OK),
        "未找到 uftrace。请安装 uftrace 或设置 LUDP_UFTRACE_PREFIX。",
    )
    for binary in ("patch", "cc", "make", "taskset"):
        check(shutil.which(binary), f"缺少 {binary}")
    cpus = sorted(os.sched_getaffinity(0))
    chosen = [2, 4, 6, 8] if {2, 4, 6, 8}.issubset(cpus) else cpus[:4]
    check(os.access("/dev/shm", os.W_OK | os.X_OK), "/dev/shm 不可写。")
    if shutil.disk_usage("/dev/shm").free < 1024 ** 3:
        print("注意：/dev/shm 可用空间不足 1 GiB，长记录可能失败。")
    version = call([exe, "--version"], env).strip()
    check(re.search(r"\buftrace\s+v?\d+\.\d+", version), "无法识别 uftrace")
    info = dict(
        kernel=platform.release(),
        cpus=chosen,
        version=version,
        source_digest=describe_sources(ROOT)["source_digest"],
        driver_sha256={
            f: hashlib.sha256((HERE / f).read_bytes()).hexdigest()
            for f in ("compare.py", "measure.c", "six.patch")
        },
    )
    print("同机对照   Linux x86_64   CPU", *chosen, flush=True)
    return exe, options, env, info


def call(args, env):
    result = subprocess.run(
        args,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
        timeout=150,
    )
    check(
        result.returncode == 0,
        f"{Path(args[0]).name} 退出码 {result.returncode}\n"
        + (result.stdout + result.stderr)[-1200:],
    )
    return result.stdout + result.stderr


def build(group):
    # One build per pair, using the same benchmark loop and the current library.
    work = group / "build"
    work.mkdir()
    for f in (ROOT / "Proj40").iterdir():
        if f.name == "Makefile" or f.suffix in (".c", ".h", ".S"):
            shutil.copyfile(f, work / f.name)

    def compile_cmd(*cmd):
        subprocess.run(cmd, cwd=work, check=True)

    compile_cmd("make", "-s", "-j2", "libludp.a", "libprobe_targets.so")
    opts = [
        "cc",
        "-O2",
        "-g",
        "-Wall",
        "-Wextra",
        "-fno-strict-aliasing",
        "-pthread",
        "-fno-builtin",
        "-I.",
        str(HERE / "measure.c"),
        "libludp.a",
        "-ldl",
    ]
    compile_cmd(*opts, "-o", "getpid")
    compile_cmd(
        "patch",
        "--silent",
        "--batch",
        "--forward",
        "--fuzz=0",
        "-p0",
        "-i",
        str(HERE / "six.patch"),
    )
    compile_cmd(*opts, "-L.", "-lprobe_targets", "-Wl,-rpath,$ORIGIN", "-o", "six")


def trial(ctx, mode, rnd, count, out, tmp, target):
    uf, opts, env, info = ctx
    symbol = out.name
    cmd = [
        str(target),
        "return" if mode == "LUDP" else "baseline",
        str(count),
        str(rnd),
    ]
    pin = ["taskset", "-c", ",".join(map(str, info["cpus"]))]
    rec = str(tmp / f"{rnd}-{mode}")
    if mode.startswith("uftrace"):
        trace = [uf, "record", *opts, "-b", "4m", "-d", rec, "--force", "-F", symbol]
        if mode == "uftrace-ret":
            if symbol == "six":
                trace += ["-A", "six@arg1,arg2,arg3,arg4,arg5,arg6"]
            trace += ["-R", symbol + "@retval"]
        cmd = trace + cmd
    log = out / f"{rnd}-{mode}.log"
    text = call(pin + cmd, env)
    log.write_text(text)
    samples = [line for line in text.splitlines() if line.startswith("SAMPLE ")]
    check(len(samples) == 1, f"缺少唯一的计时样本，见 {log}")
    item = dict(re.findall(r"(\w+)=(\S+)", samples[0]))
    check(
        item["status"] == "PASS"
        and int(item["iterations"]) == count
        and int(item["round"]) == rnd
        and int(item["total_ns"]) > 0
        and int(item["events"]) == (2 * count if mode == "LUDP" else 0)
        and all(int(item[k]) == 0 for k in ("drops", "missed", "stops")),
        f"采集计数异常，见 {log}",
    )
    if mode.startswith("uftrace"):
        report = call(pin + [uf, "report", "-d", rec], env)
        text += "\n" + report
        log.write_text(text)
        expected = count + WARMUP
        check(
            re.search(rf"\s+{expected}\s+{symbol}\s*$", report, re.M),
            f"uftrace 调用数不符，见 {log}",
        )
        if mode == "uftrace-ret":
            replay = call(pin + [uf, "replay", "-d", rec], env)
            if symbol == "six":
                matches = replay.count("six(1, 2, 3, 4, 5, 6) = 183;")
                field = "verified_six_and_return_count"
            else:
                matches = sum(
                    1
                    for a, b in re.findall(
                        r"\[\s*(\d+)\]\s*\| getpid\(\) = (\d+);", replay
                    )
                    if a == b
                )
                field = "verified_return_count"
            log.write_text(text + f"\n{field}={matches}\n")
            check(matches == expected, f"uftrace 回放字段或数量不符，见 {log}")
    value = int(item["total_ns"]) / count
    print(f"{mode:13} {rnd}   {value:10.3f} ns/次", flush=True)
    return value


def run(group, symbol, ctx):
    out = Path(tempfile.mkdtemp(dir=group, prefix="trial-")) / symbol
    out.mkdir()
    print("独立结果目录", out)
    print(symbol, "第 0 轮试运行，正式 5 轮。每轮预热 1 万次，计时 100 万次。")
    target = group / "build" / symbol
    rows = []
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="proj40-") as tmp:
        for rnd, order in enumerate((range(4), *ORDERS)):
            row = {}
            for idx in order:
                mode = MODES[idx]
                row[mode] = trial(
                    ctx, mode, rnd, N if rnd else N // 10, out, Path(tmp), target
                )
            if rnd:
                rows.append(row)
            time.sleep(0.12)
    diffs = {k: [round(r[k] - r["baseline"], 6) for r in rows] for k in MODES[1:]}
    med = {k: statistics.median(ds) for k, ds in diffs.items()}
    data = dict(
        ctx[-1],
        group=group.name,
        workload=symbol,
        rounds=rows,
        differences_ns=diffs,
        median_ns=med,
    )
    path = out / "summary.json"
    path.write_text(json.dumps(data, indent=2) + "\n")
    peer_view.read_run(path, symbol)
    print(f"\n{symbol}  各轮相对无探针基线的增量（ns/次）\n轮次             LUDP     uftrace-ret")
    for i, (a, b) in enumerate(zip(diffs["LUDP"], diffs["uftrace-ret"]), 1):
        print(f" {i}       {a:12.3f}    {b:12.3f}")
    print(f'中位数   {med["LUDP"]:12.3f}    {med["uftrace-ret"]:12.3f}')
    print("只计调用循环，不含启动和报告生成。\n原始数据", path)
    (group / f"{symbol}.path").write_text(str(path) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "getpid", "six", "view"])
    name = parser.parse_args().mode
    LAB.mkdir(parents=True, exist_ok=True)
    if name == "check":
        environment()
        print("依赖检查完成，实际采集以回放校验为准。")
        return
    if name == "getpid":
        group = Path(tempfile.mkdtemp(dir=LAB, prefix="peers-"))
        MARKER.write_text(str(group) + "\n")
        ctx = environment()
        build(group)
        run(group, name, ctx)
        return
    check(MARKER.is_file(), "请先运行 getpid 对照。")
    group = Path(MARKER.read_text().strip()).resolve()
    check(group.parent == LAB.resolve() and group.name.startswith("peers-"), "对照目录无效")

    def result(symbol):
        marker = group / (symbol + ".path")
        check(marker.exists() and marker.read_text().strip(), f"请先完成本组 {symbol} 对照。")
        path = Path(marker.read_text().strip()).resolve()
        check(path.is_relative_to(group), "结果目录不匹配")
        return path

    first = result("getpid")
    if name == "six":
        (group / "six.path").write_text("")
        ctx = environment()
        previous = json.loads(first.read_text())
        check(
            all(previous[k] == v for k, v in ctx[-1].items()), "实验条件已变化，请从 getpid 重新开始。"
        )
        run(group, name, ctx)
    else:
        html = peer_view.page(first, result("six"))
        output = group / "peers.html"
        output.write_text(html)
        print(output.as_uri())


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError, KeyError, TypeError) as e:
        sys.exit(f"同机对照未完成：{e}")
