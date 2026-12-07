# TCP Congestion Control Study: Reno vs CUBIC vs BBR

Emulated dumbbell experiments in Mininet comparing loss-based (Reno, CUBIC) and model-based (BBR) congestion control.

## How to run

### Environment

We ran the experiments in this environment:

| Item                | Value                                                     |
| ------------------- | --------------------------------------------------------- |
| Kernel (`uname -r`) | 7.0.0-44-generic                                          |
| VM                  | Multipass 1.17.0, Ubuntu 26.04.1 LTS, on an Apple Macbook |
| CPU cores (`nproc`) | 2                                                         |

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

```bash
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh validation   # in the VM
```

| Check | Expected | Observed |
|---|---|---|
| Printed RTT / BDP / B | 20 ms, ~83 pkts, B = 83 | `RTT_min = 20 ms, BDP = 83 pkts, B = 1.0 x BDP = 83 pkts` |
| `tc qdisc show dev s1-eth1` | `netem limit 83` | `qdisc netem ... limit 83` ([validation_tc.txt](data/validation/validation_tc.txt)) |
| Ping RTT | ~20 ms, stable after ARP | ~20.1 ms (first sample 41.8 ms from ARP) |
| Cubic iperf3 (receiver) | ~47–48 Mbps | **47.5 Mbps** receiver / 47.8 Mbps sender |

Raw files: [data/validation/](data/validation/).

**Expected:** The bottleneck queue is 83 packets, ping reports a flat RTT_min near 20 ms, and a single cubic flow fills most of the 50 Mbps link.

**Observation:** All three checks match. After the first ping (ARP), every RTT is 20.1–20.2 ms, so the Apple Silicon keep-awake loops are working and netem delays are not late. Receiver throughput is 47.5 Mbps, about 5% below `--bw 50`.

**Explaination:** The gap below 50 Mbps is Ethernet/IP/TCP header overhead on a 1500 B MTU path, which is what the handout predicts. `limit 83` confirms that `--buf 1` was converted to packets as `round(BDP)` with BDP = C × RTT_min / (8 × MTU). We use the measured ping RTT_min = 20.1 ms as the empty-queue baseline in E2.

---

## E1. Single flow, cwnd(t)

Config: `--bw 50 --delay 10ms --buf 1`. One flow on snd0 → rcv0; 5 trials each of reno, cubic, and bbr. The plot shows trial 1 of each algorithm; the CUBIC panel also overlays the handout model \(W(t) = C_c(t - K)^3 + W_{\max}\) with \(C_c = 0.4\) and \(\beta = 0.7\).

```bash
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e1_b1   # in the VM
python3 project-cc/analysis/plot_e1.py
```

| Algorithm | steady-state x (Mbps) | mean cwnd (pkts) | mean RTT (ms) | queueing delay (ms) |
|---|---|---|---|---|
| reno | 46.7 ± 1.7 | 127 | 30.6 | 10.5 |
| cubic | 47.2 ± 0.4 | 140 | 34.0 | 13.9 |
| bbr | 45.9 ± 1.9 | 182 | 23.8 | 3.7 |

Throughput is mean ± std of steady-state x (iperf intervals with start ≥ 5 s) over 5 trials. cwnd / RTT / queueing delay are from the trial-1 ss samples after 5 s; queueing delay = mean rtt − RTT_min.

![E1 cwnd vs time](plots/e1_cwnd.png)

cwnd(t) for one 60 s trial of each algorithm. The dashed curve on CUBIC is the model fit from one post-loss epoch with \(W_{\max} = 166\).

**Expected.** Reno: AIMD sawtooth (linear growth, halve on loss). CUBIC: cubic growth toward \(W_{\max}\), drop to \(0.7\,W_{\max}\) on loss. BBR: ProbeBW plateau with a ProbeRTT dip about every 10 s. All three should reach near-link throughput with `--buf 1`.

**Observed.**

- Reno settles into a clear sawtooth between about 80 and 160 packets after slow start, with roughly linear climbs and sharp halvings.
- CUBIC oscillates between about 80 and 170 packets. After a loss near \(W_{\max} \approx 166\), cwnd drops to roughly \(0.7 \times 166 \approx 116\), matching \(\beta = 0.7\). The model overlay tracks the start of the recovery, then rises above the measured trace because the next loss arrives before the cubic curve can climb far.
- BBR holds a flat window near 180–190 packets, with brief dips to a few packets at ~10 s, 20 s, 31 s, 41 s, and 51 s (ProbeRTT). Throughput for all three is 46–47 Mbps, close to the Validation cubic run.

**Explaining The Results**

**Reno.** With `--buf 1`, the path holds about BDP + B = 166 packets before overflow. Reno grows cwnd by about one packet per RTT until the queue fills and a drop halves the window, which is the AIMD loop from lecture. The measured mean cwnd (127 packets) sits between BDP (83) and BDP + B (166), so the link stays busy (U ≈ 0.93) while the queue fills and drains with the sawtooth. Mean queueing delay is 10.5 ms, about half of \(B/C = 20.1\) ms, which is what you expect when you average over a sawtooth that reaches a full buffer only at the peaks.

**CUBIC.** Linux CUBIC cuts to \(0.7\,W_{\max}\) rather than half, so the floor of the oscillation stays higher than Reno's and the mean window (140) and mean queueing delay (13.9 ms) are both larger. The handout cubic formula describes growth *between* losses; in our 60 s run, losses keep arriving every few seconds, so the window never stays in the steep part of the curve long enough for the model to keep matching. That is why the dashed overlay peels away upward: the assumption “no further loss until \(W_{\max}\)” does not hold on this drop-tail link.

**BBR.** BBR targets about one BDP in flight using its bandwidth and min-RTT estimates, so it does not need to fill the 83-packet buffer to stay at rate. Mean RTT stays only 3.7 ms above RTT_min, and the ProbeRTT dips every ~10 s match the design that briefly drains the queue to refresh RTprop. Throughput is still ~46 Mbps because pacing, not a loss-driven window, sets the rate. The early spike near 300 packets is startup / first bandwidth probe before the estimate settles.

---

## E2. Vary B / BDP

Configs: `--bw 50 --delay 10ms --buf <0.1|1|4>`. Single flow; 5 trials × three algorithms at each buffer size (45 trials). Queueing delay = mean ss `rtt` (after 5 s) − Validation RTT_min. Prediction for a *full* buffer is \(B/C = \texttt{buf} \times \texttt{RTT_min}\). Utilization \(U = x / C\) with \(C = 50\) Mbps.

```bash
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e2_b0.1   # in the VM, one per buffer size
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e2_b1
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e2_b4
python3 project-cc/analysis/plot_e2.py
```

| --buf | pred. B/C (ms) | reno qdelay (ms) | cubic qdelay (ms) | bbr qdelay (ms) | reno U | cubic U | bbr U |
|---|---|---|---|---|---|---|---|
| 0.1 | 2.0 | 0.5 ± 0.1 | 0.4 ± 0.0 | 0.6 ± 0.0 | 0.725 ± 0.031 | 0.805 ± 0.022 | 0.927 ± 0.003 |
| 1 | 20.1 | 10.5 ± 0.1 | 14.9 ± 0.4 | 3.6 ± 0.3 | 0.944 ± 0.005 | 0.952 ± 0.002 | 0.933 ± 0.003 |
| 4 | 80.4 | 58.1 ± 0.3 | 65.3 ± 1.0 | 5.7 ± 4.8 | 0.953 ± 0.004 | 0.952 ± 0.003 | 0.915 ± 0.046 |

Mean ± std over 5 trials.

![E2 queueing delay and utilization vs buffer](plots/e2_delay_util.png)

Left: queueing delay vs buffer size, with the full-buffer prediction. Right: link utilization \(U = x/C\).

**Expected.** Loss-based flows fill the buffer, so queueing delay climbs toward \(B/C = \texttt{buf} \times \texttt{RTT_min}\) (bufferbloat). With `--buf 0.1`, loss-based utilization should fall below 1 after each backoff. BBR should keep the queue near empty at every buffer size.

**Observed.** Reno and CUBIC delay rise with buffer size (0.5 → 10.5 → 58 ms for Reno; 0.4 → 14.9 → 65 ms for CUBIC), always below the peak prediction. At `--buf 0.1`, Reno utilization is only 0.73 and CUBIC 0.81, while BBR stays at 0.93. At `--buf 1` and `4`, Reno/CUBIC sit near U ≈ 0.95. BBR’s queueing delay stays under 6 ms at every buffer; at `--buf 4` its utilization is 0.92 ± 0.05, slightly lower and noisier than the loss-based flows.

**Explaining The Results**

**Why loss-based delay tracks buffer size but stays below the prediction.** The dashed line is the *peak* wait for a packet that joins a full queue, \(B/C\). Reno and CUBIC only reach that full queue at the top of each sawtooth; after a loss the window shrinks and part of the queue drains, so the time-averaged queueing delay is lower than the peak. At `--buf 1`, Reno’s average (10.5 ms) is about half of 20.1 ms, consistent with averaging a triangle between an empty-ish queue and a full one. CUBIC’s higher average (14.9 ms, and 65 ms at `--buf 4`) matches its gentler \(\beta = 0.7\) cut: the window and queue stay larger between losses, so bufferbloat is worse than Reno’s for the same buffer.

**Why shallow buffers hurt Reno/CUBIC utilization.** With `--buf 0.1`, B ≈ 8 packets. After a loss, Reno halves cwnd and often falls below the BDP (83 packets), so the pipe is not full and \(x \approx \texttt{cwnd}/\texttt{RTT} < C\). That is the classic “buffer too small for AIMD” case from lecture: you need about one BDP of buffering for a single Reno flow so that halving does not idle the link. CUBIC cuts less deeply, so its U (0.81) is higher than Reno’s (0.73), but both are still well below BBR.

**Why BBR avoids bufferbloat.** BBR paces near its BtlBw estimate and aims for about one BDP in flight, so extra buffer space is mostly unused. Queueing delay stays a few milliseconds even when `--buf 4` would let a loss-based flow build ~80 ms of delay. Utilization at `--buf 0.1` is already 0.93 because BBR does not need a large drop-tail queue to discover the rate. The slightly lower and more variable U at `--buf 4` (0.915 ± 0.046) is consistent with BBR’s periodic ProbeRTT / ProbeBW cycling interacting with a very deep queue: the delay error bar is also larger (5.7 ± 4.8 ms), so some trials briefly queued more than others, but still nowhere near the loss-based 60 ms averages.

**The utilization–delay trade-off.** E2’s point is visible in the two panels together: giving Reno/CUBIC a deeper buffer buys U ≈ 0.95 at the cost of tens of milliseconds of standing queue, while BBR keeps U high and delay low without that trade-off.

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

## E5. Random (non-congestion) loss

Config: `--bw 50 --delay 10ms --buf 1 --loss <0.01|0.1|0.5|1|2>`, so p = loss / 100 = 0.0001 to 0.02. Loss applies only to data packets (s1 → s2). Single flow; 5 trials each of reno, cubic, bbr per loss rate (75 trials).

```bash
for c in e5_l0.01 e5_l0.1 e5_l0.5 e5_l1 e5_l2; do                     # in the VM, one network start each
  bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh $c
done
python3 project-cc/analysis/plot_e5.py                                # prints both tables, saves the plot
```

### Results

| --loss | p | reno (Mbps) | cubic (Mbps) | bbr (Mbps) | Reno RTT (ms) | Mathis (Mbps) |
|---|---|---|---|---|---|---|
| 0.01 | 0.0001 | 44.4 ± 0.7 | 46.6 ± 0.3 | 46.6 ± 0.3 | 27.1 ± 0.9 | 49.9 ± 0.1 |
| 0.1 | 0.001 | 22.9 ± 1.4 | 21.6 ± 1.3 | 47.0 ± 0.2 | 20.5 ± 0.0 | 21.9 ± 0.0 |
| 0.5 | 0.005 | 9.6 ± 0.3 | 8.8 ± 0.5 | 46.9 ± 0.1 | 20.9 ± 0.0 | 9.6 ± 0.0 |
| 1 | 0.01 | 6.6 ± 0.2 | 5.8 ± 0.3 | 46.6 ± 0.1 | 21.3 ± 0.1 | 6.7 ± 0.0 |
| 2 | 0.02 | 4.5 ± 0.2 | 3.9 ± 0.2 | 46.2 ± 0.0 | 21.8 ± 0.1 | 4.6 ± 0.0 |

Throughput is the steady-state x (intervals that start at 5 s or later), mean ± std over 5 trials. Mathis = (MSS / RTT) · √(3 / (2p)) with MSS = 1448 B and each Reno trial's own mean RTT from its ss samples, capped at C = 50 Mbps.

![E5 throughput vs loss rate, with the Mathis model](plots/e5_mathis.png)

Supporting numbers (means over 5 trials). The retransmission rate is retransmitted packets / all packets sent, from the iperf3 sender summary; cwnd and RTT are from the ss samples after 5 s.

| p | Algorithm | retransmission rate | mean cwnd (pkts) | mean RTT (ms) | cwnd / RTT (Mbps) | measured x (Mbps) |
|---|---|---|---|---|---|---|
| 0.0001 | reno | 0.0012 | 107.0 | 27.1 | 45.8 | 44.4 |
| 0.0001 | cubic | 0.0004 | 116.1 | 28.3 | 47.5 | 46.6 |
| 0.0001 | bbr | 0.0013 | 186.9 | 24.4 | 88.9 | 46.6 |
| 0.001 | reno | 0.0017 | 41.0 | 20.5 | 23.2 | 22.9 |
| 0.001 | cubic | 0.0011 | 38.3 | 20.4 | 21.7 | 21.6 |
| 0.001 | bbr | 0.0018 | 178.6 | 23.5 | 88.0 | 47.0 |
| 0.005 | reno | 0.0064 | 17.3 | 20.9 | 9.6 | 9.6 |
| 0.005 | cubic | 0.0050 | 15.8 | 20.9 | 8.7 | 8.8 |
| 0.005 | bbr | 0.0057 | 154.4 | 22.9 | 78.0 | 46.9 |
| 0.01 | reno | 0.0110 | 12.1 | 21.3 | 6.6 | 6.6 |
| 0.01 | cubic | 0.0100 | 10.7 | 21.4 | 5.8 | 5.8 |
| 0.01 | bbr | 0.0108 | 143.0 | 22.4 | 74.1 | 46.6 |
| 0.02 | reno | 0.0198 | 8.5 | 21.8 | 4.5 | 4.5 |
| 0.02 | cubic | 0.0194 | 7.2 | 22.1 | 3.8 | 3.9 |
| 0.02 | bbr | 0.0210 | 150.0 | 21.9 | 79.5 | 46.2 |

**Our Observations:**

- From p = 0.001 to 0.02, Reno is within one standard deviation of the Mathis prediction at every loss rate (22.9 vs 21.9, 9.6 vs 9.6, 6.6 vs 6.7, 4.5 vs 4.6 Mbps).
- At p = 0.0001, Mathis predicts about 52 Mbps, more than C, so the prediction is capped. All three algorithms run near the link limit (44.4 to 46.6 Mbps), with Reno the lowest.
- CUBIC is 6–13% **below** Reno for p ≥ 0.001.
- BBR stays at 46.2–47.0 Mbps at every loss rate. From p = 0.0001 to 0.02, Reno and CUBIC lose about 90% of their throughput.

**Explaining The Results**

**1. Reno matches the Mathis model.**

- Reno treats every lost packet as congestion. It halves its window after each loss and then regrows it by only 1 packet per RTT.
- So with more random loss, the window never gets large. Throughput falls proportionally to 1/√p: meaning 4× the loss gives half the throughput.
- The Mathis formula represents exactly this behavior. Reno stayed within one standard deviation of it from p = 0.001 to 0.02.

**2. At the smallest p, the link limits throughput, not loss.** Mathis predicts more than 50 Mbps there, which the link can't carry. Reno reached 44.4 Mbps, the lowest of the three, because each halving briefly drops its window below what the link needs to stay full.

**3. CUBIC does slightly worse than Reno (6–13% lower).**

- CUBIC cuts its window after every loss by 30% instead of 50%.
- Its fast regrowth is planned over about 2 s. Random losses arrive much sooner than that, so CUBIC rarely gets to use it.
- Its average window was 7–15% smaller than Reno's.

**4. BBR is almost unaffected (about 46–47 Mbps at every p).** BBR measures the delivery rate and sends at that rate. It doesn't slow down when a packet is lost, so random loss barely changes its throughput.

**Main takeaway:** loss-based algorithms (Reno, CUBIC) can't tell random loss from congestion, so they slow down. This is because Reno and CUBIC never measure the link's capacity or its queue, only loss is their congestion signal.   

So to Reno and Cubic, loss due to full buffer and loss due to randomness looks exactly the same, making them react to every loss the same way (Reno halves window, CUBIC cuts by 30%).   

However, BBR ignores loss and keeps the link nearly full. BBR measures the delivery rate and the minimum RTT to decide how fast to send, and random loss doesn't affect those measurements. At p = 0.02, 98% of packets still arrive, so the measured delivery rate stays close to 50 Mbps. So because of all this, BBR keeps sending at around the link capacity, and resending lost packets doesn't lower its rate.

---

## E6. Our experiment: Two BBR flows, different RTTs, small and larger buffer size

Previously, in E3, the short-RTT flow won (2.54× with Reno, 1.48× with CUBIC). We want to test this again but with using BBR instead. Additionally, this time we want to test how a smaller buffer size vs. a larger buffer size impacts this.

**Hypothesis:** We expect BBR to reverse E3 results and give the **long-RTT** flow the larger share (x0 / x1 < 1). This is because BBR caps its cwnd at 2 × bandwidth estimate × min RTT, so the 80 ms flow is allowed about 4× more data in flight than the 20 ms flow.

Config: same as E3, with BBR on both senders: `--bw 50 --delay 10ms --delay1 40ms`, so snd0 has RTT_min = 20 ms and snd1 has RTT_min = 80 ms. Both flows start together and run 60 s. 5 trials at each of two buffer sizes: `--buf 1` (83 packets, as in E3) and `--buf 4` (333 packets).

```bash
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e6_d40      # in the VM, --buf 1
bash /home/ubuntu/repo/project-cc/scripts/run_experiment.sh e6_d40_b4   # in the VM, --buf 4
python3 project-cc/analysis/plot_e6.py                                  # prints the tables, saves both plots
```

### Results

| --buf | x0 / x1 | RTT1 / RTT0 |
|---|---|---|
| 1 | 1.02 ± 0.04 | 2.54 ± 0.01 |
| 4 | 0.12 ± 0.02 | 1.78 ± 0.01 |

| --buf | Flow | x (Mbps) | mean RTT (ms) | BBR bw estimate (Mbps) | cwnd (pkts) | retransmitted share of bytes |
|---|---|---|---|---|---|---|
| 1 | snd0 (20 ms) | 23.7 ± 0.4 | 39.0 ± 0.2 | 27.4 ± 0.5 | 106 ± 2 | 0.094 ± 0.003 |
| 1 | snd1 (80 ms) | 23.3 ± 0.5 | 99.2 ± 0.3 | 26.6 ± 0.5 | 357 ± 11 | 0.091 ± 0.005 |
| 4 | snd0 (20 ms) | 5.1 ± 0.6 | 78.3 ± 0.8 | 6.5 ± 1.0 | 35 ± 4 | 0.018 ± 0.006 |
| 4 | snd1 (80 ms) | 41.7 ± 0.7 | 139.4 ± 0.7 | 43.9 ± 0.5 | 610 ± 6 | 0.008 ± 0.002 |

Mean ± std over 5 trials. x0 / x1 > 1 means the short-RTT flow (snd0) got more. RTT, cwnd and the BBR bandwidth estimate come from each sender's ss samples after the first 5 s. BBR's min-RTT estimate was 20.0 and 80.0 ms in every run. The retransmitted share is `bytes_retrans / bytes_sent` at the end of the trial.

![E6 at --buf 1: Jain's index vs time](plots/e6_jain.png)

![E6 at --buf 4: Jain's index vs time](plots/e6_b4_jain.png)

Jain's index over a sliding 5 s window. The line is the mean over 5 trials, and the band is ± 1 std.

**Our Observations:**

- At `--buf 1`, the hypothesis is **not supported**. The flows split the link evenly (23.7 and 23.3 Mbps), and Jain's index reaches about 0.99 within 10 s. Both flows retransmit about 9% of their bytes.
- At `--buf 4`, the hypothesis **is supported**. We found snd1 gets 41.7 Mbps and snd0 only 5.1 Mbps, so snd1 takes about 89% of the link. Jain's index falls from 0.92 at 5 s to about 0.6 after 30 s. Retransmits fall below 2%.
- At both buffer sizes, the two flows together keep the link full (47.0 and 46.8 Mbps).

**Explaining The Results**

**1. BBR sends at its bandwidth estimate, and its cwnd is only a cap.** The cap is 2 × bandwidth estimate × min RTT. The flow that wins depends on whether that cap is a limitation for either flow, which  depends on the buffer.

**2. At** `--buf 1`**, neither cap limits, so the split is even.**

- The 83-packet buffer stays full: both RTTs are about 19 ms above their minimum, which equals the delay of a full queue (83 × 1500 B / 50 Mbps ≈ 20 ms).
- Each window allows more than the flow gets: cwnd / RTT is 31.5 Mbps for snd0 and 41.7 Mbps for snd1, against about 23.5 Mbps each. This means both flows send at around equal bandwidth estimates (27.4 and 26.6 Mbps).
- snd1's larger cap only adds packets that the full buffer drops, so it gives snd1 no advantage.
- The two estimates add up to 54 Mbps, more than the 50 Mbps link, because of BBR's 1.25× probing. BBR does not slow down on loss, so the buffer keeps overflowing, which also causes the around 9% of retransmits.

**3. However, at** `--buf 4`**, the cap limits the short-RTT flow, making long-RTT flow win.**

- The queue adds about 58 ms to both RTTs. That is almost 3× snd0's 20 ms minimum, but less than snd1's 80 ms minimum.
- The cap uses the minimum RTT, not the real RTT. snd0's window (35 packets) allows only 35 × 1448 B / 78.3 ms ≈ 5.2 Mbps, which matches its measured 5.1 Mbps.
- snd1's window (610 packets) is at its cap (2 × 43.9 Mbps × 80 ms ≈ 606 packets) and allows about 50.7 Mbps, so snd1 sends at its bandwidth estimate.
- The gap grows over time. snd0 delivers less, so its bandwidth estimate falls (19.2 Mbps in the first 10 s, about 5 Mbps after 20 s), so its cap shrinks further. snd1's estimate rises from 35.3 to about 44 Mbps.
- The queue is about three-quarters full on average (58 ms of a possible 80 ms), not always full, so fewer packets are dropped.

**Main takeaway:** We found BBR's fairness between flows with different RTTs depends on the buffer size. In a shallow buffer, BBR splits the link evenly. In a deep buffer, it favors the long-RTT flow, the opposite of Reno and CUBIC in E3.

---

## Layout

```
project-cc/
  dumbbell.py          # completed topology
  gen_cmds.py          # Mininet CLI command generator
  cmds/                # generated experiment scripts
  scripts/             # keepawake.sh, run_experiment.sh
  analysis/
    ccparse.py         # shared parsers
    plot_e1.py plot_e2.py plot_e3.py plot_e4.py plot_e5.py plot_e6.py
  data/{validation,pilot,e1,e2,...}/
  plots/
```
