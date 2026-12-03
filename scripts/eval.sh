#!/usr/bin/env bash
# Run `mlrag eval` so that no model can outlive the run.
#
#   scripts/eval.sh [mlrag eval options...]
#
# Before starting, it stops leftover `mlrag` processes from earlier runs (a job killed
# from outside can leave its children, and their models, in memory). On exit or interrupt
# it kills its own process tree. A `kill -9` of this script cannot be trapped; the next run
# then cleans up what it left.
set -u

cleanup_leftovers() {
  if command -v powershell.exe >/dev/null 2>&1; then
    powershell.exe -NoProfile -Command '
      $p = Get-CimInstance Win32_Process | Where-Object {
        $_.Name -in @("python.exe", "mlrag.exe", "uv.exe") -and $_.CommandLine -match "mlrag"
      }
      foreach ($x in $p) {
        Write-Output ("stopping leftover " + $x.ProcessId + ": " + $x.CommandLine)
        Stop-Process -Id $x.ProcessId -Force -ErrorAction SilentlyContinue
      }' | tr -d '\r'
  else
    pkill -f "mlrag" 2>/dev/null && echo "stopped leftover mlrag processes"
  fi
}

child=""
kill_tree() {
  if [ -n "$child" ] && kill -0 "$child" 2>/dev/null; then
    if [ -r "/proc/$child/winpid" ]; then
      taskkill //T //F //PID "$(cat "/proc/$child/winpid")" >/dev/null 2>&1
    else
      pkill -P "$child" 2>/dev/null
      kill "$child" 2>/dev/null
    fi
  fi
}
trap 'kill_tree; exit 130' INT TERM HUP
trap 'kill_tree' EXIT

cleanup_leftovers
cd "$(dirname "$0")/.." || exit 1
export PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8
if [ -x .venv/Scripts/mlrag.exe ]; then
  .venv/Scripts/mlrag.exe eval "$@" &
elif [ -x .venv/bin/mlrag ]; then
  .venv/bin/mlrag eval "$@" &
else
  uv run --frozen mlrag eval "$@" &
fi
child=$!
wait "$child"
status=$?
child=""
exit "$status"
