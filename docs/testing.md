# 测试与量化验收规范

本规范用于复现 LUDP 的功能、正确性与性能验证，覆盖 Linux x86_64 / System V AMD64 ABI 和 ARM64 / AAPCS64。当前软件版本为 `1.1.0-dev`。11 月 29 日 17:39 的 `main` 原生运行中，两架构完整验证及 UBSan 正确性检查均通过；逐项结果见第 6 节。以下矩阵说明验证范围，结论以实际运行结果为依据。

## 1. 功能与证据矩阵

| 赛题项 | 当前实现与可核验证据 | 验收入口 | 适用范围与边界 |
|---|---|---|---|
| F1 动态库入口探针 | 真实共享库符号安装；入口为 x86_64 `JMP rel32` 或 ARM64 `B imm26`，保留 ARM64 BTI；拒绝不支持入口时原字节不变；基准检查运行期 ptrace 停止数为 0 | [probe_abi_validation.c](../Proj40/probe_abi_validation.c)、[getpid_benchmark.c](../Proj40/getpid_benchmark.c) | 控制阶段使用 ptrace；不支持的入口指令应拒绝安装。`getpid` 原函数自身的系统调用不属于探针 trap 开销 |
| F2 函数参数 | 对比 `args[0..5]` 与六个不同的 64 位实参，含高位数据 | [probe_abi_validation.c](../Proj40/probe_abi_validation.c) | 对应 x86_64 RDI/RSI/RDX/RCX/R8/R9 或 ARM64 X0–X5 的整数类参数；不代表浮点/聚合类型的前六个源语言形参 |
| F3 返回值 | 校验 RAX/RDX/XMM0 或 X0/X1/V0；负整数、指针、128 位整数、浮点、递归和十参数透传；用 `call_id` 配对入口/返回 | [probe_abi_validation.c](../Proj40/probe_abi_validation.c) | 正常返回路径；不支持跨探测帧异常展开、`longjmp`、换栈、线程取消、`noreturn`、CET shadow stack 或 ARM64 GCS/PAC 返回协议 |
| F4 清理 | 四次附加/分离会话（含 seccomp 目标）；逐字节比对入口；检查会话拥有的远程映射消失；257 次槽位复用；在途返回时拒绝分离 | [probe_lifecycle_validation.c](../Proj40/probe_lifecycle_validation.c) | 单探针移除与完整会话分离分开计时；无泄漏结论限于用例核验的映射和生命周期 |
| F5 动态开关 | 开启、关闭、再开启后分别核对事件数和业务返回值；重复开关幂等 | [probe_lifecycle_validation.c](../Proj40/probe_lifecycle_validation.c) | 在应用协调的安全点修改代码；关闭后旧事件仍可被消费，在途返回仍可完成 |
| F6 多探针 | 16 个不同函数地址与第 17 个同地址入口探针共存；逐 ID 核验；另验证 80 项同地址链 | [multiprobe_validation.c](../Proj40/multiprobe_validation.c) | 注册表上限 256；同地址叠加只支持入口模式，返回探针有互斥约束 |
| F7 多线程 | 运行后创建四线程；附加已有四线程；主线程活跃/futex 阻塞；线程退出回收；64 次信号与暂停竞争 | [probe_abi_validation.c](../Proj40/probe_abi_validation.c)、[thread_signal_validation.c](../Proj40/thread_signal_validation.c) | 目标进程可多线程；同一 `ludp_ctx` 使用单控制线程和单事件消费者；全线程暂停不替代应用安全点 |
| A1 多架构 | x86_64、ARM64 后端及对应 ABI/指令用例；需联合核对相同源码的两种原生结果 | [CI 矩阵](../.github/workflows/ci.yml)、[系统设计](architecture.md) | 交叉编译和模拟器仅作开发检查；两种原生 runner 的相同源码内容结果共同构成验收证据 |
| A2 条件探针 | EQ、NE、MASK_EQ、LT、LE、GT、GE 与第六个参数过滤；按预期参数集合核对事件 | [probe_extensions_validation.c](../Proj40/probe_extensions_validation.c) | 单参数、单条件、无符号 64 位比较；不自动解引用字符串或指针 |
| A3 事件格式与合流 | TSC/CNTVCT 换算到 `CLOCK_MONOTONIC`；真实用户态事件与 ftrace getpid 事件合流检查计数、TID、CPU 和时间关系 | [event_merge_demo.py](../scripts/event_merge_demo.py)、[merge_events.py](../scripts/merge_events.py) | 使用独立 tracefs instance 和单 CPU 短会话；真实采集与离线解析检查分开，不覆盖长期漂移及所有 perf/kprobe 格式 |
| A4 目标进程内调用 | 回调上下文、过滤、热更新、非法地址拒绝并保持旧状态、活跃回调 `EBUSY`；主动破坏 GPR/浮点状态后核对业务结果；x86_64 检查 AVX 高半区，ARM64 检查 Q0–Q31 高半区及 FPCR/FPSR | [callback_validation.c](../Proj40/callback_validation.c)、[avx_state_sentinel.S](../Proj40/avx_state_sentinel.S)、[simd_state_aarch64.S](../Proj40/simd_state_aarch64.S) | 回调须短小、非阻塞、正常返回；不保存 AMX/SVE/SME；AVX 子用例受硬件条件限制，ARM64 固定宽度 SIMD 子用例为必测 |
| A5 热更新 | 保持 probe ID；模式/过滤/启停/回调更新；版本号递增与幂等；非法配置不改变旧配置 | [probe_extensions_validation.c](../Proj40/probe_extensions_validation.c)、[callback_validation.c](../Proj40/callback_validation.c) | 应用安全点更新；用例覆盖配置拒绝与状态保持，不等价全部系统调用失败位置的故障注入 |

## 2. 正确性检查

默认 `make check` 运行以下 9 个 C 验证程序及 `probe_demo`、`event_stream_demo --standalone`，任一程序返回非零即停止验收。Python 报告门禁与事件合流工具的离线检查另列于第 5 节；它们不能替代原生 C/汇编执行或真实内核事件采集。

| 程序 | 核心检查 | 可观测判据 |
|---|---|---|
| `instruction_validation` | x86_64 解码/寻址/短分支；ARM64 ADR/ADRP 展开、分支与 literal 重定位、范围边界、截断及不支持编码拒绝 | 对应架构 decoder/relocation 输出 PASS |
| `probe_abi_validation` | F1–F3、ABI 现场、递归、信号处理器重入、缓冲区溢出及恢复、16 轮附加/分离 | 三组模式通过，溢出/恢复和附加/分离检查通过 |
| `probe_lifecycle_validation` | F4/F5、原始入口、映射回收、忙时保护和槽位复用 | 四次会话通过，含禁止 madvise 的目标 |
| `multiprobe_validation` | ≥16 个地址共存、同地址链重建、80 项链完整命中 | `F6 multi-probe: PASS` |
| `probe_extensions_validation` | A2 过滤、A3 格式及时间范围、A5 配置更新；零溢出、零返回记录遗漏 | `A2/A3/A5 advanced suite: PASS`；该项不采集真实 ftrace 数据 |
| `callback_validation` | 回调参数、现场恢复、配置更新、非法地址拒绝和活跃状态保护 | `A4 in-process call suite: PASS` |
| `thread_signal_validation` | 已有线程附加、futex 阻塞、退出清理和信号转发 | 两种线程状态及信号竞争检查均通过 |
| `api_contract_validation` | 公共 API 空指针/非法参数/`errno` 契约；主程序符号解析 | `public API/ELF contract: PASS` |
| `aslr_pie_validation` | 8 次独立 exec，校验 PIE/动态库符号、实参、返回和入口恢复 | 两种映射地址均变化，全部调用通过 |
| `probe_demo` | 动态库入口、六参数、整数与浮点返回的可读演示 | 演示程序退出码为 0，输出对应数值 |
| `event_stream_demo --standalone` | 固定 CPU 的真实 getpid 用户态事件导出，8 次调用 | 16 条入口/返回事件，调用配对、TID、返回值正确且无丢失；不代表已采集内核事件 |

ABI 哨兵按架构选择：[abi_state_sentinel.S](../Proj40/abi_state_sentinel.S) 对比 x86_64 通用寄存器、RFLAGS、x87/SSE 及 red zone；[abi_state_aarch64.S](../Proj40/abi_state_aarch64.S) 对比 ARM64 X0–X30、SP、NZCV、FPCR/FPSR 与 Q0–Q31 共 800 字节快照。十参数函数同时覆盖 ARM64 的 X6/X7 和第 9、10 个栈参数。A4 另验证回调扰动后的向量现场。AVX-512 没有独立的寄存器哨兵回归，不能由 AVX 子用例推导其全部状态已实测。`probe_abi_validation` 中的 `tiny_target` 为负向入口用例：x86_64 使用过短 RET，ARM64 使用不支持的 SVC；拒绝信息应结合套件最终退出码判断。ARM64 普通 RET 本身可搬迁。

`callback_validation` 单独打印 AVX 子项的 PASS/FAIL，CPU/OS 不支持 AVX 时明确打印 SKIP。套件成功不消除该硬件条件下的跳过项。ARM64 分支使用固定宽度 SIMD 验证，必须打印对应 PASS，不能用 AVX 不可用代替 ARM64 的现场恢复检查。本次 x86_64 两组均记录 AVX PASS，ARM64 两组均记录 SIMD PASS。

ASLR/PIE 由 [aslr_pie_validation.c](../Proj40/aslr_pie_validation.c) 验证：8 次独立 `exec`，分别按目标的实际布局解析主程序和动态库符号，并检查两个映射的装载地址确实发生变化；每轮核验参数、返回和入口恢复。当前四个作业均通过 8 轮检查，未覆盖所有 ELF 变体或会话中途 exec 迁移。UBSan 使用 `-fsanitize=undefined -fno-sanitize-recover=all`，本次两架构全部正确性步骤通过，未出现 sanitizer 诊断；它只检查已执行的 C 路径，不覆盖汇编语义或所有并发时序。

## 3. 量化指标与统计口径

基准实现为 [getpid_benchmark.c](../Proj40/getpid_benchmark.c)，汇总与门禁实现为 [benchmark.py](../Proj40/benchmark.py)。标准配置为每种模式 5 轮、每轮 1,000,000 次 `getpid`；每个子进程计时前预热 10,000 次，各轮轮换模式顺序。基准用 `CLOCK_MONOTONIC` 记录整段循环总耗时，计时后读取事件。

| 模式 | 目标进程状态 | 每轮预期事件数 |
|---|---|---:|
| `baseline` | 不附加 tracer | 0 |
| `inert` | 附加 tracer、不安装探针，入口字节保持不变 | 0 |
| `entry` | 用户态入口探针 | 1,000,000 |
| `return` | 用户态入口与返回探针 | 2,000,000 |
| `uprobe` | 内核 uprobe PMU，采样 IP/TID 并读取命中计数 | 命中计数 1,000,000 |

单轮单位成本与成对增量按下式计算：

```text
ns_per_call(mode, round) = total_ns(mode, round) / iterations
overhead(mode, round) = ns_per_call(mode, round) - ns_per_call(baseline, round)
paired_overhead_ns(mode) = median(overhead(mode, round))
```

报告中的增量是“同轮相减后取中位数”，不必等于两个模式中位数之差。`return` 的成本对应一次函数调用包含入口和返回两个事件，不能直接标成单条事件成本。

| 赛题指标 | 当前量化方式 | 判定与解释 |
|---|---|---|
| 单次探针开销 `<1000 ns` | `entry`、`return` 的 `paired_overhead_ns` | 两者分别严格小于 1000；未量化带 A2 过滤、A4 任意回调或大量同地址链的开销 |
| 插入延迟 `<10 ms` | 每次 `ludp_probe_add_ex` 的 `insert_ms` | 所有 `entry`、`return` 样本的最大值严格小于 10；不含 `attach_ms` |
| 清理延迟 `<10 ms` | `cleanup_ms` 从开始 remove 到 detach 完成，含入口恢复校验 | 所有 entry / return 样本完整清理最大值严格小于 10；同时保留 `remove_ms` 与 `detach_ms`，不把会话释放排除在门禁外 |
| 无探针触发时零开销 | `inert` 检查入口字节不变并报告与基线的差值；F5 检查禁用后恢复原字节 | 证明没有探针跳转路径；不能要求含调度噪声的实测差值恰好为 0，也不表示控制进程和已分配内存无资源占用 |
| 运行结果正确 | 返回值累计和、事件数、返回值、入口恢复、退出状态 | 样本 `status=PASS`；用户态模式要求 `drops=0`、`missed=0`、`stops=0` |
| F4 无远程映射残留 | 独立 `probe_lifecycle_validation` 检查会话拥有的地址区间 | 不以移除耗时替代映射检查，也不据此宣称所有错误路径或无限时长运行均无泄漏 |

“性能门禁通过”要求 getpid 入口/入口加返回增量、插入、移除及完整清理同时达标。`cleanup_ms` 是连续测量值，包含 remove、字节恢复校验和 detach，不以两个分段最大值相加代替。attach 和等待应用安全点单独说明。历史验收快照 `LUDP-VAL-20261127-01` 的门禁未包含完整清理，其 PASS 不能替代当前口径；本次两架构均通过完整清理门禁。

事件环默认容量为 `2^22` 条，远程布局为每槽 128 字节事件与 8 字节就绪标记，合计约 544 MiB 虚拟地址空间，另有头部和代码区；按需触页决定实际驻留内存。百万次返回基准计时结束后才消费事件，至少需容纳 2,000,000 条事件。不要沿用短演示的低容量 `LUDP_RING_CAP` 配置，否则应按溢出失败处理。事件区首次触页成本包含在本基准时间中。

当前实现在所有暂停线程均确认未启用 seccomp 时，对至少 2 MiB 的事件环请求 `MADV_HUGEPAGE`，以降低首次触页及最终页表回收成本。内核可忽略或拒绝该建议；事件容量与正确性要求保持不变。`LUDP_HUGEPAGES=0` 可关闭建议，便于在同机复测普通页路径。启用 seccomp 或无法读取策略时跳过建议；独立受控用例禁止 madvise 并核验目标正常退出。基准记录该环境变量和透明大页策略，不能仅凭配置推断实际使用了大页，也不能将不支持大页解释为允许放宽清理阈值。

## 4. 标准三组对照与事件合流

赛题要求的“无探针 / 内核 uprobe / 用户态探针”对应 `baseline`、`uprobe` 与 `entry`；`return` 是额外的入口加返回测量。当前程序已提供三组执行入口，但内核 PMU 设备、内核配置或权限不可用时会记录 `SKIP uprobe: ...`。

普通运行允许内核组跳过，仍可判定用户态路径与基础阈值；只有加上 `--require-kernel` 且取得全部 5 轮内核样本，才完成本基准定义的三组对照。本次两架构各取得 5/5 轮内核样本。内核对照结果采用第 6 节的实际数据，赛题给出的 1500–3000 ns 参考范围不替代实测。

两条采集路径的工作量仍有差异：用户态组保存参数/返回信息并核验全部事件；内核组采样 IP/TID，perf ring 可能溢出，但通过计数器核验命中总数。该对照展示当前实现配置的函数调用成本，不等价相同事件字段、相同输出吞吐和零丢包下的严格比较。正式报告应保留此差异及内核权限环境。

A3 分为三个层次：`probe_extensions_validation` 检查格式与约 ±1 秒的时间范围；`merge_events_validation.py` 使用离线样本检查解析、纳秒整数排序、配对和失败处理；`event_merge_demo.py` 才采集同一目标的真实用户态与 ftrace `sys_enter_getpid` 事件。第三项默认固定单 CPU、调用 100 次，要求 100 条入口、100 条返回和 100 条内核事件，核验 TID、CPU、唯一 call_id、时间单调性及两路无丢失。默认允许内核事件超出对应入口/返回区间最多 100,000 ns，保留实际最大偏差；这不是探针执行开销阈值。

真实合流使用独立 tracefs instance 的 `mono` 时钟，结束后关闭并删除该实例。本次两架构均完成实际采集，原始用户态事件、内核事件、合流结果及内核缓冲统计一并归档。验证覆盖同机同次启动的短会话，不证明长期漂移上界、任意 CPU 迁移或所有 perf/kprobe 采集器兼容。输出是 perf-script 风格文本，不是 `perf.data` 二进制文件。

## 5. 复现命令

环境要求：原生 Linux x86_64 或 ARM64、GCC、GNU make、glibc、Python 3.9 及以上，并允许父进程跟踪其子进程。以下命令从仓库根目录执行。先完成正确性检查，再采集性能；本地验收写入 `artifacts/` 的独立目录；`test/` 功能包将下载的 GitHub 结果写入 `test/results/` 并替换旧一轮，二者用途不同。

### 5.1 构建与正确性回归

```bash
make -C Proj40 clean
make -C Proj40 -j2 CFLAGS='-O2 -g -Wall -Wextra -Werror -fno-strict-aliasing -pthread'
make -C Proj40 check CFLAGS='-O2 -g -Wall -Wextra -Werror -fno-strict-aliasing -pthread'
```

Makefile 用 `$(CC) -dumpmachine` 选择架构。跨架构交叉编译只验证构建，不能直接在 x86_64 上执行 ARM64 产物作为原生验收；切换编译器架构或 sanitizer 配置前需清理产物。单项复核可在 `Proj40/` 中执行上述验证程序。演示使用较小事件环时，应与百万次基准配置分开；正式基准可用 `env -u LUDP_RING_CAP` 恢复默认容量。

需要完整分步日志但不测性能时：

```bash
python3 scripts/run_demo.py --correctness-only
```

该模式运行全部 9 个 C 验证程序、两个演示程序和事件合流工具的离线检查，报告中的性能与真实合流项明确标为 SKIP。快速演示只运行部分功能，不能代替完整正确性回归。

### 5.2 重新生成当前量化报告

```bash
env -u LUDP_RING_CAP python3 Proj40/evaluate.py \
  --rounds 5 --iterations 1000000 --output artifacts/validation
```

`evaluate.py` 使用 `make -B` 强制重建、运行完整 `make check`，再执行基准。`--output` 指定父目录，实际结果位于其 `<运行时间>/` 子目录，终端会打印完整路径；重复运行不会覆盖上一轮结果。构建参数和日志分别保存在 `build-environment.json`、`build.log`，失败结果同样保留。输出包括 `tests.log`、`benchmark.log`、`benchmark.json` 和 `benchmark.md`。`benchmark.json` 保留环境、每轮样本、跳过原因、成对增量、完整清理最大值和分项 `checks`；`kernel_comparison_complete` 表示内核对照样本完整，`passed` 表示当前运行配置的全部门禁通过。Markdown 用于阅读，日志用于复核原始输出。基准异常结束时应先阅读日志，不能将缺失样本视作 0。

具备内核 uprobe 条件的正式三组验收：

```bash
env -u LUDP_RING_CAP python3 Proj40/evaluate.py \
  --rounds 5 --iterations 1000000 --require-kernel \
  --output artifacts/submission
```

`--require-kernel` 在内核样本缺失时返回失败。不要为了得到绿色结论而删除该参数；缺失实测数据即验收未完成，应在具备条件的 Linux 验收机完成相同严格流程。

### 5.3 UBSan 回归

```bash
UBSAN_OPTIONS=print_stacktrace=1:halt_on_error=1 \
CFLAGS='-O1 -g -Wall -Wextra -Werror -fno-strict-aliasing -fno-omit-frame-pointer -fsanitize=undefined -fno-sanitize-recover=all -pthread' \
LDFLAGS='-pthread -fsanitize=undefined -fno-sanitize-recover=all' \
python3 scripts/run_demo.py --correctness-only
```

`run_demo.py`、`evaluate.py` 和 `auto_tune.py` 都强制重新构建并保留实际编译参数，避免复用旧 UBSan 产物。性能测量前应清除自行导出的 sanitizer 编译参数，或显式使用正常优化参数；强制重建不会擅自忽略用户的 `CFLAGS`。直接手工执行 Makefile 时，切换编译器或编译参数仍需先清理。

### 5.4 版本对照与本机调优

```bash
env -u LUDP_RING_CAP python3 Proj40/evaluate.py \
  --rounds 5 --iterations 1000000 --output artifacts/comparison \
  --baseline-json /path/to/previous/benchmark.json

env -u LUDP_RING_CAP python3 Proj40/auto_tune.py \
  --rounds 5 --iterations 1000000 --output artifacts/tuning
```

版本比较要求源码、机器、编译选项、负载和环境可追溯。`auto_tune.py` 比较 `LUDP_BULK_IO=0/1` 的远程内存复制路径（ARM64 的代码写入始终经指令缓存同步路径），以通过正确性和阈值的候选中返回探针插入中位数作为选择依据；差距小于 0.2 ms 时优先批量复制路径。该参数影响控制侧复制，不改变探针命中汇编路径。推荐值仅适用于当次环境；`--apply` 可写入本地配置文件，使用前应保留测量依据。

版本对照在本次时间目录输出 `version_comparison.md`；复制路径调优在独立时间目录输出 `memory_io_tuning.md` 和 `memory_io_tuning.json`，并保留 `bulk-0/`、`bulk-1/` 两组正确性日志和原始基准。每条候选路径分别通过正确性检查后才参与性能选择；不再使用退出时删除的临时目录保存唯一原始证据。旧版基准缺少 `cleanup_ms` 时显示未测，不能按零耗时或新版完整清理通过处理。

### 5.5 报告门禁与 A3 专项验证

以下工具验证不访问 GitHub，也不需要内核追踪权限：

```bash
python3 Proj40/benchmark_validation.py
python3 scripts/merge_events_validation.py
python3 Proj40/evaluation_validation.py
python3 scripts/source_identity_validation.py
```

四项分别检查性能门禁与样本、事件解析与合流、评测重建与失败证据、无 Git 历史源码包的版本读取与内容核验。真实 A3 采集需内核暴露 tracefs instance、`mono` 时钟和 `syscalls:sys_enter_getpid`，并具备相应访问权限：

```bash
python3 scripts/event_merge_demo.py --require-kernel
```

该命令读取真实采集数据，自动生成独立结果目录；权限或设施缺失时失败并记录原因。GitHub full 作业已准备权限和 tracefs，统一执行 `run_demo.py --full --require-kernel --require-merge`，同时要求三组性能对照和 A3 实测；本地无需为了离线检查修改系统追踪策略。

## 6. 当前实测结果与固定材料

### 6.1 原生运行结果

2026 年 11 月 29 日的原生运行 [`46248446168 / attempt 1`](https://github.com/qingyaozhuozhang/CaoZuoXiTong/actions/runs/46248446168) 测试 `1.1.0-dev`，于 17:39:39 完成，20:06:02 下载并固化（UTC+8）。被测提交为 `main@b3eb800f6008a616c3b1c66cb9bc3ff93fe2649c`；四作业的 42 个源码文件、源码摘要 `1faff5389e78f65eea2877dbe6382fd0af3fc82c70302e1361b5bc533ffd2815` 一致，构建前后未变化。原始日志与报告见 [报告归档](archive/README.md)。

| 作业 | PASS | FAIL | SKIP | 判定 |
| --- | ---: | ---: | ---: | --- |
| x86_64 / full | 20 | 0 | 0 | 完整流程通过 |
| x86_64 / UBSan | 17 | 0 | 3 | 正确性通过；性能与内核采集由 full 覆盖 |
| ARM64 / full | 20 | 0 | 0 | 完整流程通过 |
| ARM64 / UBSan | 17 | 0 | 3 | 正确性通过；性能与内核采集由 full 覆盖 |

两个 full 作业均执行全部步骤，包含真实内核 uprobe 对照、A3 合流及性能门禁，无权限跳过。UBSan 的三项 SKIP 是正确性模式按设计不重复执行性能基准、内核对照和真实合流，由同源码的 full 作业提供这些结果。单架构报告中的 A1 单独标为 SKIP，表示需要跨架构汇总；本次两套同源码原生结果联合支持 A1 通过结论。

| 功能 | x86_64 本次结果 | ARM64 本次结果 | 审查处理 |
| --- | --- | --- | --- |
| F1 动态库入口 | 通过 | 通过 | 保留实现；重定位拒绝边界回归通过 |
| F2 六参数 | 通过 | 通过 | 保留整数类 ABI 参数范围 |
| F3 返回值 | 通过 | 通过 | 正常返回、递归、ABI 哨兵通过 |
| F4 清理 | 通过 | 通过 | 字节恢复、映射回收、槽位复用及完整清理延迟通过 |
| F5 动态开关 | 通过 | 通过 | 保留安全点约束 |
| F6 多探针 | 通过 | 通过 | 16 地址、80 项同址链、重叠拒绝通过 |
| F7 多线程 | 通过 | 通过 | 线程、信号和暂停竞争回归通过 |
| A1 双架构 | 联合通过 | 联合通过 | 相同源码的两套原生 full / UBSan 共同确认 |
| A2 条件过滤 | 通过 | 通过 | 保留实现 |
| A3 真实合流 | 通过 | 通过 | 实际采集两路事件，核验计数、时间及配对 |
| A4 目标回调 | 通过 | 通过 | 非法地址拒绝、状态保持、回调与 AVX / SIMD 恢复通过 |
| A5 热更新 | 通过 | 通过 | 模式、过滤、回调更新及活跃回调保护通过 |

以上结论限于第 1 节声明的支持范围和实际用例；本轮未发现需要继续修复的失败项。

### 6.2 ARM64 回调用例修复与当前复测

上一轮 `callback_validation` 将地址 `1` 作为“非可执行地址”，固定要求 `EACCES`。ARM64 的 4 字节对齐检查应先返回 `EINVAL`，导致错误断言。修复分别使用受控的非可执行映射和未对齐回调地址核验两类错误，并检查拒绝后原配置不变；核心对齐保护保持不变。

当前 ARM64 [full 回调日志](archive/current/arm64/full/ci/20261129-173910-701645/10-callback.log) 与 [UBSan 回调日志](archive/current/arm64/ubsan/ci/20261129-173910-027446/10-callback.log) 均包含：

```text
A4 non-executable callback rejection: PASS (errno=13, configuration unchanged)
A4 unaligned callback rejection: PASS (errno=22, configuration unchanged)
A4 ARM64 SIMD register preservation: PASS
A4 in-process call suite: PASS
```

回调更新、忙时保护及 SIMD 子项均执行通过，性能基准和真实合流也已完成。修复前材料仅收纳在[历史运行目录](archive/history/README.md)，不作为当前评审入口或当前成绩依据。

### 6.3 本次双架构量化结果

每种模式 5 轮，每轮 1,000,000 次 `getpid`。增量按同轮相减再取中位数，延迟取所有对应样本最大值：

| 指标 | x86_64 | ARM64 | 判定 |
| --- | ---: | ---: | --- |
| 无探针成本 | 213.739 ns/调用 | 199.002 ns/调用 | 基线 |
| 仅附加增量 | 0.456 ns/调用 | 0.165 ns/调用 | 入口无补丁，差值含测量噪声 |
| 入口探针增量 | 32.595 ns/调用 | 45.584 ns/调用 | 均 <1000 ns，通过 |
| 入口加返回增量 | 68.438 ns/调用 | 112.505 ns/调用 | 均 <1000 ns，通过 |
| 内核 uprobe 增量 | 2787.915 ns/调用 | 359.621 ns/调用 | 各 5/5 轮真实对照 |
| 最大插入延迟 | 2.920 ms | 2.110 ms | 均 <10 ms，通过 |
| 最大移除延迟 | 0.703 ms | 0.722 ms | 均 <10 ms，通过 |
| 最大完整清理延迟 | 2.413 ms | 1.699 ms | 均 <10 ms，通过 |

每架构的 25 个基准样本均通过；用户态模式无事件丢失、返回遗漏或运行期 ptrace 停止。性能原始报告：[x86_64](archive/current/x86_64/full/ci/20261129-173909-754576/benchmark/benchmark.md)、[ARM64](archive/current/arm64/full/ci/20261129-173910-701645/benchmark/benchmark.md)。

两架构的 A3 各实际核验 100 次调用、200 条用户态事件和 100 条内核事件；计数、TID、CPU、配对、单调性及无丢失检查通过。内核时间戳超出入口/返回区间的最大距离为 x86_64 **110 ns**、ARM64 **4103 ns**，均低于 100,000 ns 容差。此值是跨来源对齐指标，不是探针开销。原始合流报告：[x86_64](archive/current/x86_64/full/ci/20261129-173909-754576/event-merge/report.md)、[ARM64](archive/current/arm64/full/ci/20261129-173910-701645/event-merge/report.md)。

不同机器、不同运行的数据不用于直接计算代码优化比例；上述每轮平均值也不代表单次最大值或 P99。仅附加模式的负增量属于测量波动，不表示负开销或加速收益。

正式证据应成组保存软件版本、源码清单、构建命令、机器与内核、CPU/亲和性、轮数、原始样本、日志和所有未完成项。`docs/archive/current/` 固定保存与当前提交对应的正式证据；`docs/archive/history/` 只保留旧轮次；新本地结果存入 `artifacts/`，下载缓存存入 `test/results/`。

## 7. GitHub 原生双架构回归与最新结果

工作流 [.github/workflows/ci.yml](../.github/workflows/ci.yml) 在 push、pull request 和手工触发时运行四个独立作业：

| 架构 | Runner | full | ubsan |
| --- | --- | --- | --- |
| x86_64 | `ubuntu-24.04` | 全部正确性、演示、5 轮百万次基准及真实 A3 合流 | 全部正确性与演示，不测性能及真实合流 |
| ARM64 | `ubuntu-24.04-arm` | 全部正确性、演示、5 轮百万次基准及真实 A3 合流 | 全部正确性与演示，不测性能及真实合流 |

ARM64 标签对应原生 ARM64 虚拟机，工作流另外检查 `uname -m`，避免将交叉编译误记为原生运行。标签说明见 [GitHub 官方 runner 参考](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)。`fail-fast: false` 保留另一架构的诊断机会；每个作业无论成功与否均上传已有环境记录、分步报告和日志。只有两架构的相关用例均通过，才能对该提交作出对应的 A1 验收结论。

GitHub 登录配置、代理、常用同步命令和失败恢复统一见 [test 功能包说明](../test/README.md)。同步只替换 `test/results/`，下载完成后直接读取其中的 `report.md`，无需 `git pull`。

判断是否为新结果，应核对 `latest.json` 的运行编号、完成时间和报告中的源码内容；下载时间变化不等于测试重新执行。四作业应对应相同源码，不能以本机当前版本号补写旧报告，也不能混用不同轮次的结果。

共享 runner 适合功能回归和明显性能退化定位，调度与频率变化可能影响最大延迟；指定验收机上的指标应在该机器复测。CI full 使用 `--require-kernel --require-merge`，同时要求真实内核对照和 A3 合流；两项缺失都会失败。权限通过临时 runner 的 sudo 执行获取，不要求修改开发机全局策略。Actions 产物有保留期限，正式提交应保留与被测版本一致的固定材料。

## 8. 报告名称与阅读顺序

报告按内容命名，路径保持稳定，便于同步和自动处理：

| 路径 | 报告标题 | 内容 |
|---|---|---|
| `docs/archive/current/report.md` | LUDP 双架构 CI 验证汇总报告 | 随仓库交付的当前正式证据入口 |
| `test/results/report.md` | LUDP 双架构 CI 验证汇总报告 | 相同源码内容四个作业状态和报告入口 |
| `ci/<时间>/report.md` | LUDP 功能、正确性与性能验证报告 | F1–F7、A1–A5 覆盖表、执行日志、性能及合流结果 |
| `benchmark/benchmark.md` | getpid 探针性能基准报告 | 五种模式的耗时、完整清理、计数和量化门禁 |
| `event-merge/report.md` | A3 用户态与内核事件合流验证报告 | 真实采集配置、时间关系、合流文件与通过条件 |
| `version_comparison.md` | getpid 探针性能版本对照报告 | 可选的跨版本指标对照，明确旧报告缺失项 |
| `memory_io_tuning.md` | 远程内存复制路径调优报告 | 可选的本机复制策略对比与配置建议 |

单架构报告的 A1 标记为需跨架构汇总，不能由单机结果判定多架构完成。性能基准只度量 getpid 工作负载，不代表所有进阶功能组合的性能。当前固定材料只引用最新 `main` 运行；旧轮次保持原始内容并统一收纳在历史目录，避免与当前结论混用。
