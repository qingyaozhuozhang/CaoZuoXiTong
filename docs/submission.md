# 赛事提交说明

本项目为 `proj40`：轻量级用户态动态探针。参赛单位为新疆大学，队伍编号 `T2026107559913262`，队伍名称“在线求偶等她入队”；刘志钰为队长，迮泳瑞、张向前为队员。

## 1. 材料范围与入口

提交材料包括 [README](../README.md)、[VERSION](../VERSION)、`Proj40/` 核心与验证程序、`scripts/` 演示与事件工具，以及 `docs/` 中的设计、接口、测试、限制和固定报告。README 按设计赛道十章大纲组织，专题文档均可从 [文档索引](README.md) 进入。

`test/` 是开发阶段 GitHub 结果同步功能包，不是运行探针或复现 demo 的前提；本地下载结果 `test/results/`、构建物及 `artifacts/` 不属于固定验收材料。随项目交付的证据集中在 `docs/archive/`，可以离线阅读。保留 `.github/workflows/ci.yml` 时，它仅作为开发镜像回归配置，不会在 GitLab 自动运行。

## 2. 项目登记与平台归档

依据赛事提交页面提供的要求，提交人员需核对以下事项；本说明不代表远端设置已经完成。

1. 项目名称采用 `proj40-自定义名称`；`proj40-chairman` 符合该命名建议。项目描述填写学校、队伍编号、队伍名称和题目编号，例如：`新疆大学，T2026107559913262，在线求偶等她入队，proj40：轻量级用户态动态探针`。
2. 按赛事要求将项目可见性设置为 `public`，确认评审能够读取源码和文档。
3. 使用 HTTPS 推拉代码。赛事页面注明不支持 SSH，并从 **`master` 分支**归档；应确认最新材料实际位于赛事仓库的该分支，不能仅依据本地分支名或默认分支判断。
4. 按页面要求填写仓库地址，不附加分支路径、说明文字或其他多余字符。代码更新后，重新点击“提交 GitLab 仓库”。
5. 检查平台最近归档时间，并下载归档核对 README、VERSION、源码和报告是否为本次内容。Git 推送成功不等于平台已归档最新成果。

## 3. 获取源码后的复现

需要原生 Linux x86_64 或 ARM64、GCC、GNU Make、glibc、binutils 和 Python 3.9+，并允许父进程跟踪自身启动的子进程。Python 工具不依赖第三方包或系统时区数据库。

```bash
python3 scripts/source_identity.py
python3 scripts/run_demo.py
python3 scripts/run_demo.py --full
```

完整三组对照和真实合流验收应在具有 perf uprobe、tracefs instance 权限的机器执行：

```bash
python3 scripts/run_demo.py --full --require-kernel --require-merge
```

本地报告保存至 `artifacts/demo/<运行时间>/`，失败和跳过项目如实记录；两种架构分别执行相同流程。功能范围见 [演示指南](demo.md)，历史证据与当前开发版本的关系见 [版本说明](versioning.md) 和 [本轮优化记录](optimization.md)。

## 4. 文档和视频

赛事页面允许 Markdown 或 PDF；本项目使用 Markdown，README 提供独立文档链接。页面建议提供 10–30 分钟成果视频，不将其误列为强制文件。当前未附视频链接，录制安排见 [演示视频](demo.md#8-演示视频)；录制完成后将视频上传百度网盘，并在 README 和演示文档中加入真实链接及所需提取码。
