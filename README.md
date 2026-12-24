# proj40：轻量级用户态动态探针


> 2026 年全国大学生计算机系统能力大赛 · 操作系统设计赛 · 西北区域赛
> 工程型赛题（难度 A）。

| 项目 | 信息 |
| --- | --- |
| 赛题编号 | `proj40` |
| 软件名称 | LUDP：轻量级用户态动态探针 |
| 软件版本 | [1.1.4](VERSION) · [版本沿革](#5-比赛过程中的重要进展) |
| 源代码许可 | [MIT License](LICENSE) |
| 文档许可 | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.zh-hans) |
| 学校 | 新疆大学 |
| 队伍编号 | `T2026107559913262` |
| 队伍名称 | 在线求偶等她入队 |
| 成员 | 刘志钰（队长）、迮泳瑞、张向前 |
| 指导教师 | 李莉 |
| 成果演示视频 | [演示视频.mp4（百度网盘）](https://pan.baidu.com/s/1VB3elMNlIYWnB4JzQzlFaA?pwd=w2bv) · 提取码 `w2bv` |
| 项目展示 | [项目演示 PPT](./proj40-轻量级用户态动态探针.pptx) |

[演示指南](docs/demo.md) · [双架构复测与报告下载](docs/testing.md#双架构复测与报告下载) · [归档实测数据](docs/archive/current/report.md) · [AI使用说明](docs/AI使用说明.md) · [技术文档索引](docs/README.md)

## 1. 目标描述

LUDP 面向 Linux 动态库函数的运行时观测，支持参数采集、返回值捕获和探针生命周期管理。控制进程在安装、线程协调和资源回收阶段使用 `ptrace`。探针命中后，目标线程通过用户态跳转执行采集逻辑，无需因探针触发而陷入内核。

作品提供 C 静态库、独立演示程序、功能验证套件和百万次 `getpid` 基准。归档的 x86_64 和 ARM64 原生报告覆盖 F1–F7 及 A1–A5，适用条件见第 3 节，验收数据见第 6 节。

| 目标 | 验收方式 |
| --- | --- |
| F1–F7 基础功能 | 专项测试核验入口跳转、六参数、返回值、清理、开关、多探针及多线程 |
| 单次额外开销 `< 1,000 ns` | 分别计算入口模式、入口与返回模式相对同轮无探针基线的增量，取各自的中位数 |
| 插入和清理延迟 `< 10 ms` | 取各样本的最大插入延迟和最大完整清理延迟。完整清理覆盖移除、原始入口字节核验及会话分离 |
| 无探针触发时零开销（入口执行路径） | 核对未安装探针和禁用后恢复入口两种情况的原始字节，同时报告仅附加模式与基线的耗时差值 |
| 文档完整性与演示复现 | 核对运行命令、分步日志、判定标准、测试环境、源码摘要及原始样本 |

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

控制进程通过 `ptrace` 安装和维护探针。函数命中时，目标线程在用户态执行跳板代码（trampoline）。性能评测采用同一环境下采集的内核 uprobe 数据。赛题给出的 1,500–3,000 ns 仅作为参考范围。

### 2.1 知识产权与学术诚信

本项目源代码采用 [MIT 许可证](LICENSE)。项目组撰写的 README、设计与实现文档、测试说明及原创报告文字采用 [知识共享署名—相同方式共享 4.0 国际许可协议](https://creativecommons.org/licenses/by-sa/4.0/deed.zh-hans)。引用或改编文档时请注明作品名、参赛队伍和来源，附上许可链接并标明修改，改编作品按相同许可共享。第三方资料遵循各自的许可条款。

推荐署名为“新疆大学·在线求偶等她入队，《轻量级用户态动态探针》（proj40）”。两种架构的 ABI 依据见[系统设计](docs/architecture.md)。[AI使用说明](docs/AI使用说明.md)列明所用工具、辅助内容及成果核验方法。参赛队伍对提交内容的正确性、完整性、原创性及授权合规承担责任。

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

x86_64 入口使用 5 字节 `JMP rel32`，ARM64 使用 4 字节 `B`；被覆盖指令按架构规则重定位。返回探针通过每次调用独立的 return stub 采集 `RAX/RDX/XMM0` 或 `X0/X1/V0`，以 `call_id` 配对。事件缓冲支持多生产者、单消费者，溢出与返回记录不足均显式计数。

安装、开关、更新和清理要求应用协调的安全点；单个 `ludp_ctx` 只支持一个控制线程和一个事件消费者。返回探针不支持跨帧异常展开、`longjmp`、换栈、CET shadow stack 或 ARM GCS；A4 不保存 AMX tile、SVE/SME 扩展状态。完整说明见 [系统设计](docs/architecture.md)、[API](docs/api.md) 和 [支持范围与限制](docs/limitations.md)。

## 4. 开发计划

| 阶段 | 交付目标 | 验证内容 |
| --- | --- | --- |
| 基础路径 | F1–F3、指令解码、参数与返回值 | 动态库入口、ABI 参数和返回值回归 |
| 生命周期与并发 | F4–F7、资源回收、信号与线程协调 | 入口恢复、映射回收、启停、多探针及信号交付 |
| 进阶功能 | A2–A5、过滤、合流、回调与更新 | 条件与错误路径回归、真实事件合流和回调现场恢复 |
| 多架构扩展 | A1、ARM64 后端 | 同一源码在 x86_64、ARM64 上分别进行完整验证和 UBSan 检查 |
| 复现与交付 | 文档、演示、基准和报告 | 按赛题编号列出证据，保留逐轮样本、环境和源码身份 |

## 5. 比赛过程中的重要进展

各阶段的功能变更及对应验证材料按开发日期列示。

| 日期 | 进展 | 实现或证据入口 |
| --- | --- | --- |
| 2026-11-21 | 完善 F1–F3 基础功能 | `probe_demo`、`probe_abi_validation` |
| 2026-11-24 | 加入清理与运行期开关 | `probe_lifecycle_validation` |
| 2026-11-25 | 整合 F1–F7，增加正确性与性能验收 | 功能验证程序与 `getpid_benchmark` |
| 2026-11-25 | 增加 A2/A3/A5 及专项测试 | `probe_extensions_validation`、事件流工具 |
| 2026-11-25 | 增加 A4 目标进程回调及现场恢复 | `callback_validation` |
| 2026-11-25 | 加固线程事务、ELF、向量状态，增加 UBSan | 线程、API 与回调验证程序 |
| 2026-11-27 | 完成 A1 原生验证，纳入完整清理、内核对照和真实事件合流检查 | 双架构完整流程及原始样本 |
| 2026-11-28 | 完善等待事件隔离、热更新回滚及 exec/动态库卸载生命周期 | 线程、生命周期及 ASLR/PIE 回归 |
| 2026-11-29 | `1.1.0-dev` 引入版本记录，完善重定位、补丁区间和 ARM64 回调对齐检查，修正负向用例 | 双架构功能与回调回归 |
| 2026-12-15 | `1.1.0` 支持从工作区自动复测、下载和离线复核，补充许可及 AI 使用说明 | [双架构实测记录](https://github.com/qingyaozhuozhang/CaoZuoXiTong/actions/runs/49468438955) |
| 2026-12-15 | `1.1.1` 合并验收报告，按模式校验必测项，自动同步最新归档。探针核心实现沿用 `1.1.0` | [赛题验收总报告](docs/archive/current/report.md) |
| 2026-12-20 | `1.1.2` 修复 x86_64 旧版 Linux 头文件缺少 `HWCAP2_FSGSBASE` 时误判运行环境、导致 A3 事件线程 ID 为 0 的问题 | [能力检测](Proj40/ludp.c#L1890) · [虚拟机验证结果](#64-本地与云端测试结果) |
| 2026-12-21 | `1.1.2` 在 GitHub Actions 的 x86_64 和 ARM64 原生环境中通过双架构验收 | [测试记录](https://github.com/qingyaozhuozhang/CaoZuoXiTong/actions/runs/50740876618) |
| 2026-12-22 | `1.1.3` 完成双架构复测，汇总本地与云端功能验证结果，补充内核兼容性说明 | [功能验证结果](#64-本地与云端测试结果) · [双架构验收记录](https://github.com/qingyaozhuozhang/CaoZuoXiTong/actions/runs/50996492662) |
| 2026-12-22 | 完成首版成果演示视频与配套演示指南 | [演示指南](docs/demo.md) |
| 2026-12-23 | 完善功能演示程序，支持按编号运行验证场景，新增两批百万次 `getpid` 基准汇总和 uftrace 同机对比图表 | [分项功能验证](docs/demo.md#15-分项功能验证) · [基准测试与同机对照](docs/testing.md#基准测试与同机对照) |
| 2026-12-24 | `1.1.4` 更新成果演示视频，结合分项实测、探针开销与同机对比讲解系统设计和创新点，完善复现步骤 | [演示视频.mp4（百度网盘）](https://pan.baidu.com/s/1VB3elMNlIYWnB4JzQzlFaA?pwd=w2bv) · 提取码 `w2bv` · [演示指南](docs/demo.md) |
| 2026-12-24 | `1.1.4` 通过全部 22 个本地验证场景，x86_64 与 ARM64 原生环境均通过严格验收（17/17）和 UBSan 检查（14/14） | [双架构验收报告](docs/archive/current/report.md) · [测试记录](https://github.com/qingyaozhuozhang/CaoZuoXiTong/actions/runs/51539190587) |

[VERSION](VERSION) 标识功能和交付变更，测试报告另用源码内容摘要确认受测文件一致。更早的开发进展按日期记录。

## 6. 系统测试情况

### 6.1 功能与正确性

下表列出各赛题条目的验证入口，各环境的实测结果见[第 6.4 节](#64-本地与云端测试结果)。

| 赛题项 | 当前能力 | 验证程序 |
| --- | --- | --- |
| F1 / F2 / F3 | 动态库入口跳转、六个整数类 ABI 参数、返回寄存器及调用配对 | `probe_demo`、`probe_abi_validation` |
| F4 / F5 | 入口恢复、映射回收、在途调用保护、动态开关 | `probe_lifecycle_validation` |
| F6 | 16 个不同地址的探针共存，另有 80 项同地址入口链压力用例 | `multiprobe_validation` |
| F7 | 多线程跟踪、并发采集、信号转发；变更要求安全点 | `thread_signal_validation`、`probe_abi_validation` |
| A1 | x86_64 / ARM64 两套后端 | 两种架构分别执行严格模式和 UBSan 正确性检查 |
| A2 / A5 | 条件过滤、安全点配置更新及错误配置拒绝 | `probe_extensions_validation` |
| A3 | CLOCK_MONOTONIC 时间换算、TID 映射和真实 ftrace 合流 | `event_stream_demo`、`event_merge_demo.py` |
| A4 | 目标进程回调和上下文恢复 | `callback_validation` |
| 通用正确性 | 指令解码、API/ELF、独立 exec/ASLR、UBSan | `instruction_validation`、`api_contract_validation`、`aslr_pie_validation`、CI |

### 6.2 构建与演示

**Docker 构建与离线复核（Ubuntu 22.04，x86_64）**

首次使用请先阅读 [Docker 安装与运行步骤](docs/testing.md#docker-构建与离线复核)。已安装 Docker 的用户可在仓库根目录执行以下命令。

```bash
sudo docker build -t proj40:local .
sudo docker run --rm --network none proj40:local
```

[Dockerfile](Dockerfile) 从源码编译本机架构的程序。默认启动时运行指令解码测试，并按当前源码复核随附的双架构报告。若要重新采集探针事件和性能数据，请使用下方的原生 Linux 演示流程。

**原生 Linux 环境安装依赖**

项目支持 Linux x86_64 和 ARM64。以 Ubuntu 22.04 或 24.04 为例，首次运行前安装构建工具、Python 和 UBSan 运行库。

```bash
sudo apt update
sudo apt install -y git build-essential python3 binutils libubsan1
```

本地演示和复测仅使用 Python 3.9+ 标准库，无需创建虚拟环境、安装第三方 Python 包或配置 GitHub CLI。[演示指南](docs/demo.md#1-常用运行方式)提供从克隆源码到查看报告的完整步骤。

**运行演示**

运行环境须允许父进程通过 `ptrace` 跟踪子进程。默认事件环约占 544 MiB 虚拟地址空间。脚本根据本机编译器的目标架构自动构建项目，无需手动选择后端。

在仓库根目录按验证范围选择一条命令。基础演示和完整演示可由普通用户运行。严格验收需要采集内核 uprobe 事件并创建 tracefs 实例。当前账号缺少这些权限时，在已获授权的测试环境中使用下方的 `sudo` 命令。

```bash
# 基础演示：自动构建，展示 F1–F3，并验证 F4–F7
python3 scripts/run_demo.py

# 完整演示：正确性、进阶功能、五轮百万次 getpid 基准，允许跳过不可用的内核采集
python3 scripts/run_demo.py --full

# 严格验收：必须取得五轮内核 uprobe 对照数据并完成 A3 真实合流
sudo python3 scripts/run_demo.py --full --require-kernel --require-merge
```

若账号已具备两项采集权限，可省略 `sudo`。使用 `sudo` 时，构建和测试均以管理员身份执行，建议在独立的可信源码副本中运行，避免构建产物影响日常开发。

每次演示在 `artifacts/demo/` 下生成独立目录，包含一份 `report.md`、运行摘要和原始日志。F1–F3 展示入口字节、六个参数 `[1,2,3,4,5,6]`、整数返回值 `183`、浮点返回值 `4.00` 及事件配对。完整模式另保存逐轮基准和两路事件原始数据。失败返回非零退出码。

以上命令只验证本机架构。独立复测 A1 时，在 x86_64 和 ARM64 主机上分别执行 `python3 scripts/reproduce.py run`。若账号缺少内核采集权限，可在已获授权的测试环境中改用 `sudo python3 scripts/reproduce.py run`，以管理员身份执行严格验收和 UBSan 检查。结果合并步骤见[双机复测指南](docs/testing.md#在两台原生-linux-主机上复测)，云端复测见[双架构复测与报告下载](docs/testing.md#双架构复测与报告下载)。

**分项功能验证**

在项目根目录打开 Bash，按场景编号运行验证程序。以下以 F2 函数参数采集为例。

```bash
source demo/env.sh
ludp_case build
ludp_case list
ludp_case F2-1
ludp_case F2-2
```

[分项功能验证](docs/demo.md#15-分项功能验证)列出 22 个本地场景及预期结果，并说明 A1 双架构验证和 A3 内核事件合流的执行条件。[基准测试与同机对照](docs/testing.md#基准测试与同机对照)提供两批 `getpid` 基准测量、指标汇总和 uftrace 对照步骤。

### 6.3 独立评测与统计方法

```bash
make -C Proj40 -j4
make -C Proj40 check
python3 Proj40/evaluate.py --rounds 5 --iterations 1000000 \
  --output artifacts/validation
```

独立评测也会强制重建，结果写入 `artifacts/validation/<运行时间>/`，保留每轮构建与测试日志。

基准逐轮测量无探针、仅附加、用户态入口、用户态入口与返回、内核 uprobe 五种模式。各模式的额外开销取同轮单次成本与无探针基线之差的中位数。入口与返回模式按一次函数调用统计，每次调用产生两条事件。报告保留原始样本、事件丢失计数、各阶段耗时及完整清理延迟。

普通模式在内核对照不可用时记录 `SKIP`。严格模式要求完成内核 uprobe 对照和真实 ftrace 合流，任一缺失均判定失败。完整清理从移除探针开始，持续到入口字节校验完成且会话分离成功为止，耗时须低于 10 ms。测试配置及适用范围见[测试与量化验收规范](docs/testing.md)和[双架构测试工作流](.github/workflows/ci.yml)。

### 6.4 本地与云端测试结果

| 测试环境 | 架构 | 验证结果 |
| --- | --- | --- |
| 本地 Ubuntu 22.04.5 LTS | x86_64 | ✅ 严格验收 17/17 通过 |
| VirtualBox 虚拟机（Ubuntu 20.04） | x86_64 | ✅ 严格验收 17/17 通过 |
| 本地树莓派 4B（Debian 13） | ARM64 | ✅ 功能验证通过 |
| GitHub Actions（`ubuntu-24.04`） | x86_64 | ✅ [严格验收 17/17](docs/archive/current/x86_64/full/summary.json) 和 [UBSan 14/14](docs/archive/current/x86_64/ubsan/summary.json) 全部通过 |
| GitHub Actions（`ubuntu-24.04-arm`） | ARM64 | ✅ [严格验收 17/17](docs/archive/current/arm64/full/summary.json) 和 [UBSan 14/14](docs/archive/current/arm64/ubsan/summary.json) 全部通过 |

## 7. 遇到的主要问题和解决方法

| 问题 | 处理方法 | 验证依据与适用范围 |
| --- | --- | --- |
| 旧版头文件缺少 FSGSBASE 能力位定义，A3 无法匹配线程 ID | 仅在 x86_64 头文件缺少该宏时补充定义，运行时仍通过 `getauxval(AT_HWCAP2)` 判断内核是否允许使用该指令 | [Ubuntu 20.04 虚拟机验证结果](#64-本地与云端测试结果) |
| 覆盖入口可能拆分或改变原指令语义 | 完整解码与重定位；拒绝不支持的编码 | 解码负向用例及真实函数探测 |
| 重定位指令访问被入口补丁覆盖的数据 | 检查完整访问区间；拒绝 x86 SYSCALL、未建模 RIP 数据访问及重叠 ARM64 literal load | 指令边界回归；检查发生于安装阶段 |
| 不同探针覆盖同一恢复区间 | 预留完整区间，禁用后仍保留所有权；重叠返回 `EADDRINUSE` | API、生命周期、多探针回归，同址入口链仍可使用 |
| ARM64 非对齐回调可能跳至非法地址 | 安装及更新时先检查 4 字节对齐，返回 `EINVAL` | API 负向用例；回调套件分别核验对齐和执行权限 |
| 评测复用旧构建产物或覆盖历史结果 | 每轮强制重新构建并使用独立目录，分别验证两种内存复制策略的正确性 | 构建记录及每轮原始日志 |
| 信号停止与 syscall-stop 混淆 | TRACESYSGOOD、逐线程停止状态、暂存并转发真实信号 | 信号重入及暂停竞争回归 |
| PIE/无 section-header ELF 解析 | 结合映射与动态段定位符号 | ELF/API 测试；每个作业通过 8 次独立 exec 的双映射地址变化验证 |
| 回调破坏扩展向量现场 | XSAVE/XRSTOR；旧 CPU 回退 FXSAVE | AVX 条件回归；不支持 AMX tile |
| 清理时存在在途返回或回调 | 存在在途调用时拒绝清理，到达安全点后重试 | F4/A4 专项测试 |
| 完整清理延迟与内核对照缺项 | 优化 ptrace 等待，按 seccomp 状态选择可选大页提示；将完整清理和真实内核采集列为必测项 | 完整清理、内核对照、真实合流与 seccomp 回归 |

变更探针前需进入应用安全点。启用 `PTRACE_O_EXITKILL` 后，控制进程异常退出可能导致被跟踪目标终止。部署条件和故障处理见 [支持范围与限制](docs/limitations.md)。

## 8. 分工和协作

| 成员 | 主要职责 | 对应模块 |
| --- | --- | --- |
| 刘志钰（队长） | 进程控制、探针生命周期与整体集成 | `ludp.c`、`probes.c` |
| 迮泳瑞 | 指令重定位、符号解析与 ABI 现场保护 | `x86dec.c`、`aarch64.c`、`elf.c` 及两种架构的跳板代码 |
| 张向前 | 正确性验证、性能评测与演示文档 | 专项验证程序、评测脚本及 `docs/` |

项目使用公共 C API 对接控制、探针与验证模块，通过原生双架构测试统一检验集成结果。测试报告记录对应源码和执行环境。

## 9. 提交仓库目录和文件描述

```text
.
├── README.md                 # 项目说明、评审材料及复现入口
├── VERSION                   # 跨平台软件版本标识
├── Dockerfile                # Ubuntu 22.04 构建环境与离线复核入口
├── .dockerignore             # 限定 Docker 构建所需文件
├── Proj40/                   # C/汇编核心库、示例、测试与评测程序
│   ├── ludp.h                # 公共 API
│   ├── Makefile              # 构建、测试与演示目标
│   ├── probe_demo.c          # 真实动态库函数探针演示
│   └── README.md             # 源码文件职责
├── demo/                     # 分项功能验证、性能指标汇总与 uftrace 同机对照
├── scripts/                  # 演示、A3 事件合流与源码摘要
│   ├── run_demo.py           # 演示与验证执行程序
│   ├── reproduce.py          # 双架构复测、报告汇总与离线复核
│   ├── event_merge_demo.py   # 真实事件采集
│   ├── merge_events.py       # 用户态与内核事件合流
│   └── source_identity.py    # 版本与源码清单
├── docs/                     # 设计、接口、测试、限制与演示
│   ├── AI使用说明.md         # AI 工具、使用范围与结果核验
│   └── archive/current/      # 双架构归档报告、日志和原始样本
├── LICENSE                   # 源代码 MIT 许可证
├── test/github_report.py     # 按当前源码发起测试并下载汇总报告
└── .github/workflows/ci.yml  # x86_64、ARM64 原生验证及汇总
```

设计、接口、演示和验收说明收录于 [文档索引](docs/README.md)。`artifacts/` 和 `test/results/` 为本地输出，Git 忽略这两个目录。`docs/archive/current/` 保存随源码交付的最新总报告、日志及逐轮样本。

## 10. 比赛收获

1. **指令重定位需要结合实际入口验证。** 共享库示例用于核对参数和返回值。拒绝用例与真实 `libc` 函数用于检验入口长度和重定位限制。
2. **清理延迟应覆盖完整会话退出过程。** 将移除探针、恢复入口校验和释放会话映射纳入同一计时区间，可以反映调用方实际等待的时间。
3. **跨架构验证需要独立的寄存器检查。** x86_64 使用 AVX 用例，ARM64 使用固定宽度 SIMD 用例。两种架构通过相同的源码摘要关联测试结果。
