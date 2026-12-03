"""E4: one BBR flow (snd0) against one CUBIC flow (snd1), across buffer sizes.

Prints and plots the BBR share x0 / (x0 + x1) and Jain's index against the
buffer size (mean ± std over the 5 trials).

Run: python3 analysis/plot_e4.py
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'analysis'))
from ccparse import jain, mean_std, parse_iperf  # noqa: E402

DATA = ROOT / 'data' / 'e4'
BUFS = ['0.1', '1', '4']
TRIALS = range(1, 6)


def trial(buf, t):
    """BBR share and Jain's index of one trial."""
    x0 = parse_iperf(DATA / f'e4_b{buf}_t{t}_snd0.json')['x']  # BBR
    x1 = parse_iperf(DATA / f'e4_b{buf}_t{t}_snd1.json')['x']  # CUBIC
    return x0 / (x0 + x1), jain([x0, x1])


def main():
    share, fair = [], []
    print('| --buf | BBR share | CUBIC share | Jain |')
    print('|---|---|---|---|')
    for b in BUFS:
        shares, jains = zip(*(trial(b, t) for t in TRIALS))
        share.append(mean_std(shares))
        fair.append(mean_std(jains))
        m, s = share[-1]
        # The two shares add to 1, so CUBIC's share is 1 - BBR's with the same std.
        print(f'| {b} | {m:.2f} ± {s:.2f} | {1 - m:.2f} ± {s:.2f} '
              f'| {fair[-1][0]:.3f} ± {fair[-1][1]:.3f} |')

    x = [float(b) for b in BUFS]
    fig, (ax_s, ax_j) = plt.subplots(1, 2, figsize=(11, 4.5))
    ax_s.errorbar(x, [m for m, _ in share], yerr=[s for _, s in share],
                  marker='o', capsize=4, label='BBR (snd0)')
    ax_s.errorbar(x, [1 - m for m, _ in share], yerr=[s for _, s in share],
                  marker='o', capsize=4, label='CUBIC (snd1)')
    ax_s.axhline(0.5, color='k', ls='--', lw=1, label='equal share')
    ax_s.set_ylim(0, 1)
    ax_s.set_ylabel('throughput share x_i / (x0 + x1)')
    ax_s.set_title('E4: each flow\'s share vs buffer')

    ax_j.errorbar(x, [m for m, _ in fair], yerr=[s for _, s in fair],
                  marker='o', capsize=4, color='tab:green', label='Jain')
    ax_j.axhline(1.0, color='k', ls='--', lw=1, label='J = 1 (equal share)')
    ax_j.set_ylim(0.45, 1.05)
    ax_j.set_ylabel("Jain's fairness index J")
    ax_j.set_title("E4: Jain's index vs buffer")

    for ax in (ax_s, ax_j):
        ax.set_xscale('log')
        ax.set_xticks(x)
        ax.set_xticklabels(BUFS)
        ax.set_xlabel('buffer size B (× BDP)')
        ax.grid(True, alpha=0.3)
        ax.legend()

    fig.tight_layout()
    out = ROOT / 'plots' / 'e4_share_jain.png'
    fig.savefig(out, dpi=150)
    print(f'saved {out}')


if __name__ == '__main__':
    main()
