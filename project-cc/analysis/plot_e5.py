"""E5: compare throughput of Reno, CUBIC and BBR under random loss with the Mathis model, print the tables and save plots/e5_mathis.png."""

import json
import math
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import NullFormatter, ScalarFormatter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'analysis'))
from ccparse import mean_std, parse_iperf, parse_ss  # noqa: E402

DATA = ROOT / 'data' / 'e5'
LOSSES = ['0.01', '0.1', '0.5', '1', '2']  # --loss values, in percent
ALGS = ['reno', 'cubic', 'bbr']
TRIALS = range(1, 6)
C_MBPS = 50.0   # bottleneck capacity C (--bw)
SKIP_S = 5.0    # skip slow start, as for the steady-state throughput


def ss_stats(ss_file):
    """Mean RTT (s), MSS (bytes) and mean cwnd (packets) of one flow after the first 5 s."""
    samples = [s for s in parse_ss(ss_file) if s['t'] >= SKIP_S]
    rtt_s = np.nanmean([s['rtt'] for s in samples]) / 1000
    mss = np.median([s['mss'] for s in samples if s['mss']])
    cwnd = np.mean([s['cwnd'] for s in samples])
    return rtt_s, mss, cwnd


def retrans_rate(json_file, mss):
    """Retransmitted packets / all packets sent, from the iperf3 sender summary."""
    sent = json.loads(Path(json_file).read_text())['end']['sum_sent']
    new_pkts = sent['bytes'] / mss
    return sent['retransmits'] / (new_pkts + sent['retransmits'])


def mathis_mbps(mss, rtt_s, p):
    """Mathis model throughput (Mbps) for loss rate p, capped at C."""
    x = (8 * mss / rtt_s) * math.sqrt(3 / (2 * p)) / 1e6
    return min(x, C_MBPS)


def trial(loss, alg, t):
    """All per-trial numbers: throughput, Mathis prediction, RTT, cwnd, cwnd / RTT, retransmission rate."""
    base = DATA / f'e5_l{loss}_{alg}_t{t}'
    rtt_s, mss, cwnd = ss_stats(f'{base}_ss.txt.gz')
    return {
        'x': parse_iperf(f'{base}.json')['x'],             # Mbps
        'mathis': mathis_mbps(mss, rtt_s, float(loss) / 100),
        'rtt': rtt_s * 1000,                                # ms
        'cwnd': cwnd,                                       # packets
        'cwnd_rate': 8 * mss * cwnd / rtt_s / 1e6,          # Mbps
        'retrans': retrans_rate(f'{base}.json', mss),
    }


def summarize(loss, alg):
    """Mean ± std over the 5 trials of every per-trial number."""
    rows = [trial(loss, alg, t) for t in TRIALS]
    return {k: mean_std([r[k] for r in rows]) for k in rows[0]}


def print_tables(res):
    """Throughput vs Mathis table, then the supporting window table."""
    print('| --loss | p | reno (Mbps) | cubic (Mbps) | bbr (Mbps) '
          '| Reno RTT (ms) | Mathis (Mbps) |')
    print('|---|---|---|---|---|---|---|')
    for loss in LOSSES:
        cells = [f'{m:.1f} ± {s:.1f}' for m, s in (res[loss][a]['x'] for a in ALGS)]
        reno = res[loss]['reno']
        print(f'| {loss} | {float(loss) / 100:g} | ' + ' | '.join(cells)
              + f' | {reno["rtt"][0]:.1f} ± {reno["rtt"][1]:.1f}'
              f' | {reno["mathis"][0]:.1f} ± {reno["mathis"][1]:.1f} |')

    print()
    print('| p | Algorithm | retransmission rate | mean cwnd (pkts) '
          '| mean RTT (ms) | cwnd / RTT (Mbps) | measured x (Mbps) |')
    print('|---|---|---|---|---|---|---|')
    for loss in LOSSES:
        for alg in ALGS:
            r = res[loss][alg]
            print(f'| {float(loss) / 100:g} | {alg} | {r["retrans"][0]:.4f} '
                  f'| {r["cwnd"][0]:.1f} | {r["rtt"][0]:.1f} '
                  f'| {r["cwnd_rate"][0]:.1f} | {r["x"][0]:.1f} |')


def plot(res):
    """Log-log throughput vs p for each algorithm, with the Mathis curve."""
    p = [float(loss) / 100 for loss in LOSSES]
    fig, ax = plt.subplots(figsize=(7.5, 5))
    for alg in ALGS:
        ms = [res[loss][alg]['x'] for loss in LOSSES]
        ax.errorbar(p, [m for m, _ in ms], yerr=[s for _, s in ms],
                    marker='o', capsize=4, label=f'{alg} (measured)')
    mathis = [res[loss]['reno']['mathis'] for loss in LOSSES]  # Mathis is a model of Reno
    ax.errorbar(p, [m for m, _ in mathis], yerr=[s for _, s in mathis],
                color='k', ls='--', marker='x', capsize=4,
                label='Mathis model (Reno RTT, capped at C)')
    ax.axhline(C_MBPS, color='gray', ls=':', lw=1, label=f'C = {C_MBPS:.0f} Mbps')
    ax.set_xscale('log')
    ax.set_yscale('log')
    ax.set_xticks(p)
    ax.set_xticklabels([f'{v:g}' for v in p])
    # Plain Mbps labels on the log y axis (the default shows only 10^1).
    ax.set_yticks([1, 2, 5, 10, 20, 50])
    ax.yaxis.set_major_formatter(ScalarFormatter())
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.set_xlabel('loss rate p (fraction of data packets dropped)')
    ax.set_ylabel('steady-state throughput x (Mbps)')
    ax.set_title('E5: throughput vs random loss (mean ± std over 5 trials)')
    ax.grid(True, which='both', alpha=0.3)
    ax.legend()
    fig.tight_layout()
    out = ROOT / 'plots' / 'e5_mathis.png'
    fig.savefig(out, dpi=150)
    print(f'saved {out}')


def main():
    res = {loss: {alg: summarize(loss, alg) for alg in ALGS} for loss in LOSSES}
    print_tables(res)
    plot(res)


if __name__ == '__main__':
    main()
