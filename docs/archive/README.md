# 原始测试报告

本目录保存固定的原生测试证据，供离线复核。最近一次运行包含失败结果；本文区分最近结果与历史通过记录，不将历史结果视为修复后验收通过。

## 最近结果：2026-11-29

软件版本 `1.1.0-dev`；运行 `46229472040 / attempt 1`，完成于 2026-11-29 13:31，下载于同日 15:45（UTC+8）。四作业的 42 个源码文件一致，构建前后未变化，下载无缺失或警告。

[双架构汇总](reports/2026-11-29/report.md) · [运行与产物清单](reports/2026-11-29/latest.json)

| 架构 | 完整验证 | UBSan 正确性验证 |
| --- | --- | --- |
| x86_64 | [20 PASS / 0 FAIL / 0 SKIP](reports/2026-11-29/x86_64/full/ci/20261129-133105-349359/report.md) | [17 PASS / 0 FAIL / 3 SKIP](reports/2026-11-29/x86_64/ubsan/ci/20261129-133100-200161/report.md) |
| ARM64 | [16 PASS / 1 FAIL / 3 SKIP](reports/2026-11-29/arm64/full/ci/20261129-133102-817332/report.md) | [16 PASS / 1 FAIL / 3 SKIP](reports/2026-11-29/arm64/ubsan/ci/20261129-133102-286333/report.md) |

ARM64 两组均在回调套件失败，日志为 [full](reports/2026-11-29/arm64/full/ci/20261129-133102-817332/10-callback.log) / [UBSan](reports/2026-11-29/arm64/ubsan/ci/20261129-133102-286333/10-callback.log)。完整模式的性能、内核对照和真实 A3 合流被正确性门禁阻止执行，不能计为通过。失败原因、修复及逐项功能结论见 [测试规范](../testing.md#6-当前实测结果与固定材料)。

本次 x86_64 完整流程的专项证据：

- [getpid 性能报告](reports/2026-11-29/x86_64/full/ci/20261129-133105-349359/benchmark/benchmark.md) · [原始样本](reports/2026-11-29/x86_64/full/ci/20261129-133105-349359/benchmark/benchmark.json)。
- [A3 真实合流报告](reports/2026-11-29/x86_64/full/ci/20261129-133105-349359/event-merge/report.md) · [原始事件](reports/2026-11-29/x86_64/full/ci/20261129-133105-349359/event-merge/)。
- [Runner 环境](reports/2026-11-29/x86_64/full/runner/environment.log) · [内核 uprobe 预检](reports/2026-11-29/x86_64/full/runner/uprobe-check.log)。

UBSan 按正确性模式不执行性能、内核对照和真实合流，由同源码的 full 提供证据。单架构需求表中的 A1 需联合另一架构判定；本轮 ARM64 有失败，不能仅凭两种 Runner 都启动就认定 A1 完整验收通过。

## 完整性校验

本次归档包含 **93 个原始文件**，逐字节复制自 `test/results/`，包括失败作业日志。同步工具的目录标记不属于报告，未纳入归档。原始报告、JSON、样本和失败结论不作改写。

在仓库根目录执行：

```bash
(cd docs/archive/reports/2026-11-29 && sha256sum --check SHA256SUMS)
```

[SHA256SUMS](reports/2026-11-29/SHA256SUMS) 核验文件内容；报告的源码清单用于核对被测代码。下载目录下次同步会被替换，本归档保持固定。新修复需要新的测试结果。

## 历史对照

以下材料保留生成时的目录名与内容，只作历史对照；目录中的提交标识不作为软件版本。

| 日期 | 结果与用途 | 原始材料 |
| --- | --- | --- |
| 2026-11-28 | 最近一次双架构 full / UBSan 全部通过的基线；包含完整清理、内核对照和真实合流 | [汇总](reports/LUDP-VAL-20261128-01/report.md) · [清单](reports/LUDP-VAL-20261128-01/SHA256SUMS) |
| 2026-11-27，后轮 | 双架构严格验收的前序基线 | [汇总](reports/2026-11-27-b3988f8/report.md) · [清单](reports/2026-11-27-b3988f8/SHA256SUMS) |
| 2026-11-27，早轮 | 缺少真实内核对照、A3 合流及连续完整清理门禁，不能替代严格验收 | [汇总](reports/2026-11-27-3ffd736/report.md) · [清单](reports/2026-11-27-3ffd736/SHA256SUMS) |

性能统计方法见 [测试规范](../testing.md)，适用范围见 [支持范围与限制](../limitations.md)。
