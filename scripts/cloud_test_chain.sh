#!/usr/bin/env bash
# Full FREE test chain for the cloud (D-123): no paid API calls, no keys needed.
# Cloud version of runs/snap_20261016/run_all.sh, plus smoke, package and fresh-install checks.
# Needs the private data-testworld branch unpacked into runs/ and data/raw (see the workflow).
# Writes logs to runs/cloud_tests/logs and a markdown table to $GITHUB_STEP_SUMMARY (if set).
# Exit code: number of failed steps (0 = all passed).
set -u
C=runs/snap_20261016/config   # real-data world (11,750 labels, frozen 2026-10-16)
M=runs/mockcheck/config       # mock world
L=runs/cloud_tests/logs
mkdir -p "$L"
SUMMARY="${GITHUB_STEP_SUMMARY:-/dev/null}"
fails=0
{ echo "## Free test chain ($(uname -s), $(date -u +%Y-%m-%d\ %H:%M) UTC)"; echo
  echo "| step | result | seconds | last line |"; echo "|---|---|---|---|"; } >> "$SUMMARY"

step() {
  local name=$1; shift
  local start rc last
  start=$(date +%s)
  "$@" > "$L/$name.log" 2>&1
  rc=$?
  last=$(grep -v "LiteLLM" "$L/$name.log" | grep -v '^\s*$' | tail -1 | cut -c1-120 | tr '|' '/')
  if [ $rc -eq 0 ]; then res=PASS; else res="FAIL (rc=$rc)"; fails=$((fails + 1)); fi
  echo "=== $name: $res in $(( $(date +%s) - start ))s"
  echo "| $name | $res | $(( $(date +%s) - start )) | ${last} |" >> "$SUMMARY"
}

step 01_lint          ruff check src tests eval scripts/hard_progress.py scripts/push_github_secrets.py
step 02_pytest        python -m pytest -q -p no:cacheprovider -W ignore
step 03_regrade       cascade labels-regrade --dry-run --config-dir $C
step 04_baselines     cascade baselines --config-dir $C
step 05_calibrate     cascade calibrate --config-dir $C
step 06_audit         cascade audit-verifiers --config-dir $C
step 07_evaluate_d    cascade evaluate-d --config-dir $C
step 08_evaluate_n1   cascade evaluate-n1 --config-dir $C
step 09_gates         cascade evaluate-gates --config-dir $C
step 10_pareto        cascade pareto --config-dir $C
step 11_n5_real       cascade n5-real --recall --probes-db runs/snap_20261003/cascade.db --config-dir $C
step 12_headroom1     env CASCADE_HEADROOM=0.01 cascade evaluate-n1 --config-dir $C
step 13_n5_stream     cascade n5-stream --events E1,E2,E3,E4,E4h,E6 --config-dir $M
for s in 1 2 3 4 5; do
  step 14_stream_seed$s cascade n5-stream --events E1,E3,E4,E4h,E6 --seed $s --config-dir $M
done
step 15_simulate_n1   cascade simulate-n1 --out runs/cloud_tests/n1_sim_report.md
step 16_evaluate_n2   cascade evaluate-n2 --config-dir $M
step 17_length        cascade evaluate-length --config-dir $M
step 18_smoke         cascade eval --suite smoke --config-dir $M
step 19_hardcore      python eval/runners/hardcore.py
step 20_mcp           python eval/runners/hardcore_mcp.py
step 21_doctor        cascade doctor --offline --config-dir $C

wheel_install() {  # the wheel must install and run in a clean venv (no repo, no secrets)
  rm -rf dist _venv_fresh
  python -m pip wheel . --no-deps -w dist -q || return 1
  python -m venv _venv_fresh || return 1
  local py=_venv_fresh/bin/python; [ -x "$py" ] || py=_venv_fresh/Scripts/python
  "$py" -m pip install -q dist/certcascade-*.whl || return 1
  (cd "${RUNNER_TEMP:-/tmp}" && "$OLDPWD/$py" -m certcascade.cli.main --help >/dev/null) || return 1
  python - dist/certcascade-*.whl <<'EOF' || return 1
import re, sys, zipfile
bad = [n for n in zipfile.ZipFile(sys.argv[1]).namelist()
       if re.search(r"(^|/)\.env($|\.)|\.(pem|key)$", n, re.I)]  # secrets.py is code, fine
print("secret-like files in wheel:", bad or "none")
sys.exit(1 if bad else 0)
EOF
}
step 22_wheel_install wheel_install

{ echo; echo "**$fails failed step(s)**"; } >> "$SUMMARY"
echo "FAILED STEPS: $fails"
exit $fails
