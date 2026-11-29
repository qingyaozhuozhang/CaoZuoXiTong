# 原始测试报告

本目录保存与当前 `main` 对应的原生测试证据。评审入口只指向 [`current/`](current/)；较早运行统一收纳在 [`history/`](history/README.md)，不作为当前功能或性能结论。

## 当前结果：2026-11-29 17:39

软件版本 `1.1.0-dev`；运行 [`46248446168 / attempt 1`](https://github.com/qingyaozhuozhang/CaoZuoXiTong/actions/runs/46248446168)，完成于 2026-11-29 17:39:39，下载并固化于同日 20:06:02（UTC+8）。被测提交为 `main@b3eb800f6008a616c3b1c66cb9bc3ff93fe2649c`，四个作业的源码摘要均为 `1faff5389e78f65eea2877dbe6382fd0af3fc82c70302e1361b5bc533ffd2815`，构建前后源码未变化。

[双架构汇总](current/report.md) · [运行与产物清单](current/latest.json) · [完整性清单](current/SHA256SUMS)

| 架构 | 完整验证 | UBSan 正确性验证 |
| --- | --- | --- |
| x86_64 | [20 PASS / 0 FAIL / 0 SKIP](current/x86_64/full/ci/20261129-173909-754576/report.md) | [17 PASS / 0 FAIL / 3 SKIP](current/x86_64/ubsan/ci/20261129-173915-015263/report.md) |
| ARM64 | [20 PASS / 0 FAIL / 0 SKIP](current/arm64/full/ci/20261129-173910-701645/report.md) | [17 PASS / 0 FAIL / 3 SKIP](current/arm64/ubsan/ci/20261129-173910-027446/report.md) |

两个 full 作业均完成真实内核 uprobe 对照、A3 ftrace 合流和全部性能门禁，无权限跳过或前置失败。UBSan 的 3 项 SKIP 是正确性模式按设计不重复执行性能、内核对照和真实合流；这些结果由相同源码摘要的 full 作业提供。单架构报告中的 A1 需联合另一架构判定，本轮两套原生结果共同支持 A1。

## 专项证据

| 架构 | getpid 性能报告与样本 | A3 真实合流报告与事件 | Runner 环境与内核预检 |
| --- | --- | --- | --- |
| x86_64 | [报告](current/x86_64/full/ci/20261129-173909-754576/benchmark/benchmark.md) · [样本](current/x86_64/full/ci/20261129-173909-754576/benchmark/benchmark.json) | [报告](current/x86_64/full/ci/20261129-173909-754576/event-merge/report.md) · [事件](current/x86_64/full/ci/20261129-173909-754576/event-merge/) | [环境](current/x86_64/full/runner/environment.log) · [预检](current/x86_64/full/runner/uprobe-check.log) |
| ARM64 | [报告](current/arm64/full/ci/20261129-173910-701645/benchmark/benchmark.md) · [样本](current/arm64/full/ci/20261129-173910-701645/benchmark/benchmark.json) | [报告](current/arm64/full/ci/20261129-173910-701645/event-merge/report.md) · [事件](current/arm64/full/ci/20261129-173910-701645/event-merge/) | [环境](current/arm64/full/runner/environment.log) · [预检](current/arm64/full/runner/uprobe-check.log) |

逐项功能结论、统计方法和支持边界分别见[测试规范](../testing.md)、[系统设计](../architecture.md)和[限制说明](../limitations.md)。

## 完整性校验

当前归档包含 **104 个原始文件**，内容取自本次同步结果；同步工具的本地目录标记未纳入归档。仓库根目录通过 `.gitattributes` 将源码、文档和文本证据统一固定为 LF，`SHA256SUMS` 也按该仓库规范生成，避免 Windows 检出时换行转换破坏哈希。

在仓库根目录执行：

```bash
(cd docs/archive/current && sha256sum --check SHA256SUMS)
```

`SHA256SUMS` 覆盖除清单自身外的全部 104 个文件。`latest.json` 记录运行、提交、下载时间和四个产物摘要，各作业 `summary.json` 记录软件版本、源码清单、构建环境和逐步退出状态。

## 历史材料

历史运行已按运行号统一命名并收纳在 [`history/`](history/README.md)。历史材料仅用于追踪修复过程；任何历史 PASS、FAIL、SKIP 或性能数字都不能替代本页 `current/` 的当前结论。
