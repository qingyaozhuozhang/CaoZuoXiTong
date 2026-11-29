# 功能演示与结果复现

本指南说明演示步骤、预期输出和失败定位方法。演示程序自行创建受控目标进程，展示入口跳转、六参数与返回值采集、生命周期和并发检查。完整流程另含 ABI、ASLR/PIE、进阶功能、`getpid` 基准及真实用户态／内核事件合流。

当前开发版本为 `1.1.0-dev`。11 月 29 日 17:39 的 `main` 双架构 full / UBSan 均通过，逐项结论见[测试与验收第 6 节](testing.md#6-当前实测结果与固定材料)。本页第 3 节引用同轮基础演示日志，完整验收范围由 full 报告说明。

## 1. 常用运行方式

在仓库根目录执行。需要 Linux x86_64 或 ARM64、Python 3.9+、GNU Make、GCC 或兼容编译器、binutils，以及允许父进程跟踪子进程的 `ptrace` 权限。

```bash
# 查看参数、返回值及 F4–F7 功能输出
python3 scripts/run_demo.py

# 完整验收：功能回归、五轮百万次基准和真实 A3 合流
python3 scripts/run_demo.py --full --require-kernel --require-merge
```

完整验收还需要 perf uprobe 和 tracefs instance 权限；上述严格命令在缺少内核对照或真实合流时返回失败，不将这些项目按已验证处理。

执行结束后，打开终端给出的 `artifacts/demo/<运行时间>/report.md`。每次运行独立保存报告与原始日志；先核对软件版本、源码内容摘要和运行环境，再查看结果。执行器强制重新构建，并记录实际编译参数，避免复用此前的普通或 UBSan 二进制文件。

**下载 GitHub 双架构结果**：首次使用先完成 [GitHub 本地配置与登录](../test/README.md#首次配置-github只需一次)，之后使用常用命令：

```bash
python3 -m test sync --branch main --wait --proxy http://127.0.0.1:7890
```

同步后直接打开 `test/results/report.md`，无需 `git pull`。下载完成会整体替换上一轮 `test/results/`，CI 运行失败的报告也会保存；网络或下载失败则保留原结果。核对运行时间、运行编号和源码内容摘要，不能只凭下载时间判断结果是否对应当前代码。分支与代理端口按实际配置调整。

## 2. 运行范围与结果含义

| 模式 | 命令参数 | 范围 |
| --- | --- | --- |
| quick | 不带模式参数 | 构建、F1–F3 事件演示、F4/F5 生命周期、F6 多探针、F7 线程与信号检查 |
| strict full | `--full --require-kernel --require-merge` | 全部正确性回归、进阶功能、性能基准、内核 uprobe 对照和真实 A3 合流；缺项即失败 |
| full | `--full` | 与完整流程相同，但内核能力或权限不足时允许记录 `SKIP`，不作为完整验收依据 |
| correctness-only | `--correctness-only` | 正确性回归、用户态事件导出和离线合流检查，不包含性能或真实内核采集 |
| UBSan | 配置检测器后使用 `--correctness-only` | 检查执行到的 C 代码是否出现未定义行为，配置见[测试规范](testing.md#53-ubsan-回归) |

`--correctness-only` 不会自行开启 UBSan。UBSan 模式未执行的性能与真实 A3 项目应由同版 full 报告补足；它不能代替汇编、并发或性能检查。

`PASS` 表示本次实际检查通过；`FAIL` 表示构建、功能或阈值检查失败；`SKIP` 表示该项未取得结果。单架构报告的 A1 为 `SKIP`，因为它只能证明本架构的结果；A1 需要联合核对相同源码的 x86_64、ARM64 原生报告和运行环境。

`--rounds` 调整完整模式的采样轮数，`--output` 指定结果父目录，`--help` 查看全部选项。正式基准保留每模式每轮 1,000,000 次调用、默认 5 轮的配置。

## 3. 入口、六参数与返回值

[`probe_demo.c`](../Proj40/probe_demo.c) 在目标子进程 `libprobe_targets.so` 的 `six`、`floating` 函数上安装入口与返回探针。以下摘自 [2026-11-29 17:39 x86_64 原始日志](archive/current/x86_64/full/ci/20261129-173909-754576/02-entry-return.log)：

```text
F2：six 六个整数参数 = [1, 2, 3, 4, 5, 6]，call_id=1
F3：six 返回值（RAX）= 183，call_id=1
入口：floating，call_id=2
F3：floating 返回值（XMM0）= 4.00，call_id=2
事件核验：six=1 入口/1 返回，floating=1 入口/1 返回，丢失=0，返回丢失=0，运行期 ptrace 停止=0
清理：six 原始入口 16 字节校验通过。
清理：floating 原始入口 16 字节校验通过。
清理：会话已分离。
F1–F3 演示：PASS
```

程序还打印 PID、符号地址、探针 ID 和入口字节：x86_64 检查 `JMP rel32`，ARM64 检查直接 `B`，存在入口 BTI 时保留该指令。ARM64 的整数／浮点返回寄存器为 `X0`／`V0`。地址等运行标识以当次输出为准。

六参数检查覆盖 ABI 的整数类寄存器：x86_64 为 `RDI/RSI/RDX/RCX/R8/R9`，ARM64 为 `X0–X5`。`floating(2.5)` 验证浮点返回值 `4.0`，不表示已经采集任意浮点或混合输入参数。

共享库夹具预留入口补丁空间，便于稳定展示 ABI；完整模式另行探测目标进程真实 `libc.so.6` 的 `getpid`。探针触发采用用户态跳转，安装与管理使用 `ptrace`，`getpid` 本身仍执行系统调用。

## 4. 生命周期、并发与进阶功能

| 程序 | 检查内容 | 主报告日志 |
| --- | --- | --- |
| [`probe_lifecycle_validation`](../Proj40/probe_lifecycle_validation.c) | F4/F5：入口恢复、映射回收、开关、在途返回与 seccomp 目标 | `03-lifecycle.log` |
| [`multiprobe_validation`](../Proj40/multiprobe_validation.c) | F6：16 个不同地址探针及同地址入口链 | `04-multiprobe.log` |
| [`thread_signal_validation`](../Proj40/thread_signal_validation.c) | F7：已有／新线程、活跃／阻塞线程和信号交付 | `05-threads.log` |
| [`probe_abi_validation`](../Proj40/probe_abi_validation.c) | 寄存器／标志、返回值、递归、信号和缓冲区边界 | `07-abi.log` |
| [`aslr_pie_validation`](../Proj40/aslr_pie_validation.c) | 8 次独立 exec 中的地址变化、参数／返回及恢复 | `08-aslr.log` |
| [`probe_extensions_validation`](../Proj40/probe_extensions_validation.c) | A2 参数过滤、A3 事件格式、A5 配置更新 | `09-advanced.log` |
| [`callback_validation`](../Proj40/callback_validation.c) | A4 目标进程内回调、现场恢复和 A5 回调配置更新 | `10-callback.log` |
| [`event_stream_demo`](../Proj40/event_stream_demo.c) | 用户态事件导出、TID 和入口／返回配对 | `10-event-stream.log` |

完整流程还检查指令重定位、公共 API／ELF 契约和合流工具。入口字节恢复与会话映射回收分别核验，前者不能单独证明 F4 的资源回收要求。

安装、开关、更新和清理要求应用建立安全点：阻止新增被探测调用，并等待在途调用结束；暂停所有线程不自动满足该条件。A4 回调须短小、可重入并正常返回，A5 验证安全点上的配置更新。具体边界见[适用范围与限制](limitations.md)。

## 5. 性能和真实事件合流

完整流程使用 [`benchmark.py`](../Proj40/benchmark.py) 轮换测量 `baseline`、`inert`、`entry`、`return`、`uprobe` 五种模式，记录执行开销、插入／完整清理时间和事件计数。统计方法及阈值见[量化验收规范](testing.md#3-量化指标与统计口径)，逐架构结果见[当前实测结果](testing.md#6-当前实测结果与固定材料)。

A3 由 [`event_merge_demo.py`](../scripts/event_merge_demo.py) 同时采集真实 libc `getpid` 的 LUDP 入口／返回事件和 ftrace `syscalls:sys_enter_getpid` 事件，使用独立 tracefs instance、固定 CPU 和同机 `CLOCK_MONOTONIC` 时间域。合流报告检查数量、线程、CPU、单调性、入口／返回配对和丢失计数。

查看 `event-merge/` 下的 `ludp.perf`、`kernel.ftrace`、`merged.perf` 和缓冲统计，可对照一次调用的两路事件。对齐误差不是探针执行开销；输出为 perf-script 风格文本，不是 `perf.data`。离线解析检查不能代替真实采集，详细方法见[测试规范](testing.md#4-标准三组对照与事件合流)。

## 6. 文件位置与失败定位

| 位置 | 用途 |
| --- | --- |
| `scripts/run_demo.py`、`Proj40/` | 执行器、演示程序、验证程序及实现源码 |
| `artifacts/demo/<运行时间>/` | 每次本地运行的独立结果目录，Git 忽略 |
| `test/results/` | 最近同步的一轮 GitHub 本地缓存，Git 忽略 |
| [`docs/archive/current/`](archive/README.md) | 随仓库保存、与当前提交对应的固定验证证据 |

每次 full 运行的主要输出：

```text
report.md                   功能、正确性与性能验证结论，链接原始日志
summary.json                版本、环境、构建参数、命令、退出码和源码摘要
01-build.log … 10-*.log      构建、演示及正确性检查输出
11-benchmark.log            性能基准执行日志
12-event-merge.log          A3 真实合流执行日志
benchmark/                  getpid 报告、逐轮样本及原始输出
event-merge/                A3 报告、两路事件、合流结果及缓冲统计
```

从 `report.md` 的失败步骤定位日志，再按 `summary.json` 中记录的命令复现。权限或内核能力错误查看相关基准日志和 `event-merge/summary.json`；严格模式必须补齐实际结果才能通过。若前置正确性检查失败，后续性能或合流被阻止，应先修复前置错误，不将其解释为已通过或权限跳过。

执行器保留失败前已完成的日志；单步骤超时、SIGINT 或 SIGTERM 会终止该步骤进程组并写出失败报告。不得通过删除失败样本或放宽阈值替代问题修复。完整检查范围和原始报告入口分别见[测试规范](testing.md)和[验证报告归档](archive/README.md)。

## 7. 可选成果演示视频

赛事提交页面建议提供 10–30 分钟视频。当前仓库提供可执行 demo 和报告，尚未附视频；录制完成后可上传百度网盘，在 README 和本节添加真实链接、必要的提取码、时长、软件版本和录制环境。

建议按约 20 分钟组织：

| 时间 | 展示内容 |
| --- | --- |
| 0–2 分钟 | 赛题、作品目标、队伍和运行环境 |
| 2–6 分钟 | 基础 demo：入口跳转、六参数、整数／浮点返回和清理 |
| 6–10 分钟 | 生命周期、多探针、并发、过滤、回调和安全点更新 |
| 10–14 分钟 | `getpid` 基准、完整清理计时及真实 A3 两路事件 |
| 14–17 分钟 | 双架构 full／UBSan 报告，解释实际通过与未通过项目 |
| 17–20 分钟 | 复现步骤、日志定位和支持限制 |

区分现场执行与归档展示。仅有 x86_64 环境时，ARM64 部分展示原生报告及其环境记录，不表述为本机运行；完整测试可提前执行并展示日志，无需为缩短视频而减少正式基准轮数。视频帮助理解成果，量化结论仍以原始数据为准。
