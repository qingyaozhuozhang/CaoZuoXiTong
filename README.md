# proj40：轻量级用户态动态探针

Lightweight Dynamic Probe for User Space

> 2026 年全国大学生计算机系统能力大赛 · 操作系统设计赛 · 西北区域赛
> 赛题类型：工程型；难度：A；实现平台：Linux x86-64 / System V AMD64 ABI 与 ARM64 / AAPCS64。

| 项目 | 信息 |
| --- | --- |
| 赛题编号 | `proj40` |
| 软件名称 | LUDP：轻量级用户态动态探针 |
| 当前开发版本 | `1.1.0-dev`，以 [VERSION](VERSION) 为准 |
| 学校 | 新疆大学 |
| 队伍编号 | `T2026107559913262` |
| 队伍名称 | 在线求偶等她入队 |
| 成员 | 刘志钰（队长）、迮泳瑞、张向前 |

本文按设计赛道文档大纲组织。[演示指南](docs/demo.md) 提供运行步骤与输出说明，[验证报告归档](docs/archive/README.md) 提供已保存的原始测试证据，技术细节见 [文档索引](docs/README.md)。


## 1. 目标描述

LUDP 利用 `ptrace` 在目标进程中部署探针代码，将函数入口改写为用户态跳转，实现动态库函数探测、参数采集、返回值捕获与探针管理。内置采集路径在命中时不通过 `int3`/trap 进入内核；安装、线程协调和回收发生在控制阶段。

项目交付 C 静态库、可运行示例、功能验证、百万次 `getpid` 基准及自动生成的验证报告。支持范围、测试入口与最近结果分别见第 3、6 节；所有结论均限定于实际执行的用例和环境。

| 目标 | 验收方式 |
| --- | --- |
| F1–F7 基础功能 | 专项测试核验入口跳转、六参数、返回值、清理、开关、多探针及多线程 |
| 单次额外开销 `<1000 ns` | entry、entry+return 分别与同轮无探针基线相减，取增量中位数 |
| 插入 / 清理延迟 `<10 ms` | 每轮插入和完整清理最大耗时；完整清理覆盖 remove、入口校验和 detach |
| 无探针触发时零开销 | 未安装补丁时不增加函数入口执行路径；测量差值保留调度噪声 |
| 文档完整与演示可复现 | 一键执行、逐步日志、明确判定、环境与源码身份、原始数据 |


## 2. 比赛题目分析和相关资料调研

赛题由龙蜥社区、阿里云计算有限公司维护，要求降低传统内核 uprobe 命中时的上下文切换成本，并增强用户态探针表达能力。系统需要同时解决指令重定位、ABI 现场保持、动态链接与 ASLR、返回地址管理、多线程和资源回收等问题。

| 资料 | 对本项目的参考价值 |
| --- | --- |
| [Linux Uprobe tracer](https://docs.kernel.org/trace/uprobetracer.html) | 理解内核用户态探针及对照测量对象 |
| [Linux Kprobes](https://docs.kernel.org/trace/kprobes.html) | 理解入口/返回探针、指令处理与运行约束 |
| [ptrace(2)](https://man7.org/linux/man-pages/man2/ptrace.2.html) | 进程附加、停止状态、寄存器与线程事件控制 |
| [Libcare](https://github.com/cloudlinux/libcare) | 运行中用户态代码补丁的工程思路 |
| [Frida](https://frida.re/) | 动态插桩与目标进程内执行逻辑 |
| [bpftime](https://eunomia.dev/zh/blogs/bpftime/) | 用户态可观测性和低开销采集思路 |

本项目选择“控制阶段 ptrace + 命中阶段用户态 trampoline”的方案。文中参考资料用于说明设计依据，不构成对其他项目的性能优劣结论。赛题的 1500–3000 ns uprobe 参考范围不作为本项目实测数据。

## 3. 系统框架设计

```mermaid
flowchart LR
    A[控制程序] -->|ptrace 安装与管理| B[目标进程函数入口]
    B -->|x86 JMP / ARM B| C[用户态 trampoline]
    C --> D[条件过滤与可选回调]
    D --> E[事件缓冲区]
    D --> F[重定位指令与原函数]
    F --> G[可选 return stub]
    G --> E
    E -->|批量读取| A
```

| 模块 | 实现文件 | 职责 |
| --- | --- | --- |
| 进程控制与事件消费 | `ludp.c` | 线程协调、远程内存访问、资源管理及事件读取 |
| 探针管理 | `probes.c` | 注册表、同地址入口链、开关和配置更新 |
| 符号与指令处理 | `elf.c`、`x86dec.c`、`aarch64.c` | ELF/ASLR 定位、入口解码和重定位 |
| 目标进程执行路径 | `trampoline.S`、`aarch64_trampoline.S` | 参数采集、返回探针、现场保护和回调 |
| 公共接口 | `ludp.h` | C API、事件及探针配置结构 |
| 演示与评测 | `scripts/run_demo.py`、`benchmark.py` | 顺序执行、结果校验及证据保存 |

x86-64 入口使用 5 字节 `JMP rel32`，ARM64 使用 4 字节 `B`；被覆盖指令按架构规则重定位。返回探针通过每次调用独立的 return stub 采集 `RAX/RDX/XMM0` 或 `X0/X1/V0`，以 `call_id` 配对。事件缓冲支持多生产者、单消费者，溢出与返回记录不足均显式计数。

安装、开关、更新和清理要求应用协调的安全点；单个 `ludp_ctx` 只支持一个控制线程和一个事件消费者。返回探针不支持跨帧异常展开、`longjmp`、换栈、CET shadow stack 或 ARM GCS；A4 不保存 AMX tile、SVE/SME 扩展状态。完整说明见 [系统设计](docs/architecture.md)、[API](docs/api.md) 和 [支持范围与限制](docs/limitations.md)。

## 4. 开发计划

以下按工程交付阶段整理当前状态，并非补写历史上未留存的原始排期。

| 阶段 | 交付目标 | 当前状态与出口条件 |
| --- | --- | --- |
| 基础路径 | F1–F3、指令解码、参数与返回值 | 已有实现；通过对应集成与 ABI 用例 |
| 生命周期与并发 | F4–F7、资源回收、信号与线程协调 | 已有实现；验证入口恢复、映射回收和多探针命中 |
| 进阶与加固 | A2–A5、API/ELF/向量状态加固 | 专项验证通过；A3 已完成双架构真实事件合流 |
| 文档与演示 | 正式文档、一键 demo、量化证据 | 提供运行指南、逐项判定及固定报告归档 |
| 提交验证 | 完整三组对照、真实合流及原始报告 | 11 月 29 日 17:39 两架构严格验证通过，无步骤跳过 |
| 多架构扩展 | A1/ARM64 后端与独立验收 | 相同源码的两架构 full / UBSan 均通过，结果见第 6 节 |

## 5. 比赛过程中的重要进展

下表按开发记录整理工程里程碑，列出实现与验证入口。

| 日期 | 进展 | 实现或证据入口 |
| --- | --- | --- |
| 2026-11-21 | 完善 F1–F3 基础功能 | `probe_demo`、`probe_abi_validation` |
| 2026-11-24 | 加入清理与运行期开关 | `probe_lifecycle_validation` |
| 2026-11-25 | 整合 F1–F7，增加正确性与性能验收 | 功能验证程序与 `getpid_benchmark` |
| 2026-11-25 | 增加 A2/A3/A5 及专项测试 | `probe_extensions_validation`、事件流工具 |
| 2026-11-25 | 增加 A4 目标进程回调及现场恢复 | `callback_validation` |
| 2026-11-25 | 加固线程事务、ELF、向量状态，增加 UBSan | 线程、API 与回调验证程序 |
| 2026-11-27 | 完成 A1 原生验证，补齐完整清理、内核对照和真实事件合流 | [历史验收材料](docs/archive/history/README.md) |
| 2026-11-28 | 加固等待事件隔离、热更新回滚及 exec/动态库卸载生命周期 | 历史运行 `46115505504` |
| 2026-11-29 | 加固重定位、补丁区间和 ARM64 回调对齐检查；修正负向用例的错误码预期，完成双架构原生复测 | 第 7 节、[测试规范](docs/testing.md) |

关键问题与解决方法见第 7 节，原始日志见 [验证报告归档](docs/archive/README.md)。

## 6. 系统测试情况

### 6.1 功能与正确性

下表列出实现能力与验证入口，不将“已实现”等同于本轮验收通过；实际结果见第 6.4 节。

| 赛题项 | 当前能力 | 验证程序 |
| --- | --- | --- |
| F1 / F2 / F3 | 动态库入口跳转、六个 INTEGER 参数、返回寄存器及调用配对 | `probe_demo`、`probe_abi_validation` |
| F4 / F5 | 入口恢复、映射回收、在途调用保护、动态开关 | `probe_lifecycle_validation` |
| F6 | ≥16 个不同地址；80 项同地址入口链压力用例 | `multiprobe_validation` |
| F7 | 多线程跟踪、并发采集、信号转发；变更要求安全点 | `thread_signal_validation`、`probe_abi_validation` |
| A1 | x86_64 / ARM64 两套后端 | 双架构 CI：同一套完整验证、UBSan 与性能基准 |
| A2 / A5 | 条件过滤、安全点配置更新及错误配置拒绝 | `probe_extensions_validation` |
| A3 | CLOCK_MONOTONIC 时间换算、TID 映射和真实 ftrace 合流 | `event_stream_demo`、`event_merge_demo.py` |
| A4 | 目标进程回调和上下文恢复 | `callback_validation` |
| 通用正确性 | 指令解码、API/ELF、独立 exec/ASLR、UBSan | `instruction_validation`、`api_contract_validation`、`aslr_pie_validation`、CI |

### 6.2 构建和一键演示

环境要求：Linux x86-64 或 ARM64、GCC、GNU make、glibc、Python 3.9+，允许父进程 `ptrace` 自己启动的子进程；Python 无第三方包依赖。默认事件环约占 544 MiB 虚拟空间，基准需要足够内存，见 [测试规范](docs/testing.md)。

在仓库根目录执行：

```bash
# 基础演示：自动构建，展示 F1–F3，并验证 F4–F7
python3 scripts/run_demo.py

# 完整演示：正确性、进阶功能、五轮百万次 getpid 基准
python3 scripts/run_demo.py --full

# 严格验收：内核 uprobe 对照、A3 真实合流均不可缺失
python3 scripts/run_demo.py --full --require-kernel --require-merge
```

每次演示在 `artifacts/demo/` 下生成独立目录，包含步骤日志、`summary.json` 和功能、正确性与性能验证报告；完整模式另保存 getpid 性能基准和 A3 事件合流专项报告。主报告逐项列出 F1–F7、A1–A5。F1–F3 展示真实入口字节、参数 `[1,2,3,4,5,6]`、整数返回值 `183`、浮点返回值 `4.00` 及事件配对。失败返回非零退出码，跳过项明确为 `SKIP`。

[演示指南](docs/demo.md) 提供运行步骤、输出解释和判定条件；视频材料状态与录制安排见[演示视频](docs/demo.md#7-可选成果演示视频)。随仓库交付的最新结果固定保存在 [`docs/archive/current/`](docs/archive/current/)；`test/results/` 只是本地同步缓存，不作为提交材料。已归档报告可直接阅读，无需重新运行 demo 或下载。

### 6.3 独立验收与性能口径

```bash
make -C Proj40 -j4
make -C Proj40 check
python3 Proj40/evaluate.py --rounds 5 --iterations 1000000 \
  --output artifacts/validation
```

独立评测也会强制重建，结果写入 `artifacts/validation/<运行时间>/`，保留每轮构建与测试日志。

基准逐轮测量 baseline、inert、entry、entry+return 和可用的内核 uprobe。开销按“同轮相减再取中位数”计算；entry+return 按一次函数调用计，包含两条事件。报告保留最大插入/移除、attach/detach、完整清理、丢失计数和原始样本。

普通模式的内核组不可用时保留 `SKIP`，不补写参考数值或加速比。完整清理 `<10 ms` 已纳入门禁，覆盖从 remove 开始、入口字节校验到 detach 返回的连续区间。CI full 在临时 Runner 中以所需权限执行严格模式，内核对照或真实合流缺失均失败。测量不覆盖所有线程规模或任意 A4 回调开销，详见 [测试与性能评估](docs/testing.md)；CI 配置见 [ci.yml](.github/workflows/ci.yml)。

### 6.4 最近一次原生 CI 结果（2026-11-29 17:39）

本次运行 [`46248446168 / attempt 1`](https://github.com/qingyaozhuozhang/CaoZuoXiTong/actions/runs/46248446168) 使用 `1.1.0-dev`，对应 `main@b3eb800`。四个作业的 42 个源码文件及源码摘要 `1faff538…` 一致，构建前后未变化；结果于 11 月 29 日 20:06 下载并固定归档。原始材料见 [验证报告归档](docs/archive/README.md)。

| 作业 | 步骤结果 | 结论 |
| --- | --- | --- |
| x86_64 / full | 20 PASS / 0 FAIL / 0 SKIP | 包含实际内核 uprobe 对照、A3 ftrace 合流和性能门禁 |
| x86_64 / UBSan | 17 PASS / 0 FAIL / 3 SKIP | 正确性通过；性能和内核采集由 full 执行 |
| ARM64 / full | 20 PASS / 0 FAIL / 0 SKIP | 包含实际内核 uprobe 对照、A3 ftrace 合流和性能门禁 |
| ARM64 / UBSan | 17 PASS / 0 FAIL / 3 SKIP | 正确性通过；性能和内核采集由 full 执行 |

上一轮 ARM64 回调用例的错误码断言已修复。本次 full / UBSan 均确认未对齐地址返回 `EINVAL`、不可执行映射返回 `EACCES`，原配置保持不变，SIMD 现场恢复及完整回调套件通过。F1–F7、A1–A5 在声明的支持范围内均通过本轮验证；两个 full 无权限导致的缺测。

| 量化指标 | x86_64 | ARM64 | 要求 |
| --- | ---: | ---: | --- |
| 入口探针增量中位数 | 32.595 ns | 45.584 ns | <1000 ns |
| 入口加返回增量中位数 | 68.438 ns | 112.505 ns | <1000 ns |
| 最大插入延迟 | 2.920 ms | 2.110 ms | <10 ms |
| 最大完整清理延迟 | 2.413 ms | 1.699 ms | <10 ms |

两架构均完成五轮百万次 `getpid` 基准及真实内核对照。A3 各合流 100 次调用、200 条用户事件与 100 条内核事件；x86_64 / ARM64 最大跨来源时间偏差分别为 110 ns / 4103 ns，均通过 100000 ns 容差。性能数值适用于本次基准及运行环境，不作为任意工作负载下的最大延迟保证。

逐项 F1–F7 / A1–A5 判定、统计方法和原始数据链接见 [测试规范](docs/testing.md#6-当前实测结果与固定材料)。A1 必须结合相同源码的两种原生架构结果确认；本机 x86_64、交叉编译或模拟执行不能代替 ARM64 原生验收。

## 7. 遇到的主要问题和解决方法

| 问题 | 处理方法 | 验证或保留边界 |
| --- | --- | --- |
| 覆盖入口可能拆分或改变原指令语义 | 完整解码与重定位；拒绝不支持的编码 | 解码负向用例及真实函数探测 |
| 重定位指令访问被入口补丁覆盖的数据 | 检查完整访问区间；拒绝 x86 SYSCALL、未建模 RIP 数据访问及重叠 ARM64 literal load | 指令边界回归；检查发生于安装阶段 |
| 不同探针覆盖同一恢复区间 | 预留完整区间，禁用后仍保留所有权；重叠返回 `EADDRINUSE` | API、生命周期、多探针回归；保留同址入口链 |
| ARM64 非对齐回调可能跳至非法地址 | 安装及更新时先检查 4 字节对齐，返回 `EINVAL` | API 负向用例；回调套件分别核验对齐和执行权限 |
| 评测误用旧构建物或覆盖结果 | 强制重建，每轮独立目录，两种复制策略分别过正确性门禁 | 评测流程离线回归及保存的原始日志 |
| 信号停止与 syscall-stop 混淆 | TRACESYSGOOD、逐线程停止状态、暂存并转发真实信号 | 信号重入及暂停竞争回归 |
| PIE/无 section-header ELF 解析 | 结合映射与动态段定位符号 | ELF/API 测试；每个作业通过 8 次独立 exec 的双映射地址变化验证 |
| 回调破坏扩展向量现场 | XSAVE/XRSTOR；旧 CPU 回退 FXSAVE | AVX 条件回归；不支持 AMX tile |
| 清理时存在在途返回或回调 | 忙时拒绝、等待安全点后重试 | F4/A4 专项测试 |
| 历史报告容易误作当前成绩 | `archive/current/` 只放当前证据，旧轮次统一归入 `archive/history/run-*` | 评审入口只引用当前运行号和源码摘要 |
| 完整清理延迟与内核对照缺项 | 优化 ptrace 等待，按 seccomp 状态选择可选大页提示；完整清理与真实内核采集进入门禁 | 本次双架构通过完整清理、内核对照、A3 合流及 seccomp 回归 |

仍需遵守应用安全点、单控制线程等边界。`PTRACE_O_EXITKILL` 意味着控制进程异常退出可能导致被跟踪目标终止；不应宣称故障后无影响。详细故障处理见 [支持范围与限制](docs/limitations.md)。

## 8. 分工和协作

队伍名称：**在线求偶等她入队**；队长：**刘志钰**；队员：**迮泳瑞、张向前**。以下作为后续开发、验证和维护的职责安排，历史贡献以实际提交与团队记录为准。

| 成员 | 主要职责 | 协作接口与交付 |
| --- | --- | --- |
| 刘志钰 | 进程控制、探针生命周期与整体集成 | `ludp.c` / `probes.c`，维护状态、错误契约与版本集成 |
| 迮泳瑞 | 指令、符号解析与 ABI 现场 | `x86dec.c` / `aarch64.c` / `elf.c` / 两套 trampoline，维护重定位和寄存器保护 |
| 张向前 | 正确性验证、性能评测与演示文档 | `*_validation.c` / 评测脚本 / `docs/`，维护验证报告与演示说明 |

模块负责人提交实现与对应测试，跨模块修改由相关成员交叉核对；集成时检查文档、测试矩阵与 CI 结果是否同步。每轮集成统一记录系统设计、适用范围、源码版本和实测结果，依据失败日志分配问题并复核修复。

## 9. 提交仓库目录和文件描述

```text
.
├── README.md                 # 设计赛道十章项目说明与评审入口
├── VERSION                   # 跨平台软件版本标识
├── Proj40/                   # C/汇编核心库、示例、测试与评测程序
│   ├── ludp.h                # 公共 API
│   ├── Makefile              # 构建、测试与演示目标
│   ├── probe_demo.c          # 真实动态库函数探针演示
│   └── README.md             # 源码文件职责
├── scripts/                  # 一键验证、A3 真实事件采集与合流
│   ├── run_demo.py
│   ├── event_merge_demo.py
│   └── merge_events.py
├── docs/                     # 设计、接口、测试、限制与演示
│   └── archive/              # current 当前证据；history 开发历史
├── test/                     # GitHub 结果同步与离线验证功能包
│   ├── __main__.py           # python3 -m test 命令入口
│   ├── sync_ci_results.py    # 运行查询、下载与结果替换
│   ├── ci_results_validation.py # 同步逻辑离线验证
│   └── results/              # 最新一轮结果，仅此目录在同步后替换
├── artifacts/                # 本地生成的演示/评测结果，不纳入版本管理
└── .github/workflows/ci.yml  # 原生 x86-64 / ARM64 CI 与 UBSan
```

正式文档集中于 [docs](docs/README.md)。临时二进制和缓存可重新生成；本地结果写入 `artifacts/`，GitHub 下载缓存写入 `test/results/`；随仓库提交的当前验证证据固定保存在 `docs/archive/current/`，历史轮次归入 `docs/archive/history/`。公共头文件声明 MIT，仓库尚未提供完整的 LICENSE 文件。

赛事项目描述填写：`新疆大学，T2026107559913262，在线求偶等她入队，proj40：轻量级用户态动态探针`。项目名采用 `proj40-自定义名称`，可见性按要求设为 public，使用 HTTPS 推拉。赛事页面从 **master 分支**归档；更新后需重新点击“提交 GitLab 仓库”，核对归档时间及下载内容。提交地址仅填写仓库地址，不附加分支路径。

`test/` 和 GitHub Actions 配置用于开发回归，不是构建和运行 demo 的前提，也不会在 GitLab 自动执行。文档采用 Markdown，独立页面均由 README 链接；可选成果视频的状态与录制安排见 [演示指南](docs/demo.md#7-可选成果演示视频)。

## 10. 比赛收获

从现有实现和测试可以归纳出以下工程经验：

1. 用户态动态探针的正确性依赖指令、ABI、信号和线程状态的共同约束；功能演示必须配合现场恢复与错误路径测试。
2. 低开销设计需要区分控制阶段和命中阶段，也需要明确事件字段、样本规模和资源占用；单个耗时数字不能代替完整测量条件。
3. 可复现交付需要建立“需求—实现—测试—原始证据”的对应关系，明确历史结果、当前结果、跳过项和尚未覆盖的场景。

这些经验形成了后续维护的工作方法：先定义可验证的需求和接口，再实现与测试，最后用一致的文档和原始数据说明结果。
