#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "$0")/env.sh"
python3 -B "$R/compare.py" "$@"
if [[ ${1:-} == view && -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] && command -v xdg-open >/dev/null; then
    IFS= read -r group < "$LAB/peers.path"
    xdg-open "$group/peers.html" >/dev/null 2>&1 || echo '请将上方文件地址复制到浏览器。'
fi
