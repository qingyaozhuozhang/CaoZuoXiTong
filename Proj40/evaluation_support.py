"""Shared build and evidence handling for standalone evaluations."""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
TIMEZONE = dt.timezone(dt.timedelta(hours=8), "Asia/Shanghai")


def create_output(parent):
    parent = Path(parent).resolve()
    parent.mkdir(parents=True, exist_ok=True)
    output = parent / dt.datetime.now(TIMEZONE).strftime("%Y%m%d-%H%M%S-%f")
    output.mkdir()
    return output


def evaluation_environment():
    env = os.environ.copy()
    for name in ("MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES", "GNUMAKEFLAGS"):
        env.pop(name, None)
    return env


def run_logged(command, log_path, env=None):
    try:
        result = subprocess.run(command, cwd=ROOT, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        captured, returncode = result.stdout, result.returncode
    except OSError as exc:
        captured, returncode = f"FAIL: cannot execute {command[0]}: {exc}\n", 127
    log_path.write_text(captured, encoding="utf-8")
    print(captured, end="", flush=True)
    return returncode


def rebuild(output, env):
    # A previous UBSan/cross-compiler build must never be reused by timestamp.
    (output / "build-environment.json").write_text(json.dumps(
        {key: env.get(key, "Makefile default")
         for key in ("CC", "AR", "CFLAGS", "CPPFLAGS", "LDFLAGS")},
        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return run_logged(["make", "-B", "-j4"], output / "build.log", env)
