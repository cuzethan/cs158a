#!/bin/bash
# Run Member A's full data collection: E1 then E2 (all three buffer sizes).
# Expect ~1–1.5 hours. Logs go to ~/cc/*.log

set -euo pipefail
REPO="${REPO:-/home/ubuntu/repo/project-cc}"
bash "$REPO/scripts/keepawake.sh"
sudo modprobe tcp_bbr

for cmd in e1_b1 e2_b0.1 e2_b1 e2_b4; do
  echo "======== $(date -Is) starting $cmd ========"
  bash "$REPO/scripts/run_experiment.sh" "$cmd" | tee "$HOME/cc/${cmd}_run.log"
  # Compress sampler files in the repo copy to save space.
  dest="$REPO/data/${cmd%%_*}"
  case "$cmd" in
    e1_*) dest="$REPO/data/e1" ;;
    e2_*) dest="$REPO/data/e2" ;;
  esac
  if compgen -G "$dest/*_ss.txt" > /dev/null; then
    gzip -f "$dest"/*_ss.txt
  fi
  echo "======== $(date -Is) finished $cmd ========"
done

echo "All Member A experiments done. Regenerating plots..."
python3 "$REPO/analysis/plot_e1.py"
python3 "$REPO/analysis/plot_e2.py"
