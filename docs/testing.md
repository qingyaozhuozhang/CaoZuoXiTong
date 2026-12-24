# 测试与量化验收规范

## 双架构复测与报告下载

在项目根目录运行以下命令，即可获取当前源码在 Linux x86_64 和 ARM64 上的验收报告。GitLab、GitHub 仓库和解压后的源码包均可使用。

**首次使用**　安装 Python 3.9+、Git 和 [GitHub CLI](https://cli.github.com/)，登录有权访问测试仓库的账号。

```bash
gh auth login --hostname github.com --web
```

**日常复测**　[复测脚本](../test/github_report.py)优先复用相同源码快照的结果。快照有变化时，脚本会将清单内的文件上传到 GitHub 测试分支，**包括尚未提交的修改**。

```bash
python3 test/github_report.py
```

如需本机 HTTP 代理，改用以下命令，端口按实际配置填写。

```bash
python3 test/github_report.py --proxy http://127.0.0.1:7890
```

**查看结果**　命令完成后直接打开[赛题验收总报告](archive/current/report.md)，无需 `git pull`。脚本同步更新随仓库提交的 `docs/archive/current/` 和 Git 忽略的 `test/results/`，每处只保留最新一轮。归档变更由项目维护者提交。

[离线复核](#6-双架构归档结果)使用 `python3 scripts/reproduce.py replay` 校验归档与源码的一致性，在本地重算既有数据，无需上传源码或重新采样。

### 上传范围与可选参数

默认测试仓库为 [qingyaozhuozhang/CaoZuoXiTong](https://github.com/qingyaozhuozhang/CaoZuoXiTong)，专用分支为 `ludp-validation`。该分支保留历次测试快照，公开仓库的快照也会公开。首次上传需要仓库启用 Actions，账号具有写入分支和更新工作流的权限。

脚本在临时目录中创建独立 Git 仓库，仅复制 `VERSION`、`LICENSE`、构建文件、实现源码、验证程序、评测脚本及 [CI 工作流](../.github/workflows/ci.yml)。项目历史、文档、下载结果、构建产物和本机配置均不上传。当前项目的分支、暂存区和远程地址保持不变。

| 使用场景 | 命令 |
| --- | --- |
| 本地查看实际文件清单，不联网 | `python3 test/github_report.py --dry-run` |
| 只允许获取相同快照的结果，不提交代码 | `python3 test/github_report.py --download-only` |
| 重新测量同一版本或重新生成过期产物 | `python3 test/github_report.py --fresh` |
| 指定具有写入权限的 GitHub 仓库 | `python3 test/github_report.py --repo OWNER/REPO` |

只读账号仅可下载与工作区文件清单及内容完全匹配的快照结果。默认等待 2,700 秒，可用 `--timeout` 调整。超时后重新执行同一命令即可继续查询。网络或授权失败时，先检查 `gh auth status` 和本机代理。

### 运行流程与结果判定

| 阶段 | 执行环境 | 核验内容 |
| --- | --- | --- |
| 快照 | 当前工作区的临时副本 | 对照上传清单和摘要，复用相同文件树，或向测试分支追加一次提交 |
| `native` | `ubuntu-24.04`、`ubuntu-24.04-arm` | 两种原生架构检出同一测试提交，各自运行严格 full 和 UBSan |
| `report` | GitHub 托管 Linux | 核对提交、运行编号、执行次数、构建前后源码、日志与配置，重算性能和事件合流指标 |
| 下载与归档 | 工作区 | 按本次提交和运行编号下载 `ludp-report-<运行编号>-<执行次数>`，校验后同步替换两份结果 |

严格模式（`full`）执行五轮百万次基准，并要求取得内核 uprobe 对照数据和真实 ftrace 合流记录。工作流仅在临时托管运行器上为该模式申请所需权限。UBSan 以普通用户身份执行正确性检查。两种配置分别在独立副本中构建。源码摘要覆盖 `VERSION`、`Proj40/Makefile`、C/汇编源码、头文件和评测脚本，不含平台元数据。测试提交标识仅用于查找本轮运行。

退出码 `0` 表示完整验证通过，`1` 表示已获取本轮失败报告，`2` 表示同步未完成。通过来源及完整性校验的失败报告也会更新归档，以便定位本轮问题。产物缺失、下载异常、校验不符或等待期间源码变化时保留原有报告。失败证据可在 [Actions](https://github.com/qingyaozhuozhang/CaoZuoXiTong/actions/workflows/ci.yml) 对应运行的 **Artifacts** 查阅。工作流配置的保留期为 14 天。

### 在两台原生 Linux 主机上复测

在 Linux x86_64 和 ARM64 主机上使用同一份源码，按[演示指南](demo.md#1-常用运行方式)安装依赖。每台主机在项目根目录执行一次 `run`，依次完成 17 项严格验收和 14 项 UBSan 正确性检查。此流程无需 GitHub 账号。

**已有内核采集权限时**，以普通用户身份执行以下命令。

```bash
python3 scripts/reproduce.py run
```

**缺少 perf 的 uprobe 采集权限或 tracefs 实例创建权限时**，可在已获授权的测试环境中对可信源码改用以下命令。先以普通用户创建结果父目录，便于后续合并报告。

```bash
mkdir -p artifacts/reproduction
sudo python3 scripts/reproduce.py run
```

本地使用 `sudo` 会以管理员身份执行严格验收和 UBSan 两轮测试。`--sudo-full` 仅供 GitHub 托管运行器使用。若内核缺少 uprobe 支持或未挂载 tracefs，提升权限后仍可能无法完成验收。

**合并双架构结果**

两台主机均通过后，将终端显示的两个完整结果目录复制到同一台机器，保留各自的 `run.json` 和 `SHA256SUMS`。以下示例将结果分别放在 `/tmp/ludp/x86_64` 和 `/tmp/ludp/arm64`，在同版本源码根目录以普通用户身份执行。

```bash
python3 scripts/reproduce.py merge /tmp/ludp/x86_64 /tmp/ludp/arm64
```

新报告位于 `artifacts/reproduction/combined-<时间>/`。内核条件不足时严格验证失败。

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
| A1 多架构 | x86_64、ARM64 后端及对应 ABI/指令用例；需联合核对相同源码的两种原生结果 | [原生复测工作流](../.github/workflows/ci.yml)、[系统设计](architecture.md) | 交叉编译和模拟器仅作开发检查；两种原生架构须使用同一份源码完成验收 |
| A2 条件探针 | EQ、NE、MASK_EQ、LT、LE、GT、GE 与第六个参数过滤；按预期参数集合核对事件 | [probe_extensions_validation.c](../Proj40/probe_extensions_validation.c) | 单参数、单条件、无符号 64 位比较；不自动解引用字符串或指针 |
| A3 事件格式与合流 | TSC/CNTVCT 换算到 `CLOCK_MONOTONIC`；真实用户态事件与 ftrace getpid 事件合流检查计数、TID、CPU 和时间关系 | [event_merge_demo.py](../scripts/event_merge_demo.py)、[merge_events.py](../scripts/merge_events.py) | 使用独立 tracefs instance 和单 CPU 短会话；离线复核使用同一轮真实事件，不覆盖长期漂移及所有 perf/kprobe 格式 |
| A4 目标进程内调用 | 回调上下文、过滤、热更新、非法地址拒绝并保持旧状态、活跃回调 `EBUSY`；主动破坏 GPR/浮点状态后核对业务结果；x86_64 检查 AVX 高半区，ARM64 检查 Q0–Q31 高半区及 FPCR/FPSR | [callback_validation.c](../Proj40/callback_validation.c)、[avx_state_sentinel.S](../Proj40/avx_state_sentinel.S)、[simd_state_aarch64.S](../Proj40/simd_state_aarch64.S) | 回调须短小、非阻塞、正常返回；不保存 AMX/SVE/SME；AVX 子用例受硬件条件限制，ARM64 固定宽度 SIMD 子用例为必测 |
| A5 热更新 | 保持 probe ID；模式/过滤/启停/回调更新；版本号递增与幂等；非法配置不改变旧配置 | [probe_extensions_validation.c](../Proj40/probe_extensions_validation.c)、[callback_validation.c](../Proj40/callback_validation.c) | 应用安全点更新；用例覆盖配置拒绝与状态保持，未覆盖所有系统调用失败位置的故障注入 |

## 2. 正确性检查

默认 `make check` 运行以下 9 个 C 验证程序及 `probe_demo`、`event_stream_demo --standalone`，任一程序返回非零即停止验收。第 5.5 节说明真实内核事件采集，归档复核见第 6 节。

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
| `probe_demo` | 展示动态库入口、六参数及整数与浮点返回值 | 演示程序退出码为 0，输出对应数值 |
| `event_stream_demo --standalone` | 固定 CPU 的真实 getpid 用户态事件导出，8 次调用 | 16 条入口/返回事件，调用配对、TID、返回值正确且无丢失；不代表已采集内核事件 |

ABI 哨兵按架构选择：[abi_state_sentinel.S](../Proj40/abi_state_sentinel.S) 对比 x86_64 通用寄存器、RFLAGS、x87/SSE 及 red zone；[abi_state_aarch64.S](../Proj40/abi_state_aarch64.S) 对比 ARM64 X0–X30、SP、NZCV、FPCR/FPSR 与 Q0–Q31 共 800 字节快照。十参数函数同时覆盖 ARM64 的 X6/X7 和第 9、10 个栈参数。A4 另验证回调扰动后的向量现场。AVX-512 没有独立的寄存器哨兵回归，不能由 AVX 子用例推导其全部状态已实测。`probe_abi_validation` 中的 `tiny_target` 为负向入口用例：x86_64 使用过短 RET，ARM64 使用不支持的 SVC；拒绝信息应结合套件最终退出码判断。ARM64 普通 RET 本身可搬迁。

`callback_validation` 分架构验证向量寄存器恢复。x86_64 在 CPU 和操作系统支持 AVX 时执行专项检查，否则该子项标记为 `SKIP`，不计入 AVX 覆盖范围。ARM64 的固定宽度 SIMD 检查为必测项。各配置的执行结果见 `10-callback.log`。

ASLR/PIE 由 [aslr_pie_validation.c](../Proj40/aslr_pie_validation.c) 验证：8 次独立 `exec`，分别按目标的实际布局解析主程序和动态库符号，并检查两个映射的装载地址确实发生变化；每轮核验参数、返回和入口恢复。该用例不覆盖所有 ELF 变体或会话中途 exec 迁移。UBSan 使用 `-fsanitize=undefined -fno-sanitize-recover=all`，只检查已执行的 C 路径，不覆盖汇编语义或所有并发时序。

## 3. 量化指标与统计口径

[getpid_benchmark.c](../Proj40/getpid_benchmark.c) 采集基准样本，[benchmark.py](../Proj40/benchmark.py) 计算统计量并核对验收阈值。标准配置为每种模式 5 轮、每轮 1,000,000 次 `getpid`；每个子进程计时前预热 10,000 次，各轮轮换模式顺序。基准用 `CLOCK_MONOTONIC` 记录整段循环总耗时，计时后读取事件。

| 模式 | 目标进程状态 | 每轮预期事件数 |
|---|---|---:|
| `baseline` | 不附加 tracer | 0 |
| `inert` | 附加 tracer、不安装探针，入口字节保持不变 | 0 |
| `entry` | 用户态入口探针 | 1,000,000 |
| `return` | 用户态入口与返回探针 | 2,000,000 |
| `uprobe` | 内核 uprobe PMU，采样 IP/TID 并读取命中计数 | 命中计数 1,000,000 |

单次调用成本与同轮增量的计算公式如下。

```text
ns_per_call(mode, round) = total_ns(mode, round) / iterations
overhead(mode, round) = ns_per_call(mode, round) - ns_per_call(baseline, round)
paired_overhead_ns(mode) = median(overhead(mode, round))
```

报告先计算各轮相对基线的差值，再取差值中位数。该统计量可能与两组中位数之差不同。`return` 模式按一次函数调用统计，开销包含入口和返回两条事件。

| 赛题指标 | 当前量化方式 | 判定与解释 |
|---|---|---|
| 单次探针开销 `< 1,000 ns` | `entry`、`return` 的 `paired_overhead_ns` | 两种模式均须低于 1,000 ns。该指标不涵盖 A2 过滤、任意 A4 回调及长同地址链 |
| 插入延迟 `< 10 ms` | 每次 `ludp_probe_add_ex` 的 `insert_ms` | 两种用户态模式的最大值须低于 10 ms，附加耗时 `attach_ms` 单独统计 |
| 清理延迟 `< 10 ms` | `cleanup_ms` 覆盖移除、入口恢复校验及会话分离 | 两种用户态模式的最大值须低于 10 ms。另列 `remove_ms` 和 `detach_ms` |
| 无探针触发时零开销 | `inert` 核验入口字节并测量相对基线的差值。F5 核验禁用后原始指令的恢复情况 | 目标入口无新增探针跳转。计时差可能包含调度噪声，控制进程和会话仍占用资源 |
| 运行结果正确 | 返回值累计和、事件数、返回值、入口恢复、退出状态 | 样本 `status=PASS`；用户态模式要求 `drops=0`、`missed=0`、`stops=0` |
| F4 无远程映射残留 | `probe_lifecycle_validation` 核对会话分配的映射区间 | 会话分离后，受测区间内无该会话分配的残留映射。结论限于实际执行的生命周期用例 |

各轮样本须完整，`entry` 和 `return` 两种模式的额外开销均须低于规定上限。插入、移除和完整清理延迟分别检查。附加会话和等待应用安全点的时间单独统计。

事件环默认容量为 `2^22` 条，远程布局为每槽 128 字节事件与 8 字节就绪标记，合计约 544 MiB 虚拟地址空间，另有头部和代码区；按需触页决定实际驻留内存。百万次返回基准计时结束后才消费事件，至少需容纳 2,000,000 条事件。正式基准采用默认容量。若 `LUDP_RING_CAP` 设置过低导致溢出，该轮样本判定为失败。事件区首次触页成本包含在本基准时间中。

当前实现在所有暂停线程均确认未启用 seccomp 时，对至少 2 MiB 的事件环请求 `MADV_HUGEPAGE`，以降低首次触页及最终页表回收成本。内核可忽略或拒绝该建议；事件容量与正确性要求保持不变。`LUDP_HUGEPAGES=0` 可关闭建议，便于在同机复测普通页路径。启用 seccomp 或无法读取策略时跳过建议；独立受控用例禁止 madvise 并核验目标正常退出。基准记录环境变量和内核策略。实际大页分配由内核决定，普通页和大页配置采用相同的清理延迟阈值。

## 4. 标准三组对照与事件合流

无探针、内核 uprobe 和用户态探针三组标准对照分别对应 `baseline`、`uprobe` 和 `entry`。`return` 补充测量入口与返回的合计成本，`inert` 用于检查仅附加会话时的入口执行路径。

普通模式下，若内核 PMU、系统配置或权限不满足采集条件，内核组标记为 `SKIP`。此时仅可评价已测的用户态路径。严格对照须启用 `--require-kernel` 并取得全部 5 轮内核样本。赛题给出的 1,500–3,000 ns 为内核 uprobe 的参考范围。

用户态组保存参数或返回信息并核验全部事件。内核组采样 IP/TID，通过计数器核验命中总数，perf 环形缓冲区可能发生溢出。由于记录字段和消费方式不同，基准仅对比各配置的函数调用成本，未比较相同输出负载下的事件吞吐量。

`probe_extensions_validation` 检查 A3 事件格式及约 ±1 秒的时间范围。`event_merge_demo.py` 在固定 CPU 上采集同一批 `getpid` 调用的用户态事件与 ftrace `sys_enter_getpid` 事件。严格模式执行 100 次调用，要求入口、返回及内核事件各 100 条，并核对 TID、CPU、`call_id` 配对、时间单调性和丢失计数。内核事件超出对应入口与返回区间的偏差上限为 100,000 ns。该容差用于事件时间对齐，探针执行开销另行测量。

合流测试使用独立 tracefs 实例的 `mono` 时钟，采集结束后关闭并删除实例。归档保留两路原始事件、perf-script 风格的合流文本及内核缓冲区统计。验证范围限于同一主机、同次系统启动下的单 CPU 短会话，不涵盖长期时钟漂移、跨 CPU 迁移或其他采集器的兼容性。

## 5. 复现命令

以下命令从仓库根目录执行。环境和权限要求见 [演示指南](demo.md#1-常用运行方式)。先执行正确性检查，再采集性能样本。每份本地结果保存在 `artifacts/` 的独立运行目录。

第 5.2 节的严格对照和第 5.5 节的真实合流涉及内核采集。仅在已获授权的测试环境中对可信源码使用 `sudo`。若当前账号已有相应权限，可省略 `sudo`。

### Docker 构建与离线复核

以下步骤适用于 Ubuntu 22.04 LTS 的 x86_64 主机。[Dockerfile](../Dockerfile) 定义编译环境，`docker build` 将工具链和编译好的程序打包为本地镜像，`docker run` 从该镜像启动一次独立运行。此流程无需安装宿主机编译器、配置 Python 虚拟环境或登录 GitHub。

**1. 首次安装 Docker**

已安装且能正常使用 Docker 的主机可跳过本步。以下命令通过 Ubuntu 软件源安装 Docker 服务和构建插件。

```bash
sudo apt update
sudo apt install -y docker.io docker-buildx
sudo systemctl start docker
sudo docker version
```

终端同时显示 `Client` 和 `Server` 的版本信息，表示客户端已连接到 Docker 服务。若重启电脑后提示无法连接服务，可再次执行 `sudo systemctl start docker`。

**2. 在仓库根目录构建镜像**

进入同时包含 `Dockerfile`、`Proj40/` 和 `scripts/` 的目录。保留命令末尾的点，表示以当前目录作为构建上下文。

```bash
sudo docker build -t proj40:local .
```

首次构建需要联网获取 Ubuntu 22.04 基础镜像和软件包。镜像使用该发行版的 GCC、GNU Make、binutils、Python 3 和 UBSan 运行库，执行 `make -C Proj40 -j2 all`。[.dockerignore](../.dockerignore) 仅保留源码、构建脚本、版本、许可证和随附归档，排除宿主机编译产物、Git 历史和本地测试结果。修改源码、构建配置或更新归档后，重新执行构建命令。

**3. 运行检查并查看结果**

```bash
sudo docker run --rm --network none proj40:local
```

| 终端输出 | 含义 |
| --- | --- |
| `decoder PASS` | 刚编译的 x86_64 指令解码测试在容器内通过 |
| `离线复核通过` | 随附报告与源码匹配，双架构归档数据通过[第 6 节](#6-双架构归档结果)所述校验和重算 |

`--network none` 关闭容器的外部网络，`--rm` 在程序退出后删除本次容器，保留镜像。需要在本机查看重算报告时，用以下命令替代上面的运行命令，将输出目录挂载到容器中。

```bash
mkdir -p artifacts/docker
sudo docker run --rm --network none --user "$(id -u):$(id -g)" \
  --mount type=bind,src="$PWD/artifacts/docker",dst=/opt/proj40/artifacts \
  proj40:local
```

在本机打开 `artifacts/docker/reproduction/replay-<时间>/report.md`。报告由当前用户持有，仓库内的原始归档保持不变。

**验证范围**　容器共享宿主机内核。默认检查只在本机运行解码测试并复核历史数据，不产生新的探针性能样本。实际功能演示、内核 uprobe 对照及 ftrace 合流请按[原生 Linux 演示步骤](demo.md#13-运行演示)执行。无需为离线复核开启特权容器。

### 5.1 构建与正确性回归

```bash
make -C Proj40 clean
make -C Proj40 -j2 CFLAGS='-O2 -g -Wall -Wextra -Werror -fno-strict-aliasing -pthread'
make -C Proj40 check CFLAGS='-O2 -g -Wall -Wextra -Werror -fno-strict-aliasing -pthread'
```

Makefile 根据 `$(CC) -dumpmachine` 选择目标架构。交叉编译用于检查构建过程，原生验收须在对应架构上执行。切换编译器目标或检测器选项前须清理已有产物。单项验证程序可在 `Proj40/` 下运行。百万次基准使用 `env -u LUDP_RING_CAP` 恢复默认事件环容量。

以下命令仅执行正确性验证并保存分步日志。

```bash
python3 scripts/run_demo.py --correctness-only
```

该模式运行 9 个 C 验证程序和 2 个演示程序。连同环境检查、构建和源码一致性检查，共 14 项。快速演示只运行部分功能，不能代替完整正确性回归。

### 5.2 独立性能评测

```bash
env -u LUDP_RING_CAP python3 Proj40/evaluate.py \
  --rounds 5 --iterations 1000000 --output artifacts/validation
```

`evaluate.py` 通过 `make -B` 重新构建，依次执行 `make check` 和性能基准。每轮结果保存在 `--output` 指定的父目录下，子目录以运行时间命名。终端输出完整路径，失败记录同样保留。

| 文件 | 复核内容 |
| --- | --- |
| `build-environment.json`、`build.log` | 构建参数、编译环境及构建日志 |
| `tests.log`、`benchmark.log` | 正确性检查和基准程序的原始输出 |
| `benchmark.json` | 测试环境、逐轮样本、跳过原因、配对增量、最大完整清理延迟和分项判定 |
| `benchmark.md` | 独立性能评测的统计结果 |

`kernel_comparison_complete` 表示内核对照样本是否完整，`passed` 表示当前配置的必测项是否全部通过。缺失样本按未测处理，不参与数值统计。

在支持内核 uprobe 的环境中，执行无探针、内核 uprobe 与用户态探针的严格对照。该步骤需要通过 perf 采集 uprobe 事件的权限。

```bash
sudo env -u LUDP_RING_CAP python3 Proj40/evaluate.py \
  --rounds 5 --iterations 1000000 --require-kernel \
  --output artifacts/submission
```

严格模式要求取得每轮内核 uprobe 样本。`--require-kernel` 在内核样本缺失时返回失败。

#### 基准测试与同机对照

**两批独立基准**

在原生 Linux 主机上，按[运行环境要求](demo.md#12-获取源码并检查环境)检查内核 uprobe 事件源，确认具备 perf 采集权限。在同一 Bash 终端中执行以下命令，每批结果写入独立目录。

```bash
source demo/env.sh
make -C Proj40 -j2 all
B=$(mktemp -d "$LAB/batch1-XXXXXX")
sudo python3 Proj40/benchmark.py --rounds 5 --iterations 1000000 --require-kernel --output "$B" &&
    echo "$B" > "$LAB/batch1.path"
B2=$(mktemp -d "$LAB/batch2-XXXXXX")
sudo python3 Proj40/benchmark.py --rounds 5 --iterations 1000000 --require-kernel --output "$B2" &&
    echo "$B2" > "$LAB/batch2.path"
```

每批包含五种模式，每种模式测量五轮，共 25 个样本。两批均通过后，执行以下命令查看各模式的单次耗时、相对基线的增量以及插入和完整清理延迟。新开终端后，在项目根目录执行 `source demo/env.sh` 可恢复两批结果目录 `B` 和 `B2`。

```bash
for item in baseline inert entry return kernel insert; do
    python3 demo/metrics.py "$B" "$item" || break
    python3 demo/metrics.py "$B2" "$item" || break
done
python3 demo/metrics.py "$B" cleanup
python3 demo/metrics.py "$B2" cleanup --summary "$B"
```

`cleanup --summary "$B"` 将第一批与第二批结果并列汇总。每批独立计算同轮增量中位数、用户态入口相对内核 uprobe 的开销降幅，以及插入和完整清理的最大延迟。需要单独查看附加、移除或分离耗时时，可将指标名换为 `attach`、`remove` 或 `detach`。

**与 uftrace 同机对照**

此项补充实验在 Linux x86_64 上比较 LUDP 与 uftrace 采集相同业务字段时的开销。Ubuntu 上安装支持参数及返回值采集的 uftrace 和提供 `taskset` 的 util-linux。测量使用普通用户权限，建议为 `/dev/shm` 预留至少 1 GiB。

```bash
sudo apt install -y uftrace util-linux patch
```

若使用已解压的 uftrace，可在当前终端设置 `LUDP_UFTRACE_PREFIX`，指向包含 `bin/uftrace` 和 `lib/x86_64-linux-gnu/uftrace/` 的目录。使用系统安装版时执行 `unset LUDP_UFTRACE_PREFIX`。在项目根目录依次执行以下命令，每步成功后再进行下一步。

```bash
bash demo/compare.sh check
bash demo/compare.sh getpid
bash demo/compare.sh six
bash demo/compare.sh view
```

首次测量从当前源码编译两种负载的驱动。两组共用同一组可用 CPU 和同一版本的 uftrace。每次运行 `getpid` 都会新建实验组，随后在该组内运行 `six`。最后一条命令复算五轮数据并生成 `peers.html`，终端会显示本地地址。原始日志、各轮数据与图表保存在 `artifacts/scenarios/peers-*/`。

| 负载 | 对照字段 | 结果核验 |
| --- | --- | --- |
| `getpid` | 返回值 | 核对目标进程 ID |
| `six` | 六个整数参数及返回值 | 参数为 1 至 6，返回值为 183 |

每组先试运行一轮，再轮换四种模式的执行顺序完成五轮。每轮预热 1 万次，计时 100 万次。uftrace 回放包含预热，需核对 101 万次调用。LUDP 在预热后安装探针，需核对 200 万条入口与返回事件。图表比较 LUDP 与采集相同业务字段的 `uftrace-ret`，仅记录时序的 `uftrace` 单独保留。先减去同轮基线，再取五轮增量中位数。该结果只反映本机调用循环，未计入工具启动、回放或报告生成时间。

### 5.3 UBSan 回归

```bash
UBSAN_OPTIONS=print_stacktrace=1:halt_on_error=1 \
CFLAGS='-O1 -g -Wall -Wextra -Werror -fno-strict-aliasing -fno-omit-frame-pointer -fsanitize=undefined -fno-sanitize-recover=all -pthread' \
LDFLAGS='-pthread -fsanitize=undefined -fno-sanitize-recover=all' \
python3 scripts/run_demo.py --correctness-only
```

`run_demo.py`、`evaluate.py` 和 `auto_tune.py` 按指定的编译选项重新构建并记录实际参数。性能测量前须移除环境变量中的检测器选项，或显式指定常规优化参数。直接使用 Makefile 时，切换编译器或编译参数前须清理构建产物。

### 5.4 版本对照与本机调优

```bash
env -u LUDP_RING_CAP python3 Proj40/evaluate.py \
  --rounds 5 --iterations 1000000 --output artifacts/comparison \
  --baseline-json /path/to/previous/benchmark.json

env -u LUDP_RING_CAP python3 Proj40/auto_tune.py \
  --rounds 5 --iterations 1000000 --output artifacts/tuning
```

版本比较要求源码、机器、编译选项、负载和环境可追溯。`auto_tune.py` 比较 `LUDP_BULK_IO=0/1` 的远程内存复制路径（ARM64 的代码写入始终经指令缓存同步路径），以通过正确性和阈值的候选中返回探针插入中位数作为选择依据；差距小于 0.2 ms 时优先批量复制路径。该参数影响控制侧复制，不改变探针命中汇编路径。推荐值仅适用于当次环境；`--apply` 可写入本地配置文件，使用前应保留测量依据。

版本对照生成 `version_comparison.md`。复制路径调优在独立运行目录生成 `memory_io_tuning.md` 和 `memory_io_tuning.json`，并保留 `bulk-0/`、`bulk-1/` 两组正确性日志和原始基准。每条候选路径通过正确性检查后才参与选择。缺少 `cleanup_ms` 的输入报告在对照表中显示为未测。

### 5.5 A3 事件合流验证

[A3-1](demo.md#15-分项功能验证) 验证用户态事件导出。A3-2 在同一线程上核对用户态入口、内核系统调用和用户态返回事件。主机须挂载 tracefs，且内核提供 `mono` 时钟和 `syscalls:sys_enter_getpid` 事件。

在项目根目录使用 Bash 构建采集程序，并为本次采集创建空目录。若账号已有创建和管理 tracefs 实例的权限，可省略 `sudo`。

```bash
source demo/env.sh
make -C Proj40 event_stream_demo
M=$(mktemp -d "$LAB/merge-XXXXXX")
sudo python3 scripts/event_merge_demo.py --require-kernel --output "$M"
```

采集成功后，查看合流记录与校验结果。

```bash
head -n 7 "$M/merged.perf"
grep -E '"status"|"calls_verified"|"ludp_events"|"kernel_events"' "$M/summary.json"
```

默认执行 100 次 `getpid` 调用。`status` 应为 `PASS`，`calls_verified`、`ludp_events` 和 `kernel_events` 应分别为 100、200 和 100。程序还检查线程、CPU、时间顺序及事件丢失情况。若采集失败，命令返回非零退出码，原因记录在 `summary.json` 中。

## 6. 双架构归档结果

各平台的功能验证结果见 [README 第 6.4 节](../README.md#64-本地与云端测试结果)。本节归档来自同一轮 GitHub Actions 双架构测试。

[赛题验收总报告](archive/current/report.md)第 1、2 节逐项列出功能、正确性与对应证据，第 3、4 节将性能实测与赛题阈值对照，第 5 节列出测试环境、基准样本与校验清单。原始数据和日志链接均采用相对于结果包根目录的路径。

| 执行模式 | 各架构的必测项 | 验收条件 |
| --- | --- | --- |
| 严格模式 | 14 项共同检查，加上五轮百万次基准、内核 uprobe 对照和真实 ftrace 合流，共 17 项 | 必测项全部通过，原始样本和合流事件可重算 |
| UBSan | 启用未定义行为检测后重新执行 14 项共同检查 | 编译、链接参数符合配置，各步骤退出码及日志与摘要一致 |

各模式只统计适用项。必测项缺失、重复、失败或跳过都会导致双架构验收失败。A1 由相同版本、相同源码的四组结果联合判定。单架构报告不能独立证明 A1。

离线复核在源码根目录执行，无需网络、编译器或内核追踪权限。

```bash
python3 scripts/reproduce.py replay
```

命令校验[文件清单](archive/current/SHA256SUMS)和被测源码，检查各架构的运行记录与构建参数，从 `benchmark.log` 重算各轮增量与延迟，从 `ludp.perf` 和 `kernel.ftrace` 重建事件流，再与[结构化结果](archive/current/summary.json)及总报告核对。复核结果写入 `artifacts/reproduction/replay-<时间>/`。离线复核不产生新的实测数据。

仅更新报告排版时，归档保留实测时的源码清单和摘要，并在总报告的 `summary.json` 中用 `report_generator_sha256` 单独记录重新生成报告所用的脚本。离线复核逐项核对该脚本和其余被测文件，任何一项不符均返回失败。
