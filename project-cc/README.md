# TCP Congestion Control Study: Reno vs CUBIC vs BBR

Emulated dumbbell experiments in Mininet comparing loss-based (Reno, CUBIC) and model-based (BBR) congestion control.

## How to run

### Environment

- Multipass VM `cc` (Ubuntu), 2 CPUs / 4G RAM
- Kernel: see `uname -r` inside the VM
- Packages: `mininet`, `openvswitch-switch`, `iperf3`, `ethtool`, `python3-numpy`, `python3-matplotlib`
- Congestion control: `sudo modprobe tcp_bbr` then
  `sysctl net.ipv4.tcp_available_congestion_control` must list `reno cubic bbr`
- Apple Silicon: keep VM CPUs awake before Mininet:

```bash
bash /home/ubuntu/repo/project-cc/scripts/keepawake.sh
```

Repo is mounted at `/home/ubuntu/repo` on the VM.

### Generate command files

```bash
python3 project-cc/gen_cmds.py
```

### Start the network and run an experiment

Inside the VM (outputs are written under `~/cc/<name>/`, then copied into `project-cc/data/`):

```bash
bash /home/ubuntu/repo/project-cc/scripts/keepawake.sh
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh validation
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh pilot
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e1_b1
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e2_b0.1
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e2_b1
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e2_b4
```

Or interactively:

```bash
cd ~/cc/e1 && sudo python3 /home/ubuntu/repo/project-cc/dumbbell.py --bw 50 --delay 10ms --buf 1
mininet> source /home/ubuntu/repo/project-cc/cmds/e1_b1.txt
```

If Mininet crashes: `sudo mn -c` and `sudo pkill iperf3`.

### Regenerate plots

```bash
for f in project-cc/analysis/plot_e*.py; do python3 "$f"; done
```

Gzip large sampler files before committing: `gzip data/eN/*_ss.txt`.

---

## Validation

Config: `--bw 50 --delay 10ms --buf 1`.

| Check | Expected | Observed |
|-------|----------|----------|
| Printed RTT / BDP / B | 20 ms, ~83 pkts, B=83 | `RTT_min = 20 ms, BDP = 83 pkts, B = 1.0 x BDP = 83 pkts` |
| `tc qdisc show dev s1-eth1` | `netem limit 83` | `qdisc netem ... limit 83` ([validation_tc.txt](data/validation/validation_tc.txt)) |
| Ping RTT | ~20 ms, stable | ~20.1 ms after ARP (first sample 41.8 ms) |
| Cubic iperf3 (receiver) | ~47–48 Mbps | **47.5 Mbps** receiver / 47.8 Mbps sender |

Raw files: [data/validation/](data/validation/).

The ~5% gap below 50 Mbps is Ethernet/IP/TCP header overhead on a 1500 B MTU path, which matches the handout.

---

## E1. Single flow, cwnd(t)

Config: `--bw 50 --delay 10ms --buf 1`. Five trials each of reno, cubic, bbr.

**Plot:** [plots/e1_cwnd.png](plots/e1_cwnd.png) (one trial per algorithm; CUBIC model overlay on the CUBIC trace).

```bash
python3 project-cc/analysis/plot_e1.py
```

**Expected shapes**

- **Reno:** AIMD sawtooth (linear growth, halve on loss).
- **CUBIC:** cubic growth toward `W_max`, drop to `0.7 W_max` on loss (`C_c=0.4`, `β=0.7`).
- **BBR:** ProbeBW gain cycling with a periodic ProbeRTT dip (~every 10 s).

*(Fill in measured trends and deviations after full E1 data is in `data/e1/`.)*

---

## E2. Vary B / BDP

Configs: `--buf 0.1`, `1`, `4` with the same bw/delay. Five trials × three algorithms.

**Plot:** [plots/e2_delay_util.png](plots/e2_delay_util.png) — queueing delay vs buffer (with prediction `buf × RTT_min`) and utilization `U = x/C`.

```bash
python3 project-cc/analysis/plot_e2.py
```

**Expected**

- Loss-based flows fill the buffer → queueing delay approaches `B/C = buf × RTT_min`.
- Shallow buffer (`buf=0.1`): loss-based utilization falls below 1 after each backoff.
- BBR keeps the queue near empty across buffer sizes.

*(Fill in measured trends after `data/e2/` is complete.)*

---

## Layout

```
project-cc/
  dumbbell.py          # completed topology (Member A)
  gen_cmds.py          # Mininet CLI command generator (Member A)
  cmds/                # generated experiment scripts
  scripts/             # keepawake.sh, run_experiment.sh
  analysis/
    ccparse.py         # shared parsers (Member B owns; stub provided)
    plot_e1.py plot_e2.py
  data/{validation,pilot,e1,e2,...}/
  plots/
```
