# 功能演示与结果复现

演示程序自行创建受控目标进程，展示入口跳转、六参数与返回值采集、生命周期和并发检查。完整流程另含 ABI、ASLR/PIE、进阶功能、`getpid` 基准及真实用户态／内核事件合流。

[双架构复测与报告下载](testing.md#双架构复测与报告下载) · [赛题验收总报告](archive/current/report.md)

## 1. 常用运行方式

### 1.1 安装运行环境

项目支持 Linux x86_64 和 ARM64，构建需要 GCC、GNU make、glibc 开发文件和 binutils。以 Ubuntu 22.04 或 24.04 为例，两种架构使用相同的安装命令。

```bash
sudo apt update
sudo apt install -y git build-essential python3 binutils libubsan1
```

`build-essential` 提供编译所需的工具和开发文件，`libubsan1` 用于未定义行为检测（UBSan）。本地脚本仅依赖 Python 3.9+ 标准库，无需创建虚拟环境或执行 `pip install`。仅通过 [GitHub Actions 在线复测](testing.md#双架构复测与报告下载)时需要 GitHub CLI。

### 1.2 获取源码并检查环境

首次从赛事 GitLab 获取源码时执行以下命令。已克隆仓库或解压源码包的用户可直接进入包含 `Proj40/` 和 `scripts/` 的项目根目录。

```bash
git clone https://gitlab.eduxiji.net/T2026107559913262/project3328627-426505.git proj40
cd proj40
```

在项目根目录检查主机架构、编译器目标和 Python 版本。

```bash
uname -m
cc -dumpmachine
python3 --version
```

原生构建时，主机架构和编译器目标应对应同一架构。例如，ARM64 主机通常显示 `aarch64` 和 `aarch64-linux-gnu`。演示脚本会自动重新编译，无需手动执行 `make`。

同为 ARM64 的设备可能采用不同的 Linux 内核配置。基础演示和用户态正确性检查均不依赖以下两项功能。

| 内核配置 | 对演示与验收的影响 |
| --- | --- |
| `CONFIG_UPROBE_EVENTS` | 内核 uprobe 性能对照需要 perf 提供 uprobe 事件源。严格验收前可执行 `cat /sys/bus/event_source/devices/uprobe/type` 检查事件源编号。若内核未提供该接口，`sudo` 无法补齐，应在支持该接口的环境中完成对照。 |
| `CONFIG_TRANSPARENT_HUGEPAGE` | 透明大页可用于优化事件缓冲区的内存访问与回收。未启用时使用普通页，完整清理延迟仍须小于 10 ms。 |

### 1.3 运行演示

运行环境须允许父进程通过 `ptrace` 跟踪子进程。首次运行建议先执行基础演示，确认 F1–F7 通过后，再按需选择完整演示或严格验收。

基础演示和完整演示可由普通用户运行。严格验收需要 perf 的 uprobe 采集权限和 tracefs 实例创建权限。若账号已具备两项权限，可省略下方的 `sudo`。

```bash
# 基础演示：自动构建，展示 F1–F3，并验证 F4–F7
python3 scripts/run_demo.py

# 完整演示：正确性、进阶功能、五轮百万次 getpid 基准，允许跳过不可用的内核采集
python3 scripts/run_demo.py --full

# 严格验收：必须取得五轮内核 uprobe 对照数据并完成 A3 真实合流
sudo python3 scripts/run_demo.py --full --require-kernel --require-merge
```

仅在已获授权的测试环境中对可信源码使用 `sudo`。该命令以管理员身份重新构建项目并执行测试。建议使用独立副本，避免普通用户后续无法覆盖由 root 创建的文件。

严格验收还要求内核支持 uprobe、已挂载 tracefs 且提供 `syscalls:sys_enter_getpid` 事件。缺少任一必测结果时，即使用户态性能达标，整体验收仍为 `FAIL`。

### 1.4 查看本次报告

打开终端末尾显示的 `artifacts/demo/<运行时间>/report.md`，逐项查看结果。普通完整演示即使显示 `PASS`，仍可能有内核采集项标记为 `SKIP`。单机严格验收要求 17 项全部通过，包括五轮内核 uprobe 对照和 A3 真实合流。环境、编译选项和源码摘要保存在同目录的 `summary.json` 中。

单机运行只验证当前架构。验证 A1 时，按[双机复测步骤](testing.md#在两台原生-linux-主机上复测)在两种架构上分别采样并合并结果。若只需核对随附报告，可执行 `python3 scripts/reproduce.py replay` 离线重算已有数据。该操作要求归档与源码匹配，不会重新采样。

## 2. 运行范围与结果含义

| 模式 | 命令参数 | 范围 |
| --- | --- | --- |
| quick | 不带模式参数 | 构建、F1–F3 事件演示、F4/F5 生命周期、F6 多探针、F7 线程与信号检查 |
| strict full | `--full --require-kernel --require-merge` | 全部正确性回归、进阶功能、性能基准、内核 uprobe 对照和真实 A3 合流；缺项即失败 |
| full | `--full` | 与完整流程相同，但内核能力或权限不足时允许记录 `SKIP`，不作为完整验收依据 |
| correctness-only | `--correctness-only` | 正确性回归和用户态事件导出，不包含性能或真实内核采集 |
| UBSan | 配置检测器后使用 `--correctness-only` | 检查执行到的 C 代码是否出现未定义行为，配置见[测试规范](testing.md#53-ubsan-回归) |

`--correctness-only` 指定检查范围，UBSan 由编译和链接选项启用。双架构流程分别构建普通版本和 UBSan 版本。性能基准、内核对照与真实事件合流在严格模式执行。

`PASS` 表示实际执行的检查通过，`FAIL` 表示检查失败，`SKIP` 表示该项未执行或未取得结果。单机报告仅列本模式的检查项。A1 在双架构总报告中联合判定。

`--rounds` 调整完整模式的采样轮数，`--output` 指定结果父目录，`--help` 查看全部选项。正式基准保留每模式每轮 1,000,000 次调用、默认 5 轮的配置。

## 3. 入口、六参数与返回值

演示程序在自行启动的目标子进程中对 `libprobe_targets.so` 的 `six` 和 `floating` 进行探测。以下摘自 x86_64 严格模式的 `02-entry-return.log`。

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

六参数检查覆盖 ABI 的整数类寄存器：x86_64 为 `RDI/RSI/RDX/RCX/R8/R9`，ARM64 为 `X0–X5`。`floating(2.5)` 用例核对浮点返回值 `4.0`，验证范围不含浮点和混合输入参数的通用解码。

演示共享库预留函数入口补丁空间，用于验证 ABI 参数与返回值。完整模式另行探测目标进程中 `libc.so.6` 的 `getpid` 函数。探针触发采用用户态跳转，安装与管理使用 `ptrace`，`getpid` 本身仍执行系统调用。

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

完整流程还检查指令重定位、公共 API、ELF 符号解析和事件合流。F4 同时核验入口字节恢复与会话映射回收。

安装、启停、更新和清理前，应用须阻止新增被探测调用，等待在途调用结束并建立安全点。仅暂停线程不足以满足这些条件。A4 回调须短小、可重入并正常返回。A5 用例验证安全点上的配置更新。具体条件见[适用范围与限制](limitations.md)。

## 5. 性能和真实事件合流

完整流程使用 [`benchmark.py`](../Proj40/benchmark.py) 轮换测量 `baseline`、`inert`、`entry`、`return`、`uprobe` 五种模式，记录执行开销、插入／完整清理时间和事件计数。统计方法及阈值见[量化验收规范](testing.md#3-量化指标与统计口径)，逐架构结果见[归档实测结果](testing.md#6-双架构归档结果)。

A3 由 [`event_merge_demo.py`](../scripts/event_merge_demo.py) 同时采集真实 libc `getpid` 的 LUDP 入口／返回事件和 ftrace `syscalls:sys_enter_getpid` 事件，使用独立 tracefs instance、固定 CPU 和同机 `CLOCK_MONOTONIC` 时间域。采集脚本检查数量、线程、CPU、单调性、入口／返回配对和丢失计数。

`event-merge/` 目录保存用户态事件 `ludp.perf`、内核事件 `kernel.ftrace`、合流文本 `merged.perf` 及内核缓冲区统计。合流结果采用 perf-script 风格文本。事件对齐偏差反映两路时间戳的对应关系，探针执行开销由独立基准测量。复核方法见[测试规范](testing.md#4-标准三组对照与事件合流)。

## 6. 文件位置与失败定位

| 位置 | 用途 |
| --- | --- |
| `scripts/run_demo.py`、`Proj40/` | 执行器、演示程序、验证程序及实现源码 |
| `artifacts/demo/<运行时间>/` | 每次本地运行的独立结果目录，Git 忽略 |
| [赛题验收总报告](archive/current/report.md) | 随源码交付的报告、原始样本及被测源码摘要 |

单机完整演示在本次运行目录中生成以下文件。双架构复测只在结果包根目录生成一份 `report.md`，各架构的 `full/` 和 `ubsan/` 目录仅保存对应模式的原始记录。

```text
report.md                   功能、正确性与性能验证结论，链接原始日志
summary.json                版本、环境、构建参数、命令、退出码和源码摘要
01-build.log … 10-*.log      构建、演示及正确性检查输出
11-benchmark.log            性能基准执行日志
12-event-merge.log          A3 真实合流执行日志
benchmark/                  getpid 逐轮样本及原始输出
event-merge/                两路事件、合流结果、采集摘要及缓冲统计
```

发生失败时，先通过 `report.md` 定位异常步骤，再依据 `summary.json` 记录的命令复现。内核权限与设施错误记录在基准日志及 `event-merge/summary.json` 中。若前置正确性检查失败，后续性能与事件合流检查不执行，严格验收判定为失败。

执行器保留已完成步骤的日志。单步骤超时、SIGINT 或 SIGTERM 会终止该步骤的进程组并生成失败报告。完整的判定条件和实测结果见 [测试与量化验收](testing.md)。
