#!/bin/bash
set -euo pipefail
REPO=/home/ubuntu/repo/project-cc
LOG=$HOME/cc/chain_e2.log
exec >>"$LOG" 2>&1
echo "waiter_start $(date -Is)"

# Wait until no dumbbell.py from our project is running AND e1 has >= 15 json files
# (15 trials). Poll carefully — match only the python process, not this script.
while true; do
  njson=$(ls "$HOME/cc/e1_b1"/e1_b1_*.json 2>/dev/null | wc -l | tr -d ' ')
  ndumb=$(ps -eo args | grep -c '[p]ython3 /home/ubuntu/repo/project-cc/dumbbell.py' || true)
  echo "poll $(date -Is) json=$njson dumbbell=$ndumb"
  if [[ "$njson" -ge 15 && "$ndumb" -eq 0 ]]; then
    break
  fi
  sleep 30
done

echo "e1_done $(date -Is)"
# Allow run_experiment copy to finish
sleep 5
if compgen -G "$REPO/data/e1/*_ss.txt" > /dev/null; then
  gzip -f "$REPO/data/e1"/*_ss.txt || true
fi

for cmd in e2_b0.1 e2_b1 e2_b4; do
  echo "starting_$cmd $(date -Is)"
  bash "$REPO/scripts/keepawake.sh"
  bash "$REPO/scripts/run_experiment.sh" "$cmd"
  if compgen -G "$REPO/data/e2/*_ss.txt" > /dev/null; then
    gzip -f "$REPO/data/e2"/*_ss.txt || true
  fi
  echo "finished_$cmd $(date -Is)"
done

python3 "$REPO/analysis/plot_e1.py"
python3 "$REPO/analysis/plot_e2.py"
echo "all_done $(date -Is)"
