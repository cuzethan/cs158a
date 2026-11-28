#!/usr/bin/env python3
"""Shared parsers for CC project raw data.

Owned by Member B in the team plan. This is a working stub so Member A's
plot_e1 / plot_e2 can proceed; B can replace or extend it.
"""
from __future__ import annotations

import gzip
import json
import math
import re
from pathlib import Path
from typing import Iterable

_CWND_RE = re.compile(r'cwnd:(\d+)')
_RTT_RE = re.compile(r'rtt:([\d.]+)/')
_BYTES_ACKED_RE = re.compile(r'bytes_acked:(\d+)')
_MSS_RE = re.compile(r'mss:(\d+)')
_PING_RE = re.compile(r'time=([\d.]+)\s*ms')


def _open_text(path: Path):
    path = Path(path)
    if str(path).endswith('.gz'):
        return gzip.open(path, 'rt')
    return path.open('r')


def parse_ss(path: Path | str) -> list[dict]:
    """Parse an ss sampler file into [{t, cwnd, rtt, bytes_acked, mss}, ...].

    t is seconds relative to the first timestamp. Prefer the socket with the
    larger bytes_acked (iperf3 data connection, not the control connection).
    """
    samples: list[dict] = []
    t0: float | None = None
    pending_ts: float | None = None
    block: list[str] = []

    def flush():
        nonlocal block
        if pending_ts is None or not block:
            block = []
            return
        text = '\n'.join(block)
        # Split into per-socket chunks: each starts with a line ending in ':' or contains Recv-Q
        sockets = re.split(r'\n(?=\S)', text)
        best = None
        best_acked = -1
        for sock in sockets:
            m_ack = _BYTES_ACKED_RE.search(sock)
            acked = int(m_ack.group(1)) if m_ack else 0
            m_cwnd = _CWND_RE.search(sock)
            m_rtt = _RTT_RE.search(sock)
            if not m_cwnd:
                continue
            if acked >= best_acked:
                best_acked = acked
                best = {
                    't': pending_ts - t0,
                    'cwnd': int(m_cwnd.group(1)),
                    'rtt': float(m_rtt.group(1)) if m_rtt else math.nan,
                    'bytes_acked': acked,
                    'mss': int(m.group(1)) if (m := _MSS_RE.search(sock)) else None,
                }
        if best is not None:
            samples.append(best)
        block = []

    with _open_text(Path(path)) as f:
        for line in f:
            line = line.rstrip('\n')
            if re.fullmatch(r'\d+\.\d+', line):
                flush()
                ts = float(line)
                if t0 is None:
                    t0 = ts
                pending_ts = ts
            else:
                if pending_ts is not None:
                    block.append(line)
        flush()
    return samples


def parse_iperf(path: Path | str, skip_s: float = 5.0) -> dict:
    """Parse an iperf3 JSON log.

    Returns dict with:
      intervals: list of (start_s, mbps)
      x: steady-state mean Mbps (intervals with start >= skip_s)
      retransmits: end.sum_sent.retransmits (or None)
    """
    data = json.loads(Path(path).read_text())
    intervals = []
    for iv in data.get('intervals', []):
        s = iv.get('sum', {})
        intervals.append((float(s.get('start', 0.0)), float(s.get('bits_per_second', 0.0)) / 1e6))
    steady = [mbps for start, mbps in intervals if start >= skip_s]
    x = sum(steady) / len(steady) if steady else math.nan
    retrans = None
    end = data.get('end', {})
    if 'sum_sent' in end:
        retrans = end['sum_sent'].get('retransmits')
    return {'intervals': intervals, 'x': x, 'retransmits': retrans}


def parse_ping(path: Path | str, skip_first: bool = True) -> dict:
    """Parse ping output. Returns {rtts_ms, rtt_min_ms}."""
    text = Path(path).read_text()
    rtts = [float(m.group(1)) for m in _PING_RE.finditer(text)]
    if skip_first and len(rtts) > 1:
        rtts = rtts[1:]
    rtt_min = min(rtts) if rtts else math.nan
    return {'rtts_ms': rtts, 'rtt_min_ms': rtt_min}


def mean_std(values: Iterable[float]) -> tuple[float, float]:
    vals = [float(v) for v in values if v is not None and not math.isnan(float(v))]
    if not vals:
        return math.nan, math.nan
    mean = sum(vals) / len(vals)
    if len(vals) == 1:
        return mean, 0.0
    var = sum((v - mean) ** 2 for v in vals) / (len(vals) - 1)
    return mean, math.sqrt(var)


def jain(throughputs: Iterable[float]) -> float:
    xs = [float(x) for x in throughputs]
    n = len(xs)
    if n == 0:
        return math.nan
    s = sum(xs)
    s2 = sum(x * x for x in xs)
    if s2 == 0:
        return math.nan
    return (s * s) / (n * s2)
