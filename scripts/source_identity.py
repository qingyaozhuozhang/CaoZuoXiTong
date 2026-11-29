"""Platform-independent project version and reproducible source manifest.

The manifest hashes relative paths and file contents, never Git metadata or
absolute checkout locations. It therefore works in GitLab and exported source
archives as well as GitHub checkouts. A version names a development/release
line; only the content digest identifies the exact measured source snapshot.
"""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys


VERSION_PATTERN = re.compile(
    r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?")


def read_version(root):
    value = (Path(root) / "VERSION").read_text(encoding="utf-8").strip()
    if not VERSION_PATTERN.fullmatch(value):
        raise ValueError("VERSION must contain a version such as 1.1.0-dev or 1.1.0")
    return value


def identify_sources(root):
    root = Path(root)
    project = root / "Proj40"
    files = {root / "VERSION", project / "Makefile"}
    # Build/validation configurations are part of the measured source snapshot.
    for name in (".github/workflows/ci.yml", ".gitlab-ci.yml"):
        if (root / name).is_file():
            files.add(root / name)
    files.update((root / "scripts").glob("*.py"))
    for pattern in ("*.c", "*.h", "*.S", "*.py"):
        files.update(project.glob(pattern))
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(files)}


def source_digest(manifest):
    """SHA-256 of sorted '<file SHA-256>  <relative POSIX path>\\n' lines."""
    if not isinstance(manifest, dict) or not manifest:
        raise ValueError("source manifest must be a non-empty object")
    lines = []
    for name, digest in manifest.items():
        if (not isinstance(name, str) or not name or "\\" in name
                or any(char in name for char in "\r\n\0")
                or PurePosixPath(name).is_absolute()
                or any(part in ("", ".", "..") for part in name.split("/"))
                or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise ValueError("source manifest contains an invalid path or SHA-256")
        lines.append((name, f"{digest}  {name}\n"))
    canonical = "".join(line for _, line in sorted(lines))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def describe_sources(root):
    manifest = identify_sources(root)
    return {"project_version": read_version(root), "source_digest": source_digest(manifest),
            "source_sha256": manifest}


def main():
    parser = argparse.ArgumentParser(description="显示项目版本和源码内容 SHA-256，无需 Git 历史或网络")
    parser.add_argument("--json", action="store_true", help="输出包含逐文件源码清单的 JSON")
    args = parser.parse_args()
    try:
        identity = describe_sources(Path(__file__).resolve().parents[1])
    except (OSError, ValueError) as exc:
        print(f"源码身份检查失败：{exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(identity, ensure_ascii=False, indent=2))
    else:
        print(f"项目版本：{identity['project_version']}")
        print(f"源码内容 SHA-256：{identity['source_digest']}")
        print(f"源码清单：{len(identity['source_sha256'])} 个文件；使用 --json 查看")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
