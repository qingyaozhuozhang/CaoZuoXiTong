# 双架构验证报告

本页提供随作品交付的 x86_64 和 ARM64 原生验证结果。报告以被测提交和源码摘要标识，便于在检出目录或源码包中复核。

## 2026-11-29 双架构验证

验证完成于 2026-11-29 17:39:39（UTC+8），覆盖版本 `1.1.0-dev` 和提交 `b3eb800f6008a616c3b1c66cb9bc3ff93fe2649c`。四个作业在构建前后的源码摘要均为 `1faff5389e78f65eea2877dbe6382fd0af3fc82c70302e1361b5bc533ffd2815`。运行来源见 [GitHub Actions 46248446168（第 1 次尝试）](https://github.com/qingyaozhuozhang/CaoZuoXiTong/actions/runs/46248446168)。

[双架构汇总](current/report.md) · [运行与产物清单](current/latest.json) · [完整性清单](current/SHA256SUMS)

| 架构 | 完整验证 | UBSan 正确性验证 |
| --- | --- | --- |
| x86_64 | [20 PASS / 0 FAIL / 0 SKIP](current/x86_64/full/ci/20261129-173909-754576/report.md) | [17 PASS / 0 FAIL / 3 SKIP](current/x86_64/ubsan/ci/20261129-173915-015263/report.md) |
| ARM64 | [20 PASS / 0 FAIL / 0 SKIP](current/arm64/full/ci/20261129-173910-701645/report.md) | [17 PASS / 0 FAIL / 3 SKIP](current/arm64/ubsan/ci/20261129-173910-027446/report.md) |

表中统计的是各作业的执行步骤。两个 full 作业均完成真实内核 uprobe 对照、A3 ftrace 合流和性能阈值检查。UBSan 配置专用于正确性检查，其三项 `SKIP` 对应上述三项测试。A1 依据两套同源码的原生架构报告联合判定。

## 专项证据

| 架构 | getpid 性能报告与样本 | A3 真实合流报告与事件 | Runner 环境与内核预检 |
| --- | --- | --- | --- |
| x86_64 | [报告](current/x86_64/full/ci/20261129-173909-754576/benchmark/benchmark.md) · [样本](current/x86_64/full/ci/20261129-173909-754576/benchmark/benchmark.json) | [报告](current/x86_64/full/ci/20261129-173909-754576/event-merge/report.md) · [事件](current/x86_64/full/ci/20261129-173909-754576/event-merge/) | [环境](current/x86_64/full/runner/environment.log) · [预检](current/x86_64/full/runner/uprobe-check.log) |
| ARM64 | [报告](current/arm64/full/ci/20261129-173910-701645/benchmark/benchmark.md) · [样本](current/arm64/full/ci/20261129-173910-701645/benchmark/benchmark.json) | [报告](current/arm64/full/ci/20261129-173910-701645/event-merge/report.md) · [事件](current/arm64/full/ci/20261129-173910-701645/event-merge/) | [环境](current/arm64/full/runner/environment.log) · [预检](current/arm64/full/runner/uprobe-check.log) |

逐项功能结论、统计方法和支持边界分别见[测试规范](../testing.md)、[系统设计](../architecture.md)和[限制说明](../limitations.md)。

## 完整性校验

`SHA256SUMS` 覆盖 104 个归档文件。源码和文本证据使用 LF 换行，Git 检出时遵循仓库的 `.gitattributes`。核对被测源码可在仓库根目录运行 `python3 scripts/source_identity.py`，并将输出的 SHA-256 与本页记录比对。

在仓库根目录执行：

```bash
(cd docs/archive/current && sha256sum --check SHA256SUMS)
```

`latest.json` 记录运行、提交、下载时间和四项产物摘要。各作业的 `summary.json` 记录软件版本、源码清单、构建环境和步骤退出状态。

## 历史材料

开发过程的原始验证记录见 [历史材料索引](history/README.md)。
