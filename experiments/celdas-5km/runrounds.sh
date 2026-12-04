#!/bin/zsh
# Alternating rounds base, 5km, base, 5km. Each step waits until the 1-minute load is under 12 (4 minutes at most:
# other jobs share the machine) and logs uptime. Steps whose log already has its exit line are skipped (check exits 1 on a FAIL), so a cut run resumes.
set -u
export PYTHONUNBUFFERED=1
S=${1:?usage: runrounds.sh <folder holding wt-celdas-5km, wt-celdas-5km-base and celdas-5km/logs>}
L=$S/celdas-5km/logs/rounds
mkdir -p $L
load1() { sysctl -n vm.loadavg | awk '{print $2}' | tr ',' '.'; }
waitload() { local k=0; while (( $(load1) > 12 && k < 12 )); do sleep 20; k=$((k + 1)); done; }
for r in 1 2; do
  for tag in base 5km; do
    if [ $tag = base ]; then wt=$S/wt-celdas-5km-base; else wt=$S/wt-celdas-5km; fi
    cd $wt
    for step in build check package; do
      if [ $step = build ]; then args=(build --country es --force --offline); else args=($step --country es); fi
      grep -q "^exit " $L/$step-$tag-r$r.log 2>/dev/null && continue
      waitload
      uptime > $L/uptime-$step-$tag-r$r.txt
      UV_FROZEN=1 /usr/bin/time -l uv run python -m pipeline $args > $L/$step-$tag-r$r.log 2>&1
      echo "exit $?" >> $L/$step-$tag-r$r.log
    done
  done
done
echo ALLDONE > $L/done.txt
