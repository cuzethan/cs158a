#!/usr/bin/env python3
"""Generate Mininet CLI command files for the CC project experiments.

Usage:
    python3 gen_cmds.py              # write all cmds/*.txt
    python3 gen_cmds.py --list       # print configs that will be generated

At the mininet> prompt (from the directory that should receive output files):
    source /home/ubuntu/repo/project-cc/cmds/e1_b1.txt
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CMDS = ROOT / 'cmds'

ALGS = ('reno', 'cubic', 'bbr')
TRIALS = range(1, 6)
BW = 50
DELAY = '10ms'


def buf_tag(buf: float) -> str:
    """Handout-style setting tag: b1, b4, b0.1."""
    return f'b{int(buf)}' if float(buf) == int(buf) else f'b{buf}'


def loss_tag(loss: float) -> str:
    return f'l{loss}'


def ss_sampler(snd: str, rcv_ip: str, out: str, timeout: int = 65) -> str:
    return (
        f"{snd} timeout {timeout} sh -c "
        f"'while :; do date +%s.%N; ss -tin dst {rcv_ip}:5201; sleep 0.01; done' "
        f"> {out} &"
    )


def iperf(snd: str, rcv_ip: str, alg: str, out: str, t: int = 60, bg: bool = False) -> str:
    line = f"{snd} iperf3 -c {rcv_ip} -C {alg} -t {t} -i 0.5 -J --logfile {out}"
    return line + ' &' if bg else line


def single_flow_trial(prefix: str, alg: str, trial: int, t: int = 60) -> list[str]:
    """One snd0 -> rcv0 trial: sampler, then iperf, then 5 s settle."""
    base = f'{prefix}_{alg}_t{trial}'
    return [
        ss_sampler('snd0', '10.0.0.101', f'{base}_ss.txt', timeout=t + 5),
        iperf('snd0', '10.0.0.101', alg, f'{base}.json', t=t),
        'sh sleep 5',
        '',
    ]


def two_flow_trial(
    prefix: str,
    alg0: str,
    alg1: str,
    trial: int,
    t: int = 60,
    *,
    same_alg_in_name: bool = True,
) -> list[str]:
    """Two-flow trial: samplers, snd1 in background, snd0 in foreground.

    When both flows use the same algorithm (E3, E6), names look like
    e3_d40_reno_t1_snd0.json. When algorithms differ (E4), names look like
    e4_b1_t1_snd0.json.
    """
    if same_alg_in_name:
        tag = f'{prefix}_{alg0}_t{trial}'
    else:
        tag = f'{prefix}_t{trial}'

    return [
        ss_sampler('snd0', '10.0.0.101', f'{tag}_snd0_ss.txt', timeout=t + 5),
        ss_sampler('snd1', '10.0.0.102', f'{tag}_snd1_ss.txt', timeout=t + 5),
        iperf('snd1', '10.0.0.102', alg1, f'{tag}_snd1.json', t=t, bg=True),
        iperf('snd0', '10.0.0.101', alg0, f'{tag}_snd0.json', t=t),
        'sh sleep 5',
        '',
    ]


def write(path: Path, lines: list[str], header: str) -> None:
    """Write a Mininet CLI script. Avoid '#' comments — Mininet treats them as commands."""
    path.parent.mkdir(parents=True, exist_ok=True)
    body = '\n'.join(lines).rstrip() + '\n'
    # Header lives in a sidecar so `source` does not choke on '#' lines.
    path.write_text(body)
    path.with_suffix('.txt.meta').write_text(header + '\n')
    print(f'wrote {path.relative_to(ROOT)}')


def gen_validation() -> None:
    lines = [
        'sh tc qdisc show dev s1-eth1 > validation_tc.txt',
        'sh cat validation_tc.txt',
        'snd0 ping -c 10 10.0.0.101 > validation_ping.txt',
        'sh cat validation_ping.txt',
        'snd0 iperf3 -c 10.0.0.101 -C cubic -t 30 > validation_iperf.txt',
        'sh cat validation_iperf.txt',
        '',
    ]
    write(CMDS / 'validation.txt', lines, 'Validation: tc, ping, 30s cubic iperf3')


def gen_pilot() -> None:
    """One short trial per algorithm so B can test ccparse.py."""
    lines: list[str] = []
    for alg in ALGS:
        lines.extend(single_flow_trial('pilot_b1', alg, 1, t=20))
    write(
        CMDS / 'pilot.txt',
        lines,
        f'Pilot: sudo python3 dumbbell.py --bw {BW} --delay {DELAY} --buf 1 (20s flows)',
    )


def gen_e1() -> None:
    lines: list[str] = []
    for alg in ALGS:
        for t in TRIALS:
            lines.extend(single_flow_trial('e1_b1', alg, t))
    write(CMDS / 'e1_b1.txt', lines, f'E1: --bw {BW} --delay {DELAY} --buf 1')


def gen_e2() -> None:
    for buf in (0.1, 1, 4):
        prefix = f'e2_{buf_tag(buf)}'
        lines: list[str] = []
        for alg in ALGS:
            for t in TRIALS:
                lines.extend(single_flow_trial(prefix, alg, t))
        write(
            CMDS / f'e2_{buf_tag(buf)}.txt',
            lines,
            f'E2: sudo python3 dumbbell.py --bw {BW} --delay {DELAY} --buf {buf}',
        )


def gen_e3() -> None:
    lines: list[str] = []
    for alg in ('reno', 'cubic'):
        for t in TRIALS:
            lines.extend(two_flow_trial('e3_d40', alg, alg, t, same_alg_in_name=True))
    write(
        CMDS / 'e3_d40.txt',
        lines,
        f'E3: sudo python3 dumbbell.py --bw {BW} --delay {DELAY} --delay1 40ms --buf 1',
    )


def gen_e4() -> None:
    for buf in (0.1, 1, 4):
        prefix = f'e4_{buf_tag(buf)}'
        lines: list[str] = []
        for t in TRIALS:
            lines.extend(
                two_flow_trial(prefix, 'bbr', 'cubic', t, same_alg_in_name=False)
            )
        write(
            CMDS / f'e4_{buf_tag(buf)}.txt',
            lines,
            f'E4: sudo python3 dumbbell.py --bw {BW} --delay {DELAY} --buf {buf}',
        )


def gen_e5() -> None:
    for loss in (0.01, 0.1, 0.5, 1, 2):
        prefix = f'e5_{loss_tag(loss)}'
        lines: list[str] = []
        for alg in ALGS:
            for t in TRIALS:
                lines.extend(single_flow_trial(prefix, alg, t))
        write(
            CMDS / f'e5_{loss_tag(loss)}.txt',
            lines,
            f'E5: sudo python3 dumbbell.py --bw {BW} --delay {DELAY} --buf 1 --loss {loss}',
        )


def gen_e6() -> None:
    # e6_d40: --buf 1 (same buffer as E3), then e6_d40_b4: --buf 4 (deep buffer).
    for prefix, buf in (('e6_d40', '1'), ('e6_d40_b4', '4')):
        lines: list[str] = []
        for t in TRIALS:
            lines.extend(two_flow_trial(prefix, 'bbr', 'bbr', t, same_alg_in_name=True))
        write(
            CMDS / f'{prefix}.txt',
            lines,
            f'E6: sudo python3 dumbbell.py --bw {BW} --delay {DELAY} --delay1 40ms --buf {buf}',
        )


GENERATORS = [
    ('validation', gen_validation),
    ('pilot', gen_pilot),
    ('e1', gen_e1),
    ('e2', gen_e2),
    ('e3', gen_e3),
    ('e4', gen_e4),
    ('e5', gen_e5),
    ('e6', gen_e6),
]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--list', action='store_true', help='list generators and exit')
    a = p.parse_args()
    if a.list:
        for name, _ in GENERATORS:
            print(name)
        return
    os.chdir(ROOT)
    CMDS.mkdir(exist_ok=True)
    for _, fn in GENERATORS:
        fn()


if __name__ == '__main__':
    main()
