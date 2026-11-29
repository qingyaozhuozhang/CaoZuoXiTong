# LUDP 双架构 CI 验证汇总报告

项目版本：`1.1.0-dev`。

源码内容摘要（SHA-256）：`c01b9eaec543a256e30a24ddb6959fa7474d69fa6b665c4a1552ce43434d9644`。

运行：[46245153184 / attempt 1](https://github.com/qingyaozhuozhang/CaoZuoXiTong/actions/runs/46245153184)；GitHub 结论：**success**。

本目录整体替换上一次结果；缺失报告不会沿用旧文件。

| 作业 | 结果 |
| --- | --- |
| x86_64 / ubsan | success |
| x86_64 / full | success |
| arm64 / full | success |
| arm64 / ubsan | success |

## 报告入口

| 架构 | 验证配置 | 报告校验 | 功能、正确性与性能验证报告 |
|---|---|---|---|
| x86_64 | full | PASS | [查看报告](x86_64/full/ci/20261129-165920-468992/report.md) |
| x86_64 | ubsan | PASS | [查看报告](x86_64/ubsan/ci/20261129-165923-309847/report.md) |
| arm64 | full | PASS | [查看报告](arm64/full/ci/20261129-165921-782184/report.md) |
| arm64 | ubsan | PASS | [查看报告](arm64/ubsan/ci/20261129-165922-296369/report.md) |

各架构目录保留上传内容：`ci/<运行时间>/report.md`、`summary.json`、原始日志与 `runner/environment.log`。

专项报告：`benchmark/benchmark.md` 为 getpid 探针性能基准；`event-merge/report.md` 为 A3 用户态与内核事件合流验证。F1–F7、A1–A5 的检查范围与跳过项见各作业主报告，不能仅凭基准报告判断全部功能完成。

## 附录：采集来源

Git 提交：`18fc3e371aad0e35e6bacd0ef578b507825f9134`；分支：`test`。这些字段仅用于核对下载来源，不作为项目版本。
版本与源码摘要取自下载的报告，不使用本机当前 VERSION 为历史结果补写版本。
