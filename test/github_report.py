#!/usr/bin/env python3
"""Run the current LUDP source on GitHub-hosted CPUs and retrieve one verified bundle."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))
from reproduce import check, read_json, verify_bundle, verify_files
from source_identity import describe_sources

BRANCH = "ludp-validation"
REPO = "qingyaozhuozhang/CaoZuoXiTong"
WORKFLOW = ".github/workflows/ci.yml"
PREFIX = "LUDP validation snapshot "
WORKFLOW_HINT = f"请同步同一版本的 {WORKFLOW} 和 test/github_report.py，复制时保留隐藏目录 .github"
TRANSIENT_API_ERROR = re.compile(
    r"\bEOF\b|connection (?:reset|refused|aborted)|timed? out|timeout|"
    r"error connecting to api\.github\.com|temporary failure in name resolution|"
    r"HTTP (?:408|429|500|502|503|504)\b", re.IGNORECASE)
# Deliberate allowlist: an unrelated local helper must not be published by a glob.
FILES = frozenset("""
.github/workflows/ci.yml
LICENSE
Proj40/Makefile
Proj40/aarch64.c
Proj40/aarch64_trampoline.S
Proj40/abi_state_aarch64.S
Proj40/abi_state_sentinel.S
Proj40/api_contract_validation.c
Proj40/aslr_pie_validation.c
Proj40/auto_tune.py
Proj40/avx_state_sentinel.S
Proj40/benchmark.py
Proj40/callback_validation.c
Proj40/elf.c
Proj40/evaluate.py
Proj40/evaluation_support.py
Proj40/event_stream_demo.c
Proj40/getpid_benchmark.c
Proj40/instruction_validation.c
Proj40/ludp.c
Proj40/ludp.h
Proj40/ludp_internal.h
Proj40/multiprobe_validation.c
Proj40/probe_abi_validation.c
Proj40/probe_demo.c
Proj40/probe_extensions_validation.c
Proj40/probe_lifecycle_validation.c
Proj40/probe_targets.c
Proj40/probes.c
Proj40/simd_state_aarch64.S
Proj40/thread_signal_validation.c
Proj40/trampoline.S
Proj40/validation_arch.h
Proj40/x86dec.c
VERSION
scripts/event_merge_demo.py
scripts/merge_events.py
scripts/reproduce.py
scripts/run_demo.py
scripts/source_identity.py
""".split())


def execute(cmd, cwd, env, timeout=60):
    result = subprocess.run(cmd, cwd=cwd, env=env, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"{cmd[0]} 执行失败，{result.stderr.strip() or result.stdout.strip()}")
    return result.stdout.strip()


def report_name(run_id, attempt):
    return f"ludp-report-{run_id}-{attempt}"


def check_workflow(path):
    """Check the copied workflow's entry points and artifact contract before any network I/O."""
    text = "\n".join(line.split("#", 1)[0] for line in path.read_text(encoding="utf-8").splitlines())
    references = set(re.findall(r"\b(?:scripts|Proj40)/[\w./-]+\.py\b", text))
    missing = sorted(references - FILES)
    check(not missing, f"{WORKFLOW} 引用了快照中不存在的脚本 {', '.join(missing)}。{WORKFLOW_HINT}")
    bundle = report_name("${{ github.run_id }}", "${{ github.run_attempt }}")
    required = ("scripts/reproduce.py run --ci-arch", "scripts/reproduce.py ci-report",
                "name: " + bundle)
    check(all(item in text for item in required),
          f"{WORKFLOW} 与双架构复测及汇总报告格式不兼容。{WORKFLOW_HINT}")


def make_snapshot(work):
    check((ROOT / WORKFLOW).is_file(), f"缺少工作流文件。{WORKFLOW_HINT}")
    identity = describe_sources(ROOT)
    names = set(identity["source_sha256"]) | {WORKFLOW, "LICENSE"}
    check(names == FILES, f"源码清单变化，请先核对上传范围 {sorted(names ^ FILES)}")
    for name in sorted(names):
        src = ROOT / name
        check(src.resolve() == src and src.is_file(), f"只允许普通源码文件 {name}")
        dst = work / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    check_workflow(work / WORKFLOW)
    check(describe_sources(work) == identity, "复制过程中源码发生变化，请重试")
    return identity


def prepare(work, repo, env, fresh, readonly):
    url = f"https://github.com/{repo}.git"

    def git(*args):
        return execute(["git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
                        "-c", "core.autocrlf=false", *args], work, env, timeout=120)

    git("init", "-q")
    git("add", "--force", "--", *sorted(FILES))
    tree = git("write-tree")
    ref = "refs/heads/" + BRANCH
    previous = git("ls-remote", "--heads", url, ref)
    parent = []
    if previous:
        git("fetch", "--quiet", "--no-tags", "--depth=1", url, ref)
        head = git("rev-parse", "FETCH_HEAD")
        if git("rev-parse", "FETCH_HEAD^{tree}") == tree and not fresh:
            print("远端已有相同快照，复用对应的 Actions 运行。", flush=True)
            return head
        check(git("log", "-1", "--format=%s", head).startswith(PREFIX),
              f"{BRANCH} 已用于其他工作，拒绝改写")
        parent = ["-p", head]
    check(not readonly, "远端没有与当前源码匹配的测试快照，未上传")
    msg = PREFIX + tree[:12] + " " + uuid.uuid4().hex[:12]
    head = git("-c", "user.name=LUDP validation", "-c", "user.email=validation@users.noreply.github.com",
               "commit-tree", tree, *parent, "-m", msg)
    print(f"提交最小快照到 {repo} / {BRANCH}，不修改本地项目分支。", flush=True)
    git("push", "--quiet", url, f"{head}:{ref}")
    return head


def github_get(query, work, env, deadline):
    """Retry only read-only GitHub API calls, never a push or workflow submission."""
    delay = 5
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("GitHub API 查询超时，请检查网络或使用 --proxy 指定代理")
        try:
            return json.loads(execute(["gh", "api", query], work, env, timeout=min(30, remaining)))
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            if isinstance(exc, RuntimeError) and not TRANSIENT_API_ERROR.search(str(exc)):
                raise
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"GitHub API 查询超时，请检查网络或 --proxy 设置。{exc}") from exc
            pause = min(delay, remaining)
            print(f"GitHub API 暂时不可用，{pause:g} 秒后重试本次查询。{exc}", flush=True)
            time.sleep(pause)
            delay = min(30, delay * 2)


def wait_run(repo, sha, work, env, timeout):
    endpoint = f"repos/{repo}/actions/runs?branch={BRANCH}&event=push&head_sha={sha}&per_page=100"
    deadline = time.monotonic() + timeout
    previous = None
    run_id = None
    print(f"查询测试提交 {sha[:12]}，最长等待 {timeout} 秒。", flush=True)
    while time.monotonic() < deadline:
        query = f"repos/{repo}/actions/runs/{run_id}" if run_id else endpoint
        try:
            response = github_get(query, work, env, deadline)
        except TimeoutError:
            break
        choices = [response] if run_id else response["workflow_runs"]
        runs = [r for r in choices if r["head_sha"] == sha and r["head_branch"] == BRANCH
                and r["event"] == "push" and r["path"] == WORKFLOW]
        if runs:
            run = max(runs, key=lambda item: item["id"])
            run_id = run["id"]
            status = (run_id, run["run_attempt"], run["status"], run["conclusion"])
            if status != previous:
                print(f"{run['html_url']}  {run['status']} {run['conclusion'] or ''}", flush=True)
                previous = status
            if run["status"] == "completed":
                return run
        elif not previous:
            print("正在等待 GitHub Actions 登记作业。如长时间无记录，请检查仓库 Actions 设置。", flush=True)
            previous = "pending"
        time.sleep(min(10, max(0, deadline - time.monotonic())))
    raise TimeoutError(f"等待提交 {sha[:12]} 超时。检查网络或 --proxy 设置后，用 --download-only 续查相同快照，勿加 --fresh")


def validate_bundle(folder, repo, run, identity):
    verify_files(folder)
    data = read_json(folder / "summary.json")
    check(list(folder.rglob("*.md")) == [folder / "report.md"] and all(data[k] == v for k, v in identity.items()),
          "下载报告与本地源码不符")
    expected = {"GITHUB_REPOSITORY": repo, "GITHUB_RUN_ID": str(run["id"]),
                "GITHUB_RUN_ATTEMPT": str(run["run_attempt"]), "GITHUB_SHA": run["head_sha"]}
    check(data["pipeline"] == expected, "报告的仓库、运行编号、执行次数或提交不匹配")
    check(data["status"] in ("PASS", "FAIL"), "报告状态无效")
    check((data["status"] == "PASS") == (run["conclusion"] == "success"), "报告状态与工作流结论不符")
    if data["status"] == "PASS":
        verify_bundle(folder, data, identity)
    else:
        check(run["conclusion"] == "failure" and data.get("reason"), "缺少本轮失败原因")
    return data["status"]


def install(folder):
    """Publish both copies together. Keep backups until the second rename succeeds."""
    targets = (HERE / "results", ROOT / "docs/archive/current")
    for target in targets:
        check(target.resolve() == target and (not target.exists() or target.is_dir()),
              f"结果路径异常 {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and any(target.iterdir()):
            check((target / "summary.json").is_file(), f"拒绝覆盖非报告目录 {target}")
            verify_files(target)
    staged = folder.parent / "archive"
    shutil.copytree(folder, staged, symlinks=True)
    verify_files(staged)
    backup = Path(tempfile.mkdtemp(prefix=".ci-results-backup-", dir=HERE))
    moved, published = [], []
    try:
        for src, target in zip((folder, staged), targets):
            old = backup / target.name
            if target.exists():
                target.rename(old)
                moved.append((old, target))
            src.rename(target)
            published.append((target, src))
    except BaseException:
        try:
            for target, src in reversed(published):
                target.rename(src)
            for old, target in reversed(moved):
                old.rename(target)
        except OSError as error:
            raise RuntimeError(f"回滚未完成，请保留并检查备份 {backup}") from error
        backup.rmdir()
        raise
    shutil.rmtree(backup, ignore_errors=True)
    return targets


def main():
    parser = argparse.ArgumentParser(description="按当前工作区源码运行 GitHub 双架构测试，同步到 test/results/ 与 docs/archive/current/")
    parser.add_argument("--repo", default=REPO, help="有写权限的 GitHub 执行仓库 OWNER/REPO")
    parser.add_argument("--proxy", help="本次运行使用的 HTTP(S) 代理")
    parser.add_argument("--timeout", type=int, default=2700, help="等待 Actions 的时限（秒）")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="离线检查工作流与快照并预览上传清单")
    mode.add_argument("--download-only", action="store_true", help="只下载相同快照，禁止提交")
    mode.add_argument("--fresh", action="store_true", help="相同快照也触发新一轮测试")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*/[A-Za-z0-9_][\w.-]*", args.repo) or args.timeout < 1:
        parser.error("仓库应为 OWNER/REPO，等待时限应为正数")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1", GIT_TERMINAL_PROMPT="0")
    if args.proxy:
        env.update(HTTPS_PROXY=args.proxy, HTTP_PROXY=args.proxy, https_proxy=args.proxy, http_proxy=args.proxy)
    try:
        with tempfile.TemporaryDirectory(prefix=".ci-results-", dir=HERE) as tmp:
            work = Path(tmp) / "snapshot"
            identity = make_snapshot(work)
            print(f"版本 {identity['project_version']}，源码摘要 {identity['source_digest']}", flush=True)
            print(f"执行仓库 {args.repo}，测试分支 {BRANCH}，快照共 {len(FILES)} 个文件。", flush=True)
            if args.dry_run:
                print("\n".join(sorted(FILES)))
                return 0
            check(shutil.which("gh") and shutil.which("git"), "请先安装 Git 和 GitHub CLI")
            metadata = github_get("repos/" + args.repo, work, env, time.monotonic() + min(60, args.timeout))
            repo = metadata["full_name"]
            check(repo.casefold() == args.repo.casefold(), "执行仓库已重定向，请核实后指定 --repo")
            check(metadata["default_branch"] != BRANCH, "测试分支不能是仓库默认分支")
            readonly = args.download_only or not metadata.get("permissions", {}).get("push")
            sha = prepare(work, repo, env, args.fresh, readonly)
            run = wait_run(repo, sha, work, env, args.timeout)
            name = report_name(run["id"], run["run_attempt"])
            download = Path(tmp) / "download"
            print(f"下载并核验 {name} …", flush=True)
            execute(["gh", "run", "download", str(run["id"]), "--repo", repo,
                     "--name", name, "--dir", str(download)], work, env, timeout=180)
            status = validate_bundle(download, repo, run, identity)
            check(describe_sources(ROOT) == identity and all(
                (ROOT / path).read_bytes() == (work / path).read_bytes() for path in (WORKFLOW, "LICENSE")),
                "等待期间测试快照已修改，保留旧报告，请重新执行")
            for target in install(download):
                print(f"{status}  {target / 'report.md'}")
            return 0 if status == "PASS" else 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"同步未完成。{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
