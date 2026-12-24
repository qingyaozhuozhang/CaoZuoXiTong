#!/usr/bin/env bash
# Prepare an isolated report destination. No upload is performed here.
set -euo pipefail
source "$(dirname -- "$0")/env.sh"
C=$(mktemp -d "$LAB/ci-XXXXXX")
mkdir -p "$C/.github/workflows" "$C/test" "$C/Proj40" "$C/scripts"
cp VERSION LICENSE "$C/"
cp .github/workflows/ci.yml "$C/.github/workflows/"
cp test/github_report.py "$C/test/"
cp Proj40/{Makefile,*.c,*.h,*.S,*.py} "$C/Proj40/"
cp scripts/*.py "$C/scripts/"
cd "$C"
python3 -B test/github_report.py --dry-run
printf '%s\n' "$C" > "$LAB/cloud.path"
printf '已预览上传范围，未提交。重新执行 source demo/env.sh 以使用副本 %s\n' "$C"
