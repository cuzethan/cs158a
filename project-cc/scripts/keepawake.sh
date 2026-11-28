#!/bin/bash
# Keep VM CPUs awake on Apple Silicon (idle CPUs make netem/BBR timers late).
mkdir -p /tmp/cc-keepawake
cd /tmp/cc-keepawake
if [[ -f pids ]]; then
  while read -r pid; do kill "$pid" 2>/dev/null || true; done < pids
  rm -f pids
fi
: > pids
for i in $(seq $(nproc)); do
  chrt -i 0 sh -c 'while :; do :; done' &
  echo $! >> pids
done
echo "started $(wc -l < pids) keep-awake loops"
