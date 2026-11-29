# LUDP 源码目录

项目介绍和功能状态见 [仓库 README](../README.md)，正式技术文档统一位于 [docs](../docs/README.md)。本目录保留 x86_64 / ARM64 核心实现、功能验证程序、演示与性能评测入口。

## 构建与运行

从仓库根目录执行：

```bash
make -C Proj40 -j4
make -C Proj40 check
python3 scripts/run_demo.py --correctness-only
python3 scripts/run_demo.py --full
```

上述命令在对应架构的原生 Linux 上执行。Makefile 根据 `$(CC) -dumpmachine` 选择 x86_64 或 AArch64 后端；交叉编译用于构建检查，不能代替原生运行。切换架构或手工改变编译选项前先运行 `make -C Proj40 clean`。

`make check` 运行专项验证；`run_demo.py` 强制重建并保存报告。`--correctness-only` 用于功能与正确性检查，`--full` 另包含五轮百万次基准和 A3 真实合流；普通本地模式的内核设施缺失会显式标记 `SKIP`，严格验收命令和权限条件见 [演示指南](../docs/demo.md)。

构建输出 `libludp.a`，公共头文件为 [ludp.h](ludp.h)。调用方需使用同一版本头文件重新编译；接口及安全点要求见 [API 文档](../docs/api.md)。

## 文件职责

| 文件 | 职责 |
| --- | --- |
| `ludp.c`、`ludp.h`、`ludp_internal.h` | 进程控制、内存访问、事件消费、公共及内部接口 |
| `probes.c` | 探针注册、同地址入口链、开关与配置更新 |
| `elf.c` | ELF/ASLR 符号定位及目标架构检查 |
| `x86dec.c`、`aarch64.c` | 对应架构的指令检查、分支编码与重定位 |
| `trampoline.S`、`aarch64_trampoline.S` | 两套架构的参数采集、返回探针、现场保存与回调执行 |
| `probe_demo.c`、`probe_targets.c` | 真实动态库函数探针演示及目标函数 |
| `*_validation.c`、`validation_arch.h` | 功能、ABI、线程和错误路径验证；架构适配辅助函数 |
| `*_sentinel.S`、`abi_state_aarch64.S`、`simd_state_aarch64.S` | 对应架构的寄存器状态哨兵 |
| `getpid_benchmark.c`、`benchmark.py` | 百万次 getpid 标准基准及原始报告 |
| `event_stream_demo.c` | 导出真实用户态事件，配合 `scripts/event_merge_demo.py` 验证 A3 内核事件合流 |
| `benchmark_validation.py` | 离线检查性能门禁，拒绝缺失/重复样本、非法数值及不完整清理 |
| `evaluate.py` | 正确性与性能统一验收、版本结果对照 |
| `auto_tune.py` | tracer 侧批量内存复制路径对照调优 |
| `evaluation_support.py`、`evaluation_validation.py` | 评测重建与独立结果目录、失败证据和配置保护回归 |

使用 `make -C Proj40 clean` 清理可再生成的二进制。本机报告写入仓库根目录 `artifacts/`；与 `Proj40/` 同级的 `test/` 功能包将 GitHub 结果下载至本地缓存 `test/results/`；随仓库交付的当前原始验证报告位于 [报告归档](../docs/archive/README.md)。

## 程序命名与职责

程序按实际功能命名，验证程序统一使用 `_validation` 后缀，x86_64 汇编状态检查使用 `_sentinel` 后缀，ARM64 专用版本使用 `_aarch64` 后缀。赛题编号保留在需求矩阵和运行输出中，便于对应评审条目。

| 源文件 / 可执行程序 | 内容 |
| --- | --- |
| `instruction_validation.c` / `instruction_validation` | x86_64 / ARM64 指令检查、重定位、位移边界及不支持编码拒绝 |
| `probe_abi_validation.c` / `probe_abi_validation` | 入口/返回事件、参数与 ABI 现场、递归、信号和事件缓冲 |
| `probe_lifecycle_validation.c` / `probe_lifecycle_validation` | 动态开关、移除、映射回收与在途返回保护 |
| `multiprobe_validation.c` / `multiprobe_validation` | 16 个地址共存、同地址探针链和链重建 |
| `probe_extensions_validation.c` / `probe_extensions_validation` | 条件过滤、事件格式与配置热更新 |
| `callback_validation.c` / `callback_validation` | 目标进程内回调、现场恢复与忙时保护 |
| `thread_signal_validation.c` / `thread_signal_validation` | 已有线程、阻塞状态、线程退出及信号交付 |
| `api_contract_validation.c` / `api_contract_validation` | 公共 API 错误契约及主程序 ELF 符号解析 |
| `aslr_pie_validation.c` / `aslr_pie_validation` | 独立 exec 后的 PIE/动态库地址验证，以及探针生效时主线程和工作线程 exec 后的分离与重新附加 |
| `probe_demo.c` / `probe_demo` | 可读的动态库函数入口、六参数与返回值演示 |
| `event_stream_demo.c` / `event_stream_demo` | 固定 CPU 采集 libc getpid，导出带单调时间的 perf-script 风格事件 |
| `getpid_benchmark.c` / `getpid_benchmark` | 百万次 getpid 的无探针、用户态探针与内核 uprobe 基准 |
| `probe_targets.c` / `libprobe_targets.so` | 整数、指针、浮点、递归、栈参数和信号等被探测函数 |
| `abi_state_sentinel.S` | 通用寄存器、RFLAGS、浮点状态及 red zone 哨兵 |
| `avx_state_sentinel.S` | x86_64 AVX 高半区现场恢复哨兵 |
| `abi_state_aarch64.S` | ARM64 X0–X30、SP、NZCV、FPCR/FPSR 与 Q0–Q31 状态哨兵 |
| `simd_state_aarch64.S` | ARM64 回调后的 Q0–Q31 高半区恢复哨兵 |

`make -C Proj40 test` 保留为 `check` 的兼容别名，不生成以 `test` 命名的程序。包含性能与真实合流的完整流程由 `run_demo.py --full` 提供。

## 原生双架构验证

[CI 工作流](../.github/workflows/ci.yml) 在 x86_64 与 ARM64 原生 Runner 上分别执行严格 full 和 UBSan。最近结果与验证范围统一见 [测试规范](../docs/testing.md#6-当前实测结果与固定材料)，原始材料见 [报告归档](../docs/archive/README.md)。不在源码目录重复维护性能数字或历史通过结论。

GitHub 登录及常用下载命令见 [test 功能包说明](../test/README.md)；下载后直接读取 `test/results/report.md`，无需 `git pull`。跨架构实现与支持边界见 [系统设计](../docs/architecture.md) 和 [限制说明](../docs/limitations.md)。
