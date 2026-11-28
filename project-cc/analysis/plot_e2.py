#!/usr/bin/env python3
"""E2: queueing delay and utilization vs buffer size (buf in BDP units)."""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'analysis'))
from ccparse import mean_std, parse_iperf, parse_ping, parse_ss  # noqa: E402

DATA = ROOT / 'data' / 'e2'
VAL = ROOT / 'data' / 'validation'
PLOTS = ROOT / 'plots'
PLOTS.mkdir(exist_ok=True)

C_MBPS = 50.0
BUFS = (0.1, 1.0, 4.0)
ALGS = ('reno', 'cubic', 'bbr')
TRIALS = range(1, 6)


def buf_tag(buf: float) -> str:
    return f'b{int(buf)}' if float(buf) == int(buf) else f'b{buf}'


def ss_path(buf: float, alg: str, trial: int) -> Path | None:
    tag = buf_tag(buf)
    for name in (f'e2_{tag}_{alg}_t{trial}_ss.txt.gz',
                 f'e2_{tag}_{alg}_t{trial}_ss.txt'):
        p = DATA / name
        if p.exists():
            return p
    return None


def json_path(buf: float, alg: str, trial: int) -> Path | None:
    tag = buf_tag(buf)
    p = DATA / f'e2_{tag}_{alg}_t{trial}.json'
    return p if p.exists() else None


def rtt_min_ms() -> float:
    ping = VAL / 'validation_ping.txt'
    if ping.exists():
        return parse_ping(ping)['rtt_min_ms']
    return 20.0


def queueing_delay_ms(ss: Path, rtt_min: float) -> float:
    samples = parse_ss(ss)
    # Steady-state: skip first 5 s.
    rtts = [s['rtt'] for s in samples if s['t'] >= 5.0 and s['rtt'] == s['rtt']]
    if not rtts:
        return float('nan')
    return float(np.mean(rtts) - rtt_min)


def main() -> None:
    rtt_min = rtt_min_ms()
    pred = [b * rtt_min for b in BUFS]  # B/C = buf * RTT_min, in ms
    have_data = any(DATA.glob('e2_*'))

    fig, (ax_q, ax_u) = plt.subplots(1, 2, figsize=(11, 4.5))

    for alg in ALGS:
        q_means, q_stds = [], []
        u_means, u_stds = [], []
        for buf in BUFS:
            q_trials, u_trials = [], []
            for t in TRIALS:
                sp = ss_path(buf, alg, t)
                jp = json_path(buf, alg, t)
                if sp is not None:
                    q_trials.append(queueing_delay_ms(sp, rtt_min))
                if jp is not None:
                    u_trials.append(parse_iperf(jp)['x'] / C_MBPS)
            qm, qs = mean_std(q_trials)
            um, us = mean_std(u_trials)
            q_means.append(qm)
            q_stds.append(qs)
            u_means.append(um)
            u_stds.append(us)

        if have_data:
            ax_q.errorbar(BUFS, q_means, yerr=q_stds, marker='o', capsize=4, label=alg)
            ax_u.errorbar(BUFS, u_means, yerr=u_stds, marker='o', capsize=4, label=alg)

    ax_q.plot(BUFS, pred, 'k--', label=r'pred. $B/C$ = buf$\times$RTT$_{min}$')
    ax_q.set_xlabel('buffer size (× BDP)')
    ax_q.set_ylabel('queueing delay (ms)')
    ax_q.set_title('E2: queueing delay vs buffer')
    ax_q.set_xticks(BUFS)
    ax_q.set_xticklabels([str(b) for b in BUFS])
    if have_data:
        ax_q.set_xscale('log')
    ax_q.grid(True, alpha=0.3)
    ax_q.legend()

    ax_u.axhline(1.0, color='k', ls='--', lw=1, label='U=1')
    ax_u.set_xlabel('buffer size (× BDP)')
    ax_u.set_ylabel('link utilization U = x / C')
    ax_u.set_title('E2: utilization vs buffer')
    ax_u.set_xticks(BUFS)
    ax_u.set_xticklabels([str(b) for b in BUFS])
    if have_data:
        ax_u.set_xscale('log')
    ax_u.set_ylim(0, 1.15)
    ax_u.grid(True, alpha=0.3)
    ax_u.legend()

    fig.tight_layout()
    out = PLOTS / 'e2_delay_util.png'
    fig.savefig(out, dpi=150)
    print(f'saved {out} (RTT_min={rtt_min:.2f} ms)')
    if not have_data:
        print('note: data/e2 is empty — rerun after E2 trials finish')


if __name__ == '__main__':
    main()
