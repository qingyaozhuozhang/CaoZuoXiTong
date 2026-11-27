# 赛事提交说明

`main` 保存提交至赛事 GitLab 仓库的源码与材料。开发阶段使用 GitHub 提供原生双架构运行环境；源码获取、构建、演示和报告阅读不依赖 GitHub 账户、代理或下载工具。

## 1. 交付内容

| 目录或文件 | 交付用途 |
| --- | --- |
| [README.md](../README.md) | 按设计赛道十章大纲组织的项目说明 |
| [Proj40/](../Proj40/README.md) | x86_64 / ARM64 核心库、演示、验证程序与性能基准 |
| [scripts/](../scripts/) | 一键演示、真实事件采集与合流、离线验证 |
| [docs/](README.md) | 需求、架构、API、测试、限制与演示文档 |
| [docs/archive/](archive/README.md) | 已复核的本轮双架构原始报告、环境、样本与校验清单 |
| [.github/workflows/ci.yml](../.github/workflows/ci.yml) | 可选 GitHub 镜像回归配置，便于维护者复测 |
| [.gitignore](../.gitignore) | 排除本地构建物、缓存、运行结果和开发工具包 |

开发用 `test/` 同步工具包保留在开发分支，不属于赛事交付。工作区已有的工具与下载文件可继续留在本机，`main` 的忽略规则防止它们进入提交。`artifacts/` 为本地运行输出，也不纳入提交。固定归档只保留本轮 `b3988f8` 的完整证据，前序开发报告由开发分支保留。

## 2. 获取材料后的复现入口

从赛事 GitLab 仓库获取源码后，在仓库根目录执行。环境要求为原生 Linux x86_64 或 ARM64、GCC、GNU make、glibc、Python 3.9+，并允许跟踪自行启动的子进程。

```bash
# 基础功能演示：自动构建并展示参数、返回值和 F4–F7
python3 scripts/run_demo.py

# 完整验证：正确性、进阶功能、性能与实际事件合流
python3 scripts/run_demo.py --full
```

完整模式在内核设施或权限缺失时记录 `SKIP`。进行三组性能对照和 A3 实测验收时，在具备 perf uprobe 与 tracefs instance 权限的环境使用：

```bash
python3 scripts/run_demo.py --full --require-kernel --require-merge
```

程序输出本次报告路径，结果保存在 `artifacts/demo/<运行时间>/`。各架构分别运行同一流程；单架构成功不能替代 A1 的双架构验证。UBSan 配置、预期输出与失败复核见 [演示指南](demo.md) 和 [测试规范](testing.md)。

只阅读已有证据时，直接打开 [验证报告归档](archive/README.md)。其中报告、日志、性能样本和原始事件均随仓库保存，可离线复核。

## 3. GitLab 交付与 GitHub 验证来源

两者承担不同职责：赛事 GitLab 保存交付版本；GitHub Actions 是已归档测试的执行平台。原始报告中的 GitHub 地址、开发提交号、`test` 分支名和 Runner 路径是来源记录，保留原文，不替换成未实际运行过的 GitLab 信息。

`.github/workflows/ci.yml` 仅供 GitHub 镜像回归使用，包含 x86_64 / ARM64 的 full 与 UBSan 四个作业；它不在 GitLab 自动执行。仓库未配置 `.gitlab-ci.yml`。如需赛事 GitLab 自动回归，应先确认可用 Runner 的架构、执行方式及 ptrace/perf/tracefs 权限，再接入同一套验证命令；仅更换文件名不能迁移运行环境。

## 4. 提交版本与实测版本

固定证据来自开发提交 `b3988f82b2108ce99bdd192855b367483477bde8`、Actions 运行 `45958959682 / attempt 1`。四个作业的原始源码指纹一致，证据文件保持原样。

赛事整理基于开发分支 `acd728d`：保留已验证的核心实现、演示与验证脚本，调整文档、交付目录和 GitHub 工作流。归档记录的 37 个文件中，36 个实现、构建和脚本文件内容保持一致；`.github/workflows/ci.yml` 去除了开发同步工具包的编译检查与离线验证步骤，项目功能、UBSan、性能和真实合流步骤保留。

因此，既有数据支持对应源码与环境下的验证结论，不能表述为赛事整理后的新提交已经完成另一轮双架构 CI。赛事仓库的提交号可能不同于开发提交号，复核时应结合文件 SHA-256、构建参数和原始样本；后续实现或验证流程变更应生成绑定新提交的报告。

原始证据完整性检查命令：

```bash
(cd docs/archive/reports/2026-11-27-b3988f8 && sha256sum --check SHA256SUMS)
```

校验清单验证归档文件内容，源码指纹位于每个作业的 `summary.json`。二者分别用于核验报告完整性和被测源码身份。
