#!/bin/bash
# Run a dumbbell experiment non-interactively inside the VM.
#
# Usage (from the VM):
#   ~/repo/project-cc/scripts/run_experiment.sh validation
#   ~/repo/project-cc/scripts/run_experiment.sh pilot
#   ~/repo/project-cc/scripts/run_experiment.sh e1_b1 --bw 50 --delay 10ms --buf 1
#
# Outputs land in ~/cc/<cmd_stem>/ then are copied into the mounted repo data/.

set -euo pipefail

REPO="${REPO:-/home/ubuntu/repo/project-cc}"
CMD_NAME="${1:?usage: run_experiment.sh <cmd_stem> [dumbbell args...]}"
shift || true

CMD_FILE="$REPO/cmds/${CMD_NAME}.txt"
if [[ ! -f "$CMD_FILE" ]]; then
  echo "missing $CMD_FILE — run: python3 $REPO/gen_cmds.py" >&2
  exit 1
fi

# Default dumbbell args by experiment stem if none provided.
if [[ $# -eq 0 ]]; then
  case "$CMD_NAME" in
    validation|pilot|e1_b1|e2_b1) set -- --bw 50 --delay 10ms --buf 1 ;;
    e2_b0.1) set -- --bw 50 --delay 10ms --buf 0.1 ;;
    e2_b4) set -- --bw 50 --delay 10ms --buf 4 ;;
    e3_d40|e6_d40) set -- --bw 50 --delay 10ms --delay1 40ms --buf 1 ;;
    e6_d40_b4) set -- --bw 50 --delay 10ms --delay1 40ms --buf 4 ;;
    e4_b0.1) set -- --bw 50 --delay 10ms --buf 0.1 ;;
    e4_b1) set -- --bw 50 --delay 10ms --buf 1 ;;
    e4_b4) set -- --bw 50 --delay 10ms --buf 4 ;;
    e5_l0.01) set -- --bw 50 --delay 10ms --buf 1 --loss 0.01 ;;
    e5_l0.1) set -- --bw 50 --delay 10ms --buf 1 --loss 0.1 ;;
    e5_l0.5) set -- --bw 50 --delay 10ms --buf 1 --loss 0.5 ;;
    e5_l1) set -- --bw 50 --delay 10ms --buf 1 --loss 1 ;;
    e5_l2) set -- --bw 50 --delay 10ms --buf 1 --loss 2 ;;
    *) echo "unknown cmd stem $CMD_NAME; pass dumbbell args explicitly" >&2; exit 1 ;;
  esac
fi

OUT="$HOME/cc/${CMD_NAME}"
mkdir -p "$OUT"
cd "$OUT"
cp "$CMD_FILE" ./commands.txt

sudo mn -c >/dev/null 2>&1 || true
sudo pkill iperf3 2>/dev/null || true
sudo modprobe tcp_bbr 2>/dev/null || true

echo "*** running $CMD_NAME with: $*"
printf 'source commands.txt\nexit\n' | sudo python3 "$REPO/dumbbell.py" "$@"

# Map outputs into the repo data tree.
case "$CMD_NAME" in
  validation) DEST="$REPO/data/validation" ;;
  pilot) DEST="$REPO/data/pilot" ;;
  e1_*) DEST="$REPO/data/e1" ;;
  e2_*) DEST="$REPO/data/e2" ;;
  e3_*) DEST="$REPO/data/e3" ;;
  e4_*) DEST="$REPO/data/e4" ;;
  e5_*) DEST="$REPO/data/e5" ;;
  e6_*) DEST="$REPO/data/e6" ;;
  *) DEST="$REPO/data/${CMD_NAME}" ;;
esac
mkdir -p "$DEST"
# Copy results (not the commands.txt helper). Files are often root-owned from Mininet.
for f in *; do
  [[ -f "$f" && "$f" != commands.txt ]] || continue
  sudo cp "$f" "$DEST/$f"
  sudo chmod a+r "$DEST/$f" 2>/dev/null || chmod a+r "$DEST/$f" || true
done
echo "*** copied results to $DEST"
ls -la "$DEST" | head -40
