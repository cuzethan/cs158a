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

## E3. Two flows, same algorithm, different RTTs

Config: `--bw 50 --delay 10ms --delay1 40ms --buf 1`. snd0 (short RTT) and snd1 (long RTT) run the same algorithm; 5 trials each of reno and cubic. RTTs are the mean `rtt` from each sender's ss samples (after 5 s).

```bash
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e3_d40   # in the VM
python3 project-cc/analysis/plot_e3.py                               # prints the table, saves the plot
```

| Algorithm | x0 / x1 | RTT1 / RTT0 | (RTT1 / RTT0)² |
|---|---|---|---|
| reno | 2.54 ± 0.32 | 2.94 ± 0.01 | 8.66 ± 0.07 |
| cubic | 1.48 ± 0.19 | 2.74 ± 0.00 | 7.53 ± 0.02 |

x0 / x1 > 1 means the short-RTT flow (snd0) got more. Mean ± std over 5 trials.

![E3 Jain's index vs time](plots/e3_jain.png)

Jain's index over a sliding 5 s window; line = mean over 5 trials, band = ± 1 std.

**Expected.** Reno: x0 / x1 ≈ RTT1 / RTT0 (or closer to its square with drop-tail). CUBIC: less RTT-dependent.

**Observed.** Reno: x0 / x1 = 2.54, near RTT1 / RTT0 = 2.94 and far from 8.66; J stays ≈ 0.82–0.85. CUBIC: x0 / x1 = 1.48; J converges to ≈ 0.97 within ~20 s. Measured RTT ratio (≈ 2.9) is below the configured 80 / 20 = 4.

**Explaining The Results**

**Reno Result:**
The short RTT flow gets about 2.5x the bandwidth under Reno. Reno increases its congestion window each time the sender receives an ACK, this means the window growth is inversely related to the RTT. So, snd0, with the shorter RTT gets ACKs back faster and grows its window faster during both slow start and AIMD. Even with equal windows, snd0 would still send its window more often, which on its own predicts x0/x1 should be equal to RTT1/RTT0. The 2.54 we measured is closer to this plain ratio (2.94) rather than the squared version (8.66), most likely because the losses were not synchronized. Since snd0 sends more, it will encounter more losses, which keeps it from growing beyond what we measured to the larger size the squared prediction assumes it can reach. 

**CUBIC Result:**
When we use the CUBIC instead the short RTT flow gets more of the bandwidth, but not as much compared to under Reno, 1.5x rather than 2.5x. Also the Jain’s index converges to above 0.90 within 20 seconds of starting. The main reason that I think CUBIC is fairer is that after completing the slow start part, the congestion window then grows based on seconds since the last measured loss. Because it’s based on the seconds instead of the number of round trips like in slow start and Reno, both of the flows end up climbing the curve at the same pace. If the windows were equal sizes it would still give the short flow a majority of the bandwidth due to the RTT1/RTT0 = 2.74x because it sends out its window size more frequently than longer RTT. The 1.48 is lower than that which could suggest that the long flow actually is holding a larger window size. Most likely this could be due to the fact that the short flow sends more and thus will encounter more losses, which in return would cause the curve to restart more often. Two factors still give the shorter RTT flow an advantage in the bandwidth. Firstly, because the slow start is dependent on the speed of which ACKs arrive, snd0 will reach the threshold quicker.  Secondly CUBIC will compare its own window size to a simulated window size from Reno and then use the larger one. Because the growth of this window is dependent on RTT, it can exceed the plateau in the CUBIC function only for the short RTT whereas the long RTT flow simulated Reno doesn’t grow fast enough to beat the curve.


---

## E4. BBR vs CUBIC

Config: `--bw 50 --delay 10ms --buf <0.1|1|4>`. BBR on snd0, CUBIC on snd1; 5 trials per buffer size.

```bash
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e4_b0.1   # in the VM, one per buffer size
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e4_b1
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e4_b4
python3 project-cc/analysis/plot_e4.py                                # prints the table, saves the plot
```

| --buf | BBR share | CUBIC share | Jain |
|---|---|---|---|
| 0.1 | 0.96 ± 0.00 | 0.04 ± 0.00 | 0.537 ± 0.002 |
| 1 | 0.89 ± 0.00 | 0.11 ± 0.00 | 0.620 ± 0.006 |
| 4 | 0.40 ± 0.02 | 0.60 ± 0.02 | 0.958 ± 0.016 |

Share = x_i / (x0 + x1). Mean ± std over 5 trials.

![E4 share and Jain's index vs buffer](plots/e4_share_jain.png)

**Expected.** BBR dominates with shallow buffers; CUBIC can win with deep buffers.

**Observed.** BBR takes 96% at `--buf 0.1` and 89% at `--buf 1`; CUBIC takes 60% at `--buf 4`. Jain rises from 0.54 to 0.96 as the buffer grows.

**Explaining The Results**
The results match our expectations that BBR would dominate shallow buffer sizes and CUBIC could win in deeper buffers. BBR, in contrast to CUBIC, works by estimating the bottleneck bandwidth and the minimum RTT and then attempts to keep a product of those two, known as the Bandwidth Delay Product or BDP, of bytes in flight at any time. This means that BBR doesn’t directly account for the buffer; instead, it will maximize the pipe. Hence, when we set the buffer size to 0.1x the BDP value, we noticed that BBR captures 96% of the available bandwidth. This is no surprise because it can quickly probe at what maximum bandwidth it can transmit at and then continue at that bandwidth. The key is that when BBR experiences loss by sending too much, it doesn’t affect its sending rate. On the other hand, CUBIC is heavily affected by the loss it encounters and thus reduces its window size, which will be hard to increase after the reductions because the next loss arrives before CUBIC can climb back up. This pattern continues even with a buffer size equal to the BDP as BBR still dominates 89% of the bandwidth. Only once we increased the buffer to be 4x as large as the BDP did we see the control of the bandwidth switch to CUBIC. This makes sense because CUBIC will continue to grow its congestion window until it experiences a loss, which will take a while to occur with such a large buffer space, so it fills most of the queue. Therefore, CUBIC controls the buffer spaces and consistently beats BBR. It's noteworthy to mention that CUBIC only controls 60%, which is nowhere near the type of domination we saw from BBR in the tiny and small buffer configurations. This can be attributed to the fact that, unlike CUBIC, BBR doesn’t react to loss, so CUBIC's overflow doesn’t push BBR down. Along with that, since CUBIC’s queue never drained, BBR’s minimum RTT estimate rose, which inflated the in-flight target allowing it to hold 40% of the bandwidth.

---

## Layout

```
project-cc/
  dumbbell.py          # completed topology (Member A)
  gen_cmds.py          # Mininet CLI command generator (Member A)
  cmds/                # generated experiment scripts
  scripts/             # keepawake.sh, run_experiment.sh
  analysis/
    ccparse.py         # shared parsers (Member B)
    plot_e1.py plot_e2.py plot_e3.py plot_e4.py
  data/{validation,pilot,e1,e2,...}/
  plots/
```
