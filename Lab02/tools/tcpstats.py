# Statistics of the FTP data connection in a tcpdump capture taken on the receiver (pcap, Ethernet, IPv4).
# Usage: python3 tcpstats.py <file.pcap> [interval in seconds, default 1] [seconds to show, default all]
# Prints, per interval: goodput (new bytes), segments that fill an earlier gap, gaps opened, duplicate ACKs,
# ACKs with SACK blocks, median RTT seen by the receiver (from the TCP timestamps: time from sending an ACK
# to the first data segment that echoes it), smallest and largest advertised window.
import struct, sys
from collections import defaultdict

def packets(path):
    f = open(path, 'rb'); h = f.read(24)
    magic = struct.unpack('<I', h[:4])[0]
    assert magic in (0xa1b2c3d4, 0xa1b23c4d), 'expected little-endian pcap'
    frac = 1e-6 if magic == 0xa1b2c3d4 else 1e-9
    while len(h := f.read(16)) == 16:
        s, u, cap, _ = struct.unpack('<IIII', h); d = f.read(cap)
        if d[12:14] != b'\x08\x00' or d[23] != 6: continue
        ihl = (d[14] & 15) * 4; t = 14 + ihl
        sp, dp, seq, ack, off, fl, win = struct.unpack('!HHIIBBH', d[t:t+16])
        hl = (off >> 4) * 4; sack, ws, tv, te = [], None, None, None; o = d[t+20:t+hl]; i = 0
        while i < len(o) and o[i] != 0:
            if o[i] == 1: i += 1; continue
            if o[i] == 3: ws = o[i+2]
            if o[i] == 5: sack = list(struct.iter_unpack('!II', o[i+2:i+o[i+1]]))
            if o[i] == 8: tv, te = struct.unpack('!II', o[i+2:i+10])
            i += max(o[i+1], 2)
        yield dict(t=s + u*frac, src=d[26:30], sp=sp, dp=dp, seq=seq, ack=ack, fl=fl, win=win, ws=ws, sack=sack, tv=tv, te=te,
                   n=struct.unpack('!H', d[16:18])[0] - ihl - hl, ce=d[15] & 3)

def main():
    path = sys.argv[1]; step = float(sys.argv[2]) if len(sys.argv) > 2 else 1
    show = float(sys.argv[3]) if len(sys.argv) > 3 else 1e9
    server = bytes([172, 16, 1, 10]); pk = list(packets(path))
    vol = defaultdict(int)
    for p in pk:
        if p['src'] == server and p['sp'] != 21: vol[p['sp']] += p['n']
    port = max(vol, key=vol.get)
    pk = [p for p in pk if port in (p['sp'], p['dp'])]
    t0 = isn = None; nxt = 0; holes = []; last = None; scale = 0; rows = defaultdict(lambda: [0]*5 + [1 << 40, 0]); big = 0; ce = 0
    recov = []; sent = {}; rtt = defaultdict(list)
    for p in pk:
        down = p['src'] == server
        if p['fl'] & 2:
            if t0 is None: t0 = p['t']
            if down: isn = p['seq'] + 1
            else: scale = p['ws'] or 0
            if not down: print('client SYN  t=0  window scale', p['ws'])
            else: print('server SYN+ACK  t=%.6f' % (p['t'] - t0), 'window scale', p['ws'])
            continue
        r = rows[int((p['t'] - t0) / step)]
        if not down and p['n'] == 0: sent.setdefault(p['tv'], p['t'])
        if down and p['te'] in sent: rtt[int((p['t'] - t0) / step)].append(p['t'] - sent.pop(p['te']))
        if down and p['n'] > 0:
            s = (p['seq'] - isn) & 0xffffffff; s += round((nxt - s) / 2**32) * 2**32; e = s + p['n']
            big = max(big, p['n']); ce += p['ce'] == 3
            if s > nxt: holes.append([nxt, s, p['t']]); r[2] += 1
            if s < nxt:
                r[1] += 1; new = []
                for a, b, t in holes:
                    if e <= a or s >= b: new.append([a, b, t]); continue
                    r[0] += min(e, b) - max(s, a)
                    if s > a: new.append([a, s, t])
                    if e < b: new.append([e, b, t])
                    if s <= a and e >= b: recov.append(p['t'] - t)
                holes = new
                r[0] += max(0, e - nxt)
            else: r[0] += p['n']
            nxt = max(nxt, e)
        elif not down and p['n'] == 0 and not p['fl'] & 5:
            w = p['win'] << scale
            r[5] = min(r[5], w); r[6] = max(r[6], w)
            if p['ack'] == last and p['sack']: r[3] += 1
            if p['sack']: r[4] += 1
            last = p['ack']
    print(f'data port {port}, start (epoch) {t0:.3f}, {nxt} bytes, largest captured segment {big}, CE marks {ce}, holes left {len(holes)}')
    if recov: recov.sort(); print('gap -> filled: n=%d min=%.2f ms median=%.2f ms max=%.2f ms' % (len(recov), recov[0]*1e3, recov[len(recov)//2]*1e3, recov[-1]*1e3))
    print('    t (s)  Mbit/s  fills  gaps  dupACK  SACK  RTT ms   window KiB')
    for k in sorted(rows):
        if k * step > show: break
        b, fi, g, da, sa, lo, hi = rows[k]
        q = sorted(rtt[k])
        print('%9.3f %7.2f %6d %5d %7d %5d %7s   %s' % (k*step, b*8/step/1e6, fi, g, da, sa, '%.1f' % (q[len(q)//2]*1e3) if q else '-', '%d-%d' % (lo >> 10, hi >> 10) if hi else '-'))
    print('total: %d fills, %d gaps, %d dupACKs' % tuple(sum(r[i] for r in rows.values()) for i in (1, 2, 3)))
main()
