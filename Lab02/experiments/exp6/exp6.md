# Experiment 6: TCP connections

Bench 2 · 2026-12-08 · tux22 + tux23 + tux24 + Rc (MikroTik RB3011UiAS) · guide slides 19–21

## Architecture

Same network as experiments 4 and 5, no new cables or configuration. What matters here is the speed of each link (`logs/tux2*-00-state.txt`):

```
                                                   ┌─ 100 Mbit/s ── tux24 if_e2 [tux24] if_e1 ── 1 Gbit/s ── tux23 if_e1
  FTP server ── Rc ── switch (bridge21) ───────────┤
  172.16.1.10                                      └─ 100 Mbit/s ── tux22 if_e1
```

The path server → Rc → switch is common to both tuxes. After the switch each one has its own 100 Mbit/s link, so the most a single download can reach is about 94 Mbit/s of file data: 1448 bytes of data in each 1538 bytes of line time (Ethernet, IP and TCP headers, preamble and inter-frame gap).

The application is `../../download/download.c`. It opens a control connection to port 21, logs in, asks for passive mode, opens a second connection to the port given by the server and reads the file from it.

## Objectives

Run our FTP client on the configured network and use it to observe the TCP connections it opens, their phases, the retransmission mechanism (ARQ), congestion control, and the effect of a second download on the first.

## Commands

Compile and download a small file on tux23, with a full capture (steps 1–3):
```
make
sudo tcpdump -i if_e1 -w exp6-small-tux23-e1.pcap host 172.16.1.10
sudo tcpdump -i if_mng -w exp6-small-tux23-mng.pcap port 53
./download ftp://ftp.netlab.fe.up.pt/pipe.txt
```

Large file on tux23, 30 s, only the first 96 bytes of each packet (step 4):
```
sudo tcpdump -i if_e1 -s 96 -w exp6-iso-tux23.pcap host 172.16.1.10
timeout -s INT 30 ./download ftp://ftp.netlab.fe.up.pt/pub/ubuntu-26.04-desktop-amd64.iso
```

Two downloads (step 5), same capture on both tuxes:
```
tux23: timeout -s INT 75 ./download ftp://ftp.netlab.fe.up.pt/pub/ubuntu-26.04-desktop-amd64.iso    # t = 0 to 75 s
tux22: timeout -s INT 25 ./download ftp://ftp.netlab.fe.up.pt/pub/ubuntu-26.04-desktop-amd64.iso    # t = 25 to 50 s
```

Numbers per second (throughput, losses, duplicate ACKs, RTT): `python3 ../../tools/tcpstats.py <file.pcap>`. The large captures are stored compressed: Wireshark opens `.pcap.gz` directly, the script needs `gunzip -k` first.

The ISO name on Moodle (`/pub/ubuntu-24.04.2-desktop-amd64.iso`) no longer exists on the server; the large file is now `/pub/ubuntu-26.04-desktop-amd64.iso`.

## Results

- **Steps 1–3, small file (`logs/tux23-02-download-small.txt`, `ws-small-all.png`):** `pipe.txt` arrives with 141 bytes, identical to the copy downloaded with `curl`. The whole session is 32 packets in 17 ms. The name is resolved first, through if_mng (`exp6-small-tux23-mng.pcap`, first two packets; the others are unrelated lookups by the tux).
- **Step 3, large file (`logs/tux23-03-iso-complete.txt`):** a complete download, made before the captures: 6 518 974 464 bytes in 554 s, 94.11 Mbit/s, SHA-256 equal to the one published by Ubuntu.
- **Step 4, one download (`logs/stats-iso-tux23.txt`, `ws-iso-iograph.png`):** 94.1 Mbit/s from the first second to the last, always between 93.6 and 94.7, even though segments are lost about once every 0.9 s.
- **Step 5, two downloads (`logs/stats-two-tux23.txt`, `logs/stats-two-tux22.txt`, `ws-two-iograph.png`):**

  | Average | tux23 alone (1–25 s) | tux23 with tux22 (25–50 s) | tux23 alone again (51–74 s) | tux22 |
  |---|---|---|---|---|
  | Throughput (Mbit/s) | 94.1 | **79.4** (59.1 to 92.5) | 94.1 | 94.0 |
  | RTT (ms) | 10.7 | **23.9** | 10.8 | 14.1 |
  | Gaps in the sequence numbers, per second | 1.8 | 0.6 | 2.0 | 1.4 |
  | Duplicate ACKs per gap | 10 | 36 | 9 | 12 |

  A repetition gave the same pattern: tux23 94.1 → 76.8 → 94.1 Mbit/s, tux22 94.0 (`logs/stats-two-repeat-*.txt`).

Notes on reading the captures:
- Some captured segments are larger than 1448 bytes. The network card driver of the tux joins consecutive segments before `tcpdump` sees them (generic receive offload); on the wire none is larger than the MSS allows.
- For the same reason the Wireshark graph shows tux23 at about 95 Mbit/s and tux22 at about 98: the headers of joined segments are counted once. The numbers in the table are file data only and can be compared.
- The RTT is measured on the receiver with the TCP timestamps: time from sending an ACK to receiving the first segment that echoes its timestamp.
- The ISO downloads were interrupted, so their data connections end with RST: the server was still sending to a closed socket. The normal termination is in the small file capture.

## Answers to the guide's questions

**How many TCP connections are opened by your FTP application?**
Two, both started by the client (`ws-small-syn-fin.png`): the control connection, port 41216 → 21 (SYN in packet 1), and the data connection, port 33530 → 36827 (SYN in packet 15). Port 36827 comes from the reply to `PASV`, `(172,16,1,10,143,219)`: 143 × 256 + 219 = 36827.

**In what connection is transported the FTP control information?**
In the control connection, to port 21 of the server. It carries the commands (`USER`, `PASS`, `TYPE`, `PASV`, `RETR`, `QUIT`) and the replies, as plain text, including the password (`ws-small-ftp.png`). The data connection carries only the bytes of the file: packet 20, 141 bytes.

**What are the phases of a TCP connection?**

| Phase | Data connection | Control connection |
|---|---|---|
| Establishment: SYN, SYN+ACK, ACK | packets 15, 16, 17 | 1, 2, 3 |
| Data transfer | 20 (data), 21 (ACK) | 4 to 28 |
| Termination: each side sends FIN and gets an ACK | 22, 23, 24 | 29, 30, 31, 32 |

The SYN packets also negotiate options: maximum segment size (1460), window scale, SACK and timestamps. In the data connection the server closes first, which is how the client knows that the file ended; the client's ACK and FIN travel in the same packet (23), so three packets are enough. In the control connection both sides close at the same time after `221 Goodbye`, each sending its FIN before receiving the other's.

**How does the ARQ TCP mechanism work? What are the relevant TCP fields? What relevant information can be observed in the logs?**
TCP uses a sliding window with cumulative ACKs: the sender has several segments in transit, keeps them until they are acknowledged, and retransmits the ones that are lost. The fields are:
- **Sequence number:** position in the stream of the first byte of the segment.
- **Acknowledgment number:** next byte the receiver expects; confirms everything before it.
- **Window:** how many more bytes the receiver can accept (multiplied by the window scale).
- **SACK option:** blocks received after a gap, so only the missing part is retransmitted.

A loss is detected by a timeout or, faster, by three duplicate ACKs (fast retransmit). One case from the log (`ws-iso-arq.png`):

| Packet | What |
|---|---|
| 58438 | tux23 acknowledges up to byte 254865377 |
| 58439 | The next segment starts at 254866825: the 1448 bytes from 254865377 are missing |
| 58440 to 58470 | 14 duplicate ACKs, all with Ack=254865377; the SACK block (SLE–SRE) grows as later segments arrive |
| 58473 | Fast retransmission: Seq=254865377, 1448 bytes, 11.2 ms after the gap |
| 58475 | The ACK jumps to 254976873: that one segment was enough to confirm everything already received |

In the 30 s of the capture every gap was filled, the slowest in 15.5 ms, so the file data is complete despite the losses.

**How does the TCP congestion control mechanism work? What are the relevant fields? How did the throughput of the data connection evolve along the time? Is it according to the TCP congestion control mechanism?**
The sender keeps a congestion window (cwnd), an estimate of how much data the network can hold, and never has more than min(cwnd, receiver window) bytes in transit. The cwnd grows quickly at the start (slow start), then slowly (congestion avoidance), and is reduced when a loss is detected. There is no TCP field for cwnd, it exists only in the sender. What can be seen in the packets is what the sender reacts to (acknowledgment numbers, duplicate ACKs, SACK), the receiver window, and the effects on throughput and RTT.

The throughput is flat at 94 Mbit/s, without the ramp or the saw-tooth of the textbook graph. This still agrees with the mechanism:
- **No visible ramp:** without load the RTT is about 0.45 ms (SYN to SYN+ACK). At 94 Mbit/s that path holds only about 5 kB, less than 4 segments, so the link is full from the first milliseconds.
- **The saw-tooth is in the RTT:** once the link is full, a larger cwnd cannot increase the throughput; the extra segments wait in a queue and the RTT grows. With 50 ms intervals (`logs/stats-iso-tux23-50ms.txt`) the RTT goes from 2.7 ms at the start to 10.9 ms when the first loss happens (0.25 s). After that it repeats: it climbs to about 15 ms, there is a loss (1.2 s, 1.95 s), and it falls to 8 or 9 ms. Throughput × RTT gives the data in transit: about 175 kB before a loss and 95 kB after it.
- **The throughput does not fall after a loss** because the reduced window is still larger than the 5 kB the path needs: the queue gets shorter but does not become empty.
- **The limit is cwnd, not the receiver:** after the first 0.25 s the window advertised by tux23 never goes below 418 KiB, well above the data in transit.

**Is the throughput of a TCP data connection disturbed by the appearance of a second TCP connection? How?**
Yes. When tux22 starts, at 25 s, tux23 falls from 94 to 59 Mbit/s in that second, then varies between 62 and 92, with an average of 79. When tux22 stops, at 50 s, tux23 is back at 94 in the same second (`ws-two-iograph.png`). During the overlap the typical behaviour of congestion control becomes visible in the throughput: it grows for some seconds, there is a loss, it falls, and it grows again (for example 59 → 92 Mbit/s from 25 to 30 s, and 77 after the loss at 31 s).

The capacity is not divided in half, as it would be if both shared a full 100 Mbit/s link. Together they receive about 173 Mbit/s, so the common part of the path (server, Rc, switch) is faster than 100 Mbit/s, and tux22 always fills its own link. The disturbance appears as delay: the RTT of tux23 more than doubles, from 10.7 to 23.9 ms. With a longer RTT, the same cwnd gives less throughput, and cwnd takes longer to recover after each loss. This is consistent with the packets of both downloads waiting in a common queue, in Rc or in the switch, before they reach their own links. We captured only on the tuxes, so we cannot say in which of the two.

The number of losses per second does not increase (1.8 → 0.6 gaps per second). What increases is the number of duplicate ACKs for each one (10 → 36), because there is more data in transit when a segment is lost.

## Files

| File | What |
|---|---|
| `exp6-small-tux23-e1.pcap`, `exp6-small-tux23-mng.pcap` | Download of `pipe.txt`: FTP and TCP on if_e1, DNS on if_mng |
| `exp6-iso-tux23.pcap.gz` | ISO on tux23 alone, 30 s, headers only |
| `exp6-two-tux23.pcap.gz`, `exp6-two-tux22.pcap.gz` | Two downloads, one capture on each tux, headers only |
| `logs/tux*.txt` | Raw output of the commands |
| `logs/stats-*.txt` | Output of `tools/tcpstats.py`; `repeat` is the second run of step 5, whose captures were not kept |
| `screenshots/ws-small-all.png`, `ws-small-ftp.png`, `ws-small-syn-fin.png` | Small file: all packets, filter `ftp`, filter `tcp.flags.syn==1 \|\| tcp.flags.fin==1` |
| `screenshots/ws-iso-arq.png` | One loss and its retransmission, packets 58435 to 58480 of `exp6-iso-tux23.pcap.gz` |
| `screenshots/ws-iso-iograph.png`, `ws-two-iograph.png` | I/O graphs in bits/s, 1 s interval. The second is from the two captures joined with `mergecap` (blue tux23, red tux22) |
