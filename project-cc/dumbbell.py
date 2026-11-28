#!/usr/bin/env python3
"""Dumbbell topology for the TCP congestion control project.

    snd0 --[delay d ]--+                                         +-- rcv0
                       |-- s1 ==[bottleneck: C, buffer B]== s2 --|
    snd1 --[delay d1]--+                                         +-- rcv1

Usage:
    sudo python3 dumbbell.py [--bw 50] [--delay 10ms] [--delay1 40ms]
                             [--buf 1] [--loss 0]

Addresses: snd<i> = 10.0.0.<1+i>, rcv<i> = 10.0.0.<101+i>
Bottleneck queue: s1-eth1 (s1 -> s2 direction)

Complete every TODO. Keep the command-line options, host names, and
addresses unchanged: the commands in the handout depend on them.
"""
import argparse
import os
import re

from mininet.cli import CLI
from mininet.link import TCLink
from mininet.log import setLogLevel
from mininet.net import Mininet
from mininet.node import OVSBridge
from mininet.topo import Topo

MTU = 1500  # bytes


def parse_delay(delay_str):
    """Parse a Mininet delay string like '10ms' or '1s' into seconds."""
    m = re.fullmatch(r'\s*([0-9]*\.?[0-9]+)\s*(ms|s)?\s*', str(delay_str))
    if not m:
        raise ValueError(f'unrecognized delay: {delay_str!r}')
    value = float(m.group(1))
    unit = m.group(2) or 'ms'
    return value / 1000.0 if unit == 'ms' else value


class Dumbbell(Topo):
    def build(self, n=2, bw=50, delay='10ms', delay1=None, q=83, loss=0):
        """n:      number of sender/receiver pairs
           bw:     bottleneck capacity C in Mbps
           delay:  one-way delay d on each sender link (e.g. '10ms')
           delay1: one-way delay d1 for snd1 only (E3); None = same as delay
           q:      bottleneck buffer B in packets
           loss:   random loss on the bottleneck in percent (E5)"""
        s1, s2 = self.addSwitch('s1'), self.addSwitch('s2')

        # Bottleneck first so it becomes s1-eth1 / s2-eth1. Loss only on the
        # data path (s1 -> s2). No propagation delay here — netem would count
        # in-flight delay packets against max_queue_size and silently shrink B.
        self.addLink(
            s1, s2,
            params1=dict(bw=bw, max_queue_size=q, loss=loss),
            params2=dict(bw=bw, max_queue_size=q),
        )

        for i in range(n):
            snd = self.addHost(f'snd{i}', ip=f'10.0.0.{1 + i}/24')
            rcv = self.addHost(f'rcv{i}', ip=f'10.0.0.{101 + i}/24')

            # Propagation delay on the sender access link only.
            # TCLink applies delay both ways, so RTT_min = 2 * one-way delay.
            snd_delay = delay1 if (i == 1 and delay1 is not None) else delay
            self.addLink(snd, s1, delay=snd_delay, max_queue_size=10000)
            self.addLink(rcv, s2)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--bw', type=float, default=50,
                   help='bottleneck capacity C in Mbps (default 50)')
    p.add_argument('--delay', default='10ms',
                   help='one-way delay d on each sender link; RTT_min = 2d (default 10ms)')
    p.add_argument('--delay1', default=None,
                   help='one-way delay d1 for snd1 only, for E3 (default: same as --delay)')
    p.add_argument('--buf', type=float, default=1,
                   help='bottleneck buffer B in units of BDP (default 1)')
    p.add_argument('--loss', type=float, default=0,
                   help='random loss on the bottleneck in percent, for E5 (default 0)')
    a = p.parse_args()

    # RTT_min = 2d; BDP (packets) = C * RTT_min / (8 * MTU); B = buf * BDP.
    rtt = 2 * parse_delay(a.delay)
    bdp_pkts = (a.bw * 1e6 * rtt) / (8 * MTU)
    q = max(1, int(round(a.buf * bdp_pkts)))
    print(f'*** RTT_min = {rtt * 1000:.0f} ms, BDP = {bdp_pkts:.0f} pkts, '
          f'B = {a.buf} x BDP = {q} pkts', flush=True)

    topo = Dumbbell(bw=a.bw, delay=a.delay, delay1=a.delay1, q=q, loss=a.loss)
    # Standalone learning switches: no OpenFlow controller needed
    net = Mininet(topo=topo, link=TCLink, switch=OVSBridge, controller=None)
    net.start()

    # Clean cwnd traces: no TCP/Generic Segmentation Offload (TSO/GSO) or
    # Generic Receive Offload (GRO) anywhere, so the queue
    # limit counts real 1500 B packets rather than 64 KB super-packets
    for node in net.hosts + net.switches:
        for intf in node.intfNames():
            if intf != 'lo':
                node.cmd(f'ethtool -K {intf} tso off gso off gro off')

    for h in net.hosts:
        # Don't reuse cached ssthresh from the previous trial
        h.cmd('sysctl -w net.ipv4.tcp_no_metrics_save=1')
        if h.name.startswith('rcv'):
            h.cmd('iperf3 -s -D')

    CLI(net)

    os.system('pkill -f "iperf3 -s"')
    net.stop()


if __name__ == '__main__':
    setLogLevel('info')
    main()
