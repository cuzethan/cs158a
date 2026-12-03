"""E3: two flows, same algorithm, different RTTs (snd0 short, snd1 long).

Prints x0 / x1 next to the measured RTT1 / RTT0 and its square (mean plus/minus
std over the 5 trials) and plots Jain's index over time (5 s sliding window).
plot_e6.py reuses run() on data/e6.

Run: python3 analysis/plot_e3.py
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'analysis'))
from ccparse import jain, mean_std, parse_iperf, parse_ss  # noqa: E402

TRIALS = range(1, 6)
WINDOW = 10  # 10 intervals of 0.5 s = 5 s


def mean_rtt(ss_file):
    """Mean RTT (ms) of one flow, skipping the first 5 s (slow start)."""
    return np.nanmean([s['rtt'] for s in parse_ss(ss_file) if s['t'] >= 5])


def jain_over_time(json0, json1):
    """Jain's index of the two flows over a sliding 5 s window. Returns (t, J)."""
    x0 = [mbps for _, mbps in parse_iperf(json0)['intervals']]
    x1 = [mbps for _, mbps in parse_iperf(json1)['intervals']]
    ends = range(WINDOW, min(len(x0), len(x1)) + 1)
    t = [i * 0.5 for i in ends]
    J = [jain([np.mean(x0[i - WINDOW:i]), np.mean(x1[i - WINDOW:i])]) for i in ends]
    return t, J


def run(data, prefix, algs, title, out):
    """Print the ratio table and save the Jain-vs-time plot for E3 (or E6)."""
    print('| Algorithm | x0 / x1 | RTT1 / RTT0 | (RTT1 / RTT0)² |')
    print('|---|---|---|---|')
    for alg in algs:
        x_ratio, rtt_ratio, curves = [], [], []
        for t in TRIALS:
            base = data / f'{prefix}_{alg}_t{t}'
            x0 = parse_iperf(f'{base}_snd0.json')['x']
            x1 = parse_iperf(f'{base}_snd1.json')['x']
            r0 = mean_rtt(f'{base}_snd0_ss.txt.gz')
            r1 = mean_rtt(f'{base}_snd1_ss.txt.gz')
            x_ratio.append(x0 / x1)
            rtt_ratio.append(r1 / r0)
            curves.append(jain_over_time(f'{base}_snd0.json', f'{base}_snd1.json'))

        cols = [mean_std(x_ratio), mean_std(rtt_ratio), mean_std(np.square(rtt_ratio))]
        print(f'| {alg} | ' + ' | '.join(f'{m:.2f} ± {s:.2f}' for m, s in cols) + ' |')

        # Average J(t) over the trials; the shaded band is plus/minus one std.
        n = min(len(J) for _, J in curves)
        J = np.array([J[:n] for _, J in curves])
        t = curves[0][0][:n]
        mean, std = J.mean(axis=0), J.std(axis=0, ddof=1)
        line, = plt.plot(t, mean, label=alg)
        plt.fill_between(t, mean - std, mean + std, color=line.get_color(), alpha=0.2)

    plt.axhline(1.0, color='k', ls='--', lw=1, label='J = 1 (equal share)')
    plt.ylim(0.45, 1.05)
    plt.xlabel('time (s)')
    plt.ylabel("Jain's fairness index J (5 s window)")
    plt.title(f'{title}: fairness over time (mean ± std over 5 trials)')
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.savefig(out, dpi=150)
    print(f'saved {out}')


if __name__ == '__main__':
    run(ROOT / 'data' / 'e3', 'e3_d40', ['reno', 'cubic'], 'E3',
        ROOT / 'plots' / 'e3_jain.png')
