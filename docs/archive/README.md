# 原始测试报告

本目录保存固定的原生测试证据，供离线复核。最新一轮双架构完整验证和 UBSan 正确性验证均通过，前轮失败材料保留用于核对修复过程。

## 当前结果：2026-11-29 16:59

软件版本 `1.1.0-dev`；运行 `46245153184 / attempt 1`，完成于 2026-11-29 16:59:48，下载于同日 17:01:45（UTC+8）。四作业的 42 个源码文件一致，构建前后未变化，源码工作区干净，下载无缺失或警告。

[双架构汇总](reports/2026-11-29-1659/report.md) · [运行与产物清单](reports/2026-11-29-1659/latest.json)

| 架构 | 完整验证 | UBSan 正确性验证 |
| --- | --- | --- |
| x86_64 | [20 PASS / 0 FAIL / 0 SKIP](reports/2026-11-29-1659/x86_64/full/ci/20261129-165920-468992/report.md) | [17 PASS / 0 FAIL / 3 SKIP](reports/2026-11-29-1659/x86_64/ubsan/ci/20261129-165923-309847/report.md) |
| ARM64 | [20 PASS / 0 FAIL / 0 SKIP](reports/2026-11-29-1659/arm64/full/ci/20261129-165921-782184/report.md) | [17 PASS / 0 FAIL / 3 SKIP](reports/2026-11-29-1659/arm64/ubsan/ci/20261129-165922-296369/report.md) |

前轮 ARM64 回调用例的错误断言已修复，本轮普通构建与 UBSan 回调套件均通过，日志为 [full](reports/2026-11-29-1659/arm64/full/ci/20261129-165921-782184/10-callback.log) / [UBSan](reports/2026-11-29-1659/arm64/ubsan/ci/20261129-165922-296369/10-callback.log)。本轮两架构均实际完成性能、内核 uprobe 对照和 A3 真实事件合流，无权限跳过或前置失败阻断。逐项功能结论见 [测试规范](../testing.md#6-当前实测结果与固定材料)。

本次完整流程的专项证据：

| 架构 | getpid 性能报告与原始样本 | A3 真实合流报告与事件 | Runner 环境与内核预检 |
| --- | --- | --- | --- |
| x86_64 | [报告](reports/2026-11-29-1659/x86_64/full/ci/20261129-165920-468992/benchmark/benchmark.md) · [样本](reports/2026-11-29-1659/x86_64/full/ci/20261129-165920-468992/benchmark/benchmark.json) | [报告](reports/2026-11-29-1659/x86_64/full/ci/20261129-165920-468992/event-merge/report.md) · [事件](reports/2026-11-29-1659/x86_64/full/ci/20261129-165920-468992/event-merge/) | [环境](reports/2026-11-29-1659/x86_64/full/runner/environment.log) · [预检](reports/2026-11-29-1659/x86_64/full/runner/uprobe-check.log) |
| ARM64 | [报告](reports/2026-11-29-1659/arm64/full/ci/20261129-165921-782184/benchmark/benchmark.md) · [样本](reports/2026-11-29-1659/arm64/full/ci/20261129-165921-782184/benchmark/benchmark.json) | [报告](reports/2026-11-29-1659/arm64/full/ci/20261129-165921-782184/event-merge/report.md) · [事件](reports/2026-11-29-1659/arm64/full/ci/20261129-165921-782184/event-merge/) | [环境](reports/2026-11-29-1659/arm64/full/runner/environment.log) · [预检](reports/2026-11-29-1659/arm64/full/runner/uprobe-check.log) |

UBSan 的 3 项 SKIP 来自正确性模式的既定分工：性能、内核对照和真实合流由同源码的 full 作业提供证据。单架构需求表中的 A1 需联合另一架构判定；本轮两架构源码清单一致且原生验证均通过，组成 A1 双架构验收证据。

## 完整性校验

本次归档包含 **104 个原始文件**，逐字节复制自 `test/results/`。同步工具的目录标记不属于报告，未纳入归档。原始报告、JSON、样本和结论不作改写；前轮失败归档保留原样。

在仓库根目录执行：

```bash
(cd docs/archive/reports/2026-11-29-1659 && sha256sum --check SHA256SUMS)
```

[SHA256SUMS](reports/2026-11-29-1659/SHA256SUMS) 核验文件内容；报告的源码清单用于核对被测代码。下载目录下次同步会被替换，本归档保持固定。

## 历史对照

以下材料保留生成时的目录名与内容，只作历史对照；目录中的提交标识不作为软件版本。

| 日期 | 结果与用途 | 原始材料 |
| --- | --- | --- |
| 2026-11-29，13:31 | ARM64 回调用例失败，性能、内核对照和真实合流被阻断；保留修复前证据 | [汇总](reports/2026-11-29/report.md) · [清单](reports/2026-11-29/SHA256SUMS) |
| 2026-11-28 | 双架构 full / UBSan 全部通过的前序基线；包含完整清理、内核对照和真实合流 | [汇总](reports/LUDP-VAL-20261128-01/report.md) · [清单](reports/LUDP-VAL-20261128-01/SHA256SUMS) |
| 2026-11-27，后轮 | 双架构严格验收的前序基线 | [汇总](reports/2026-11-27-b3988f8/report.md) · [清单](reports/2026-11-27-b3988f8/SHA256SUMS) |
| 2026-11-27，早轮 | 缺少真实内核对照、A3 合流及连续完整清理门禁，不能替代严格验收 | [汇总](reports/2026-11-27-3ffd736/report.md) · [清单](reports/2026-11-27-3ffd736/SHA256SUMS) |

性能统计方法见 [测试规范](../testing.md)，适用范围见 [支持范围与限制](../limitations.md)。
