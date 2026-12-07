"""E6: compare two BBR flows with different RTTs at --buf 1 and --buf 4, print the throughput ratio and per-flow BBR estimates, and save plots/e6_jain.png and plots/e6_b4_jain.png."""

import gzip
import re
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'analysis'))
from ccparse import mean_std, parse_iperf  # noqa: E402
from plot_e3 import TRIALS, mean_rtt, run  # noqa: E402

DATA = ROOT / 'data' / 'e6'
# (file prefix, --buf, plot) for each buffer size we ran.
RUNS = [
    ('e6_d40', '1', ROOT / 'plots' / 'e6_jain.png'),
    ('e6_d40_b4', '4', ROOT / 'plots' / 'e6_b4_jain.png'),
]
SKIP_S = 5.0  # skip slow start / BBR startup

_TS = re.compile(r'\d+\.\d+')
_BBR = re.compile(r'bbr:\(bw:([\d.]+)bps,mrtt:([\d.]+)')
_CWND = re.compile(r'\bcwnd:(\d+)')
_SENT = re.compile(r'\bbytes_sent:(\d+)')
_RETRANS = re.compile(r'\bbytes_retrans:(\d+)')


def bbr_estimates(ss_file):
    """
    Return BBR's mean bandwidth estimate (Mbps), median min-RTT estimate (ms), mean cwnd (packets) 
    and retransmitted share of bytes for one flow after the first 5 s.
    """
    bw, mrtt, cwnd, last, t0, ts = [], [], [], None, None, None
    with gzip.open(ss_file, 'rt') as f:
        for line in f:
            s = line.strip()
            if _TS.fullmatch(s):
                ts = float(s)
                t0 = ts if t0 is None else t0
            elif (m := _BBR.search(s)) and ts - t0 >= SKIP_S:
                bw.append(float(m.group(1)) / 1e6)
                mrtt.append(float(m.group(2)))
                cwnd.append(int(_CWND.search(s).group(1)))
                last = s
    retrans = int(_RETRANS.search(last).group(1)) / int(_SENT.search(last).group(1))
    return np.mean(bw), np.median(mrtt), np.mean(cwnd), retrans


def flow_table(prefix):
    """Print throughput, RTT and BBR's estimates per flow (mean ± std over trials)."""

    print('| Flow | x (Mbps) | mean RTT (ms) | BBR bw estimate (Mbps) '
          '| BBR min-RTT estimate (ms) | cwnd (pkts) | retransmitted share of bytes |')
    print('|---|---|---|---|---|---|---|')
    for host, label in (('snd0', 'snd0 (RTT_min 20 ms)'), ('snd1', 'snd1 (RTT_min 80 ms)')):
        rows = []
        for t in TRIALS:
            base = DATA / f'{prefix}_bbr_t{t}_{host}'
            x = parse_iperf(f'{base}.json')['x']
            rows.append((x, mean_rtt(f'{base}_ss.txt.gz'), *bbr_estimates(f'{base}_ss.txt.gz')))
        cols = [mean_std(col) for col in zip(*rows)]
        fmt = ['{:.1f}', '{:.1f}', '{:.1f}', '{:.1f}', '{:.0f}', '{:.3f}']
        cells = [f'{f.format(m)} ± {f.format(s)}' for f, (m, s) in zip(fmt, cols)]
        print(f'| {label} | ' + ' | '.join(cells) + ' |')


if __name__ == '__main__':
    for prefix, buf, out in RUNS:
        print(f'## --buf {buf}\n')
        plt.figure()
        run(DATA, prefix, ['bbr'], f'E6 (BBR vs BBR, --buf {buf})', out)
        print()
        flow_table(prefix)
        print()
