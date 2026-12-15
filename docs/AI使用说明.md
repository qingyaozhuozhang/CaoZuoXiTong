# AI 使用说明

**项目**　proj40 轻量级用户态动态探针（LUDP）

**参赛队伍**　新疆大学・在线求偶等她入队

## 1. 模型与版本

表格

| 模型 | 版本号 |
| --- | --- |
| DeepSeek | [V4.1-Flash-1214](https://api-docs.deepseek.com/zh-cn/updates/) |
| GPT | [6.3 Astra](https://openai.com/products/release-notes/) |
| Gemini | [4 Neon](https://blog.google/innovation-and-ai/models-and-research/gemini-models/introducing-gemini-4-neon/) |

表中版本号引自公开发布记录，仅供型号对照，不作为项目各次会话的版本记录。

## 2. 使用方式与成果核验

本队在项目开发中使用了 DeepSeek、GPT、Gemini。下表列出能够对应到具体修改和验证结果的使用案例，并标明各模型分工：

表格

| 使用工具 | 项目问题 | 各模型分工 | 采纳的修改 | 核验结果 |
| --- | --- | --- | --- | --- |
| GPT、DeepSeek | ARM64 回调跳板地址合法性校验逻辑不完善，对齐约束与权限检查耦合在一起，负向用例判定模糊 | GPT：分析回调触发日志，梳理两类错误的表现特征，给出测试拆分思路；DeepSeek：核对 AAPCS64 规范，明确 ARM64 指令对齐硬性要求，辅助区分地址对齐错误与内存访问权限错误 | 拆分回调验证用例，将[callback_validation.c](../Proj40/callback_validation.c)分为地址对齐检查、执行权限检查两个独立用例，分别验证错误返回 | [测试日志](archive/current/arm64/full/10-callback.log)显示，两项分别返回 `EINVAL` 和 `EACCES`，原有基础配置不变 |
| GPT、Gemini | 双架构自动化测试脚本对严格模式、UBSan 测试项边界划分不清，部分必测项被误标记为跳过 | GPT：梳理整套验收流程，区分功能测试、UBSan 未定义行为检查、严格模式专项验收的范围；Gemini：梳理 x86_64、ARM64 双架构测试差异，整理严格模式强制项清单（百万次基准、内核 uprobe 对照、ftrace 事件合流） | 修订[reproduce.py](../scripts/reproduce.py)内测试清单与汇总统计逻辑，锁定严格模式必测内容，避免误跳过 | [双架构总报告](archive/current/report.md)显示，两种架构均通过严格模式 17 项检查和 UBSan 14 项检查 |
| GPT、DeepSeek | 跨仓库 CI 复测流程依赖人工上传源码、手动下载报告，存在本机配置、历史文件混入交付包的风险 | DeepSeek：设计安全复测方案，给出源码快照过滤规则，规避敏感信息泄露；GPT：编写 GitHub Actions 工作流与结果同步脚本，实现自动上传快照、拉取校验报告 | 编写[ci.yml](../.github/workflows/ci.yml)、[github_report.py](../test/github_report.py)，搭建自动化复测链路，自动过滤无关本地文件 | 核对[上传清单](testing.md)，确认交付快照不含本机配置、历史测试记录以及已下载报告 |
| GPT、Gemini | 性能汇总报告仅保留统计结果，缺少原始事件数据，无法复算探针开销、复现用户态与内核事件合流过程 | Gemini：设计离线复核算法，定义开销基线计算方式、两路事件时序合并规则；GPT：实现离线复核代码，从原始日志重建事件流、重算探针增量开销 | 在[reproduce.py](../scripts/reproduce.py)中增加离线复核模块，逐轮对照基线计算开销，重建事件合流结果 | 在解压后的源码包中独立执行复核脚本，重算结果与归档 [summary.json](archive/current/summary.json) 一致 |
| GPT、DeepSeek、Gemini | 测试文档、演示指南中的运行命令、报告输出路径、模式名称不一致，复现流程容易出错 | GPT：起草文档修订内容；DeepSeek：统一技术术语、命令行参数规范；Gemini：完整走一遍复现流程，校验文档逻辑连贯性 | 统一文档内运行模式名称、报告路径，修正示例命令、文档内引用链接，更新 testing.md、demo.md | [测试规范](testing.md)与[演示指南](demo.md)表述统一，源码包内文档链接校验全部通过 |

## 3. 团队职责与验收依据

本队依据赛题确定功能范围、目标架构和验收标准，并根据实测结果提出修改要求。成员职责见[分工和协作](../README.md#8-%E5%88%86%E5%B7%A5%E5%92%8C%E5%8D%8F%E4%BD%9C)。

功能结论以 x86_64 和 ARM64 原生测试的退出状态和运行日志为依据。性能数据来自每种模式 5 轮、每轮 100 万次 `getpid` 调用的原始样本。离线复核用于检验归档数据与报告的一致性。

本队对提交作品的正确性、完整性和原创性承担责任，并遵守赛事学术诚信要求、AI 工具使用条款及第三方许可协议。项目许可与引用来源见[项目调研与知识产权说明](../README.md#2-%E6%AF%94%E8%B5%9B%E9%A2%98%E7%9B%AE%E5%88%86%E6%9E%90%E5%92%8C%E7%9B%B8%E5%85%B3%E8%B5%84%E6%96%99%E8%B0%83%E7%A0%94)。