# LUDP 源码目录

本目录包含 x86_64 和 ARM64 后端、公共接口、功能验证程序、演示程序及性能评测工具。项目概述见[项目说明](../README.md)，设计与测试资料见[文档索引](../docs/README.md)。

## 构建与运行

以下命令均在仓库根目录执行。

```bash
make -C Proj40 -j4
make -C Proj40 check
python3 scripts/run_demo.py --correctness-only
python3 scripts/run_demo.py --full
```

上述命令在目标架构的原生 Linux 环境中执行。Makefile 根据 `$(CC) -dumpmachine` 选择 x86_64 或 AArch64 后端。交叉编译仅验证构建过程。切换架构或编译选项前应执行 `make -C Proj40 clean`。

`make check` 执行专项验证。`run_demo.py` 重新构建项目并保存运行报告。`--correctness-only` 执行功能与正确性检查，`--full` 增加五轮百万次基准及真实 ftrace 合流。以上命令可由普通用户运行。内核设施或采集权限不足时，完整演示允许将相关项标记为 `SKIP`。严格验收要求两项内核采集均通过，所需权限和 `sudo` 命令见[演示指南](../docs/demo.md#1-常用运行方式)。

构建输出 `libludp.a`，公共头文件为 [ludp.h](ludp.h)。调用方需使用同一版本头文件重新编译；接口及安全点要求见 [API 文档](../docs/api.md)。

## 文件职责

| 文件 | 职责 |
| --- | --- |
| `ludp.c`、`ludp.h`、`ludp_internal.h` | 进程控制、内存访问、事件消费、公共及内部接口 |
| `probes.c` | 探针注册、同地址入口链、开关与配置更新 |
| `elf.c` | ELF/ASLR 符号定位及目标架构检查 |
| `x86dec.c`、`aarch64.c` | 对应架构的指令检查、分支编码与重定位 |
| `trampoline.S`、`aarch64_trampoline.S` | 两套架构的参数采集、返回探针、现场保存与回调执行 |
| `validation_arch.h` | 验证程序共用的架构适配接口 |
| `instruction_validation.c` | x86_64 / ARM64 指令检查、重定位、位移边界及不支持的编码处理 |
| `probe_abi_validation.c` | 入口与返回事件、参数与 ABI 现场、递归、信号和事件缓冲 |
| `probe_lifecycle_validation.c` | 动态开关、移除、映射回收与在途返回保护 |
| `multiprobe_validation.c` | 16 个地址共存、同地址探针链和链重建 |
| `probe_extensions_validation.c` | 条件过滤、事件格式与配置热更新 |
| `callback_validation.c` | 目标进程内回调、现场恢复及在途调用保护 |
| `thread_signal_validation.c` | 已有线程、阻塞状态、线程退出及信号交付 |
| `api_contract_validation.c` | 公共 API 错误契约及主程序 ELF 符号解析 |
| `aslr_pie_validation.c` | 独立 exec 后的 PIE/动态库地址验证，以及探针生效时主线程和工作线程 exec 后的分离与重新附加 |
| `probe_demo.c` | 演示动态库函数的入口跳转、六参数采集及返回值捕获 |
| `event_stream_demo.c` | 固定 CPU 采集 libc getpid，导出带单调时间的 perf-script 风格事件 |
| `getpid_benchmark.c` | 百万次 getpid 的无探针、用户态探针与内核 uprobe 基准 |
| `probe_targets.c` | 整数、指针、浮点、递归、栈参数和信号等被探测函数 |
| `abi_state_sentinel.S` | 通用寄存器、RFLAGS、浮点状态及 red zone 哨兵 |
| `avx_state_sentinel.S` | x86_64 AVX 高半区现场恢复哨兵 |
| `abi_state_aarch64.S` | ARM64 X0–X30、SP、NZCV、FPCR/FPSR 与 Q0–Q31 状态哨兵 |
| `simd_state_aarch64.S` | ARM64 回调后的 Q0–Q31 高半区恢复哨兵 |
| `benchmark.py` | 统计基准样本，检查阈值并生成报告 |
| `evaluate.py` | 独立运行正确性检查与性能评测，支持版本对照 |
| `auto_tune.py` | 比较两种内存复制路径的实测性能 |
| `evaluation_support.py` | 独立评测与调优共用的构建、输出目录和日志管理 |

验证、演示及基准程序的可执行文件与源文件同名，省略 `.c` 后缀。`probe_targets.c` 构建为演示和验证使用的动态库 `libprobe_targets.so`。构建产物由 `make -C Proj40 clean` 清理。本机报告写入仓库根目录的 `artifacts/`。

## 原生双架构验证

[双架构复测](../docs/testing.md#双架构复测与报告下载)在两种原生架构上分别执行严格模式和 UBSan 正确性检查。[赛题验收总报告](../docs/archive/current/report.md)记录被测版本、执行环境、逐项结论及原始样本。后端实现及适用条件见[系统设计](../docs/architecture.md)与[适用范围与限制](../docs/limitations.md)。
