"""Run a repository demo scenario and show values from the checked test process."""

from datetime import datetime
from hashlib import sha256
from pathlib import Path
import json
import os
import platform
import re
import signal
import subprocess
import sys
import tempfile

tool = Path(__file__).resolve().parent
repo = tool.parent
lab = repo / "artifacts/scenarios"
src = repo / "Proj40"
marker = lab / "build.path"
sys.path.insert(0, str(repo / "scripts"))
from source_identity import describe_sources

cases = {
    "F1-1": ("共享库两个入口", "probe_demo", r"F1：|原始入口=|事件核验"),
    "F1-2": ("八次独立启动与地址变化", "aslr_pie_validation", r"exec round [128]:|8 fresh images"),
    "F2-1": ("正常顺序的六参数", "probe_demo", r"F2：|F3：six"),
    "F2-2": ("第六参数的高 32 位", "probe_abi_validation", None),
    "F3-1": ("整数与浮点返回", "probe_demo", r"F2：|入口：floating|F3："),
    "F3-2": ("九层递归配对", "probe_abi_validation", None),
    "F4-1": ("逐字节恢复原入口", "probe_demo", r"清理："),
    "F4-2": ("四轮会话与映射回收", "probe_lifecycle_validation", None),
    "F5-1": ("停用后重新启用", "probe_lifecycle_validation", None),
    "F5-2": ("只停用一个入口", "multiprobe_validation", None),
    "F6-1": ("16 个函数与 17 个探针", "multiprobe_validation", None),
    "F6-2": ("一个入口上的 80 个编号", "multiprobe_validation", None),
    "F7-1": ("活动与阻塞两种主线程", "thread_signal_validation", None),
    "F7-2": ("信号递送与退出状态隔离", "thread_signal_validation", None),
    "A2-1": ("等值条件与返回配对", "probe_extensions_validation", None),
    "A2-2": ("低四位筛选", "probe_extensions_validation", None),
    "A3-1": ("导出八对用户态事件", "event_stream_demo", r"call_id=(1|8) |^SUMMARY "),
    "A4-1": ("条件命中时调用回调", "callback_validation", None),
    "A4-2": ("移除回调后继续采集", "callback_validation", None),
    "A5-1": ("修改条件和记录类型", "probe_extensions_validation", None),
    "A5-2": ("更新失败与旧配置恢复", "probe_extensions_validation", None),
    "Q01": ("事件环满载与恢复", "probe_abi_validation", None),
}


def sources():
    return sorted(
        f
        for f in src.iterdir()
        if f.name == "Makefile" or f.suffix in (".c", ".h", ".S")
    )


def stamp():
    h = sha256()
    for f in sources() + [Path(__file__), tool / "observations.patch"]:
        h.update(f.name.encode() + b"\0" + f.read_bytes() + b"\0")
    h.update(platform.machine().encode())
    return h.hexdigest()


def build():
    lab.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=lab, prefix="build-"))
    originals = {f.name: f.read_bytes() for f in sources()}
    for name, data in originals.items():
        (work / name).write_bytes(data)
    subprocess.run(
        [
            "patch",
            "--batch",
            "--forward",
            "--fuzz=0",
            "--silent",
            "-p0",
            "-i",
            str(tool / "observations.patch"),
        ],
        cwd=work,
        check=True,
    )
    # All original test statements must be present in order. Never patch the library.
    for name, data in originals.items():
        edited = (work / name).read_bytes()
        if edited == data:
            continue
        lines = iter(edited.splitlines())
        if not name.endswith("_validation.c") or not all(
            line in lines for line in data.splitlines()
        ):
            raise ValueError("观测补充改变了原有测试或实现 " + name)
    print("编译功能测试副本，保留原始测试与全部断言。", flush=True)
    subprocess.run(
        ["make", "-s", "-j2", *sorted({v[1] for v in cases.values()})],
        cwd=work,
        check=True,
    )
    (work / "source.sha256").write_text(stamp())
    marker.write_text(str(work) + "\n")
    print("已就绪  " + str(work) + "\n本地用例  ludp_case F2-1  和  ludp_case F2-2")


def native():
    if not (lab / "cloud.path").is_file():
        raise ValueError("请先完成本次云端复测。")
    from reproduce import verify_files, verify_bundle

    cloud = Path((lab / "cloud.path").read_text().strip()).resolve()
    if cloud.parent != lab.resolve() or not cloud.name.startswith("ci-"):
        raise ValueError("云端副本路径无效，请重新执行 cloud.sh。")
    d = cloud / "docs/archive/current"
    if not (d / "summary.json").is_file():
        raise ValueError("云端副本尚无实测结果，请先完成 A1-1 下载。")
    verify_files(d)
    data = json.loads((d / "summary.json").read_text())
    run = (data.get("pipeline") or {}).get("GITHUB_RUN_ID")
    identity = describe_sources(repo)
    if data["source_digest"] != identity["source_digest"]:
        raise ValueError("本次报告与当前源码不一致，请重新复测。")
    if not run or data["status"] != "PASS" or data["requirements"]["A1"] != "PASS":
        raise ValueError("当前云端复测没有通过 A1。")
    verify_bundle(d, data, identity)
    print("A1-2  读取独立副本中本次云端结果  •  Actions #" + str(run))
    for arch in ("x86_64", "arm64"):
        g = data["architectures"][arch]
        print(
            "\n" + arch,
            "  严格验收 %d/%d    UBSan %d/%d"
            % (
                g["full"]["passed"],
                g["full"]["total"],
                g["ubsan"]["passed"],
                g["ubsan"]["total"],
            ),
        )
        body = (d / arch / "full/02-entry-return.log").read_text()
        if "status: PASS" not in body or "exit_code: 0" not in body:
            raise ValueError(arch + " 的日志未通过")
        for line in body.splitlines():
            if line.startswith(("F2：", "F3：")):
                print(line)
        cb = (d / arch / "full/10-callback.log").read_text()
        if "status: PASS" not in cb or "exit_code: 0" not in cb:
            raise ValueError(arch + " 回调检查未通过")
        for line in cb.splitlines():
            if "register preservation:" in line:
                print(line)


def run(key):
    title, exe, pattern = cases[key]
    if not marker.is_file():
        raise ValueError("请先执行 ludp_case build")
    work = Path(marker.read_text().strip())
    if not work.resolve().is_relative_to(lab):
        raise ValueError("构建不在当前演示目录中。")
    if not work.is_dir() or (work / "source.sha256").read_text() != stamp():
        raise ValueError("源码、路径或工具有变化。请重新执行 ludp_case build")
    args = ["./" + exe] + (["--standalone"] if exe == "event_stream_demo" else [])
    log = lab / (
        "case-" + key + "-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".log"
    )
    print("\n" + key + "  " + title + "    │    " + " ".join(args), flush=True)
    p = subprocess.Popen(
        args,
        cwd=work,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        raw = p.communicate(timeout=90)[0]
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        raw = p.communicate()[0]
        log.write_bytes(raw)
        raise
    log.write_bytes(raw)
    rows = raw.decode("utf-8", "replace").splitlines()
    if p.returncode != 0 or any(re.search(r"\b(FAIL|SKIP)\b", r) for r in rows):
        print(*rows, sep="\n")
        print("未通过或有跳过项，退出码", p.returncode, " 日志", log)
        return 1
    label = "[" + key + "] "
    shown = [
        r[len(label) :] if not pattern else r
        for r in rows
        if (re.search(pattern, r) if pattern else r.startswith(label))
    ]
    if not shown:
        raise ValueError("本轮缺少该场景的输出。请查看 " + str(log))
    if key == "A3-1":
        data = json.loads(next(r[8:] for r in shown if r.startswith("SUMMARY ")))
        if [
            data[k]
            for k in ("calls", "events", "overflow", "return_missed", "runtime_stops")
        ] != [8, 16, 0, 0, 0]:
            raise ValueError("本轮导出计数不符。" + str(log))
    print(*shown, sep="\n")
    print("退出码", p.returncode, "   完整日志  " + log.name)
    return 0


def main():
    if len(sys.argv) > 2:
        raise ValueError("每次只指定一个场景编号")
    key = sys.argv[1].upper() if len(sys.argv) == 2 else "LIST"
    if key == "BUILD":
        build()
    elif key == "A1-2":
        native()
    elif key in cases:
        return run(key)
    elif key in ("LIST", "HELP", "--HELP"):
        print("准备    ludp_case build\n选择    ludp_case F1-1\n")
        for k, v in cases.items():
            print(k, v[0])
        print(
            "A1-1  按 docs/demo.md 发起云端复测。A1-2  对照同轮双架构日志。A3-2  按 docs/demo.md 执行真实内核合流。"
        )
    else:
        raise ValueError("请核对场景编号。ludp_case list 可查看本地场景。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        OSError,
        ValueError,
        KeyError,
        StopIteration,
        subprocess.SubprocessError,
    ) as e:
        print("未完成  " + str(e), file=sys.stderr)
        sys.exit(1)
