#!/usr/bin/env python3
"""E1: plot cwnd(t) for one trial of reno, cubic, and bbr (--buf 1)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'analysis'))
from ccparse import parse_ss  # noqa: E402

DATA = ROOT / 'data' / 'e1'
# Fall back to pilot while full E1 is still running.
PILOT = ROOT / 'data' / 'pilot'
PLOTS = ROOT / 'plots'
PLOTS.mkdir(exist_ok=True)

# Linux CUBIC parameters (handout).
C_C = 0.4
BETA = 0.7


def find_ss(alg: str, trial: int = 1) -> Path:
    for base in (DATA, PILOT):
        for name in (f'e1_b1_{alg}_t{trial}_ss.txt.gz',
                     f'e1_b1_{alg}_t{trial}_ss.txt',
                     f'pilot_b1_{alg}_t{trial}_ss.txt.gz',
                     f'pilot_b1_{alg}_t{trial}_ss.txt'):
            p = base / name
            if p.exists():
                return p
    raise FileNotFoundError(f'no ss file for {alg} t{trial}')


def cubic_model(t: np.ndarray, wmax: float, t_loss: float) -> np.ndarray:
    """W(t) = C_c*(t-K)^3 + W_max with K = cbrt(W_max*(1-beta)/C_c)."""
    k = (wmax * (1.0 - BETA) / C_C) ** (1.0 / 3.0)
    dt = t - t_loss
    return C_C * (dt - k) ** 3 + wmax


def overlay_cubic(ax, samples: list[dict]) -> None:
    """Overlay one CUBIC epoch: from a local cwnd peak down to ~beta*peak, then up."""
    cwnd = np.array([s['cwnd'] for s in samples], dtype=float)
    t = np.array([s['t'] for s in samples], dtype=float)
    if len(cwnd) < 10:
        return
    # Use the largest peak in the second half of the run as W_max.
    mid = len(cwnd) // 3
    peak_i = mid + int(np.argmax(cwnd[mid:]))
    wmax = float(cwnd[peak_i])
    t_loss = float(t[peak_i])
    # Model until the next comparable peak or end of trace.
    t_end = float(t[-1])
    tt = np.linspace(t_loss, min(t_loss + 15.0, t_end), 400)
    ax.plot(tt, cubic_model(tt, wmax, t_loss), 'k--', lw=1.5,
            label=fr'CUBIC model ($W_{{\max}}$={wmax:.0f})')


def main() -> None:
    fig, axes = plt.subplots(3, 1, figsize=(9, 8), sharex=True)
    for ax, alg in zip(axes, ('reno', 'cubic', 'bbr')):
        path = find_ss(alg)
        samples = parse_ss(path)
        t = [s['t'] for s in samples]
        cwnd = [s['cwnd'] for s in samples]
        ax.plot(t, cwnd, lw=1.0, label=f'{alg} ({path.name})')
        if alg == 'cubic':
            overlay_cubic(ax, samples)
        ax.set_ylabel('cwnd (packets)')
        ax.set_title(alg.upper())
        ax.grid(True, alpha=0.3)
        ax.legend(loc='upper right', fontsize=8)
    axes[-1].set_xlabel('time (s)')
    fig.suptitle('E1: cwnd(t), single flow, buf=1×BDP')
    fig.tight_layout()
    out = PLOTS / 'e1_cwnd.png'
    fig.savefig(out, dpi=150)
    print(f'saved {out}')


if __name__ == '__main__':
    main()
