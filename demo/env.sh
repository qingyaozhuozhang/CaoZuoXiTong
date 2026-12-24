# Load from Bash with: source demo/env.sh
R=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || return 1
P=$(dirname "$R")
cd "$P" || return 1
LAB="$P/artifacts/scenarios"
D="$P/docs/archive/current"
mkdir -p "$LAB" || return 1
B= B2= C=
if [[ -s "$LAB/batch1.path" ]]; then IFS= read -r B < "$LAB/batch1.path"; fi
if [[ -s "$LAB/batch2.path" ]]; then IFS= read -r B2 < "$LAB/batch2.path"; fi
if [[ -s "$LAB/cloud.path" ]]; then IFS= read -r C < "$LAB/cloud.path"; fi

ludp_case() {
    python3 -B "$R/cases.py" "$@"
}
