# Experiment 1: Configure an IP network

Bench 7 · 2026-12-03 · tux73 + tux74 · guide slides 7–8

## Architecture

```
            172.16.70.0/24  (switch, default bridge)
   tux73 if_e1 .1 ─────────────── .254 if_e1 tux74
   (mgmt 10.227.20.73)            (mgmt 10.227.20.74)
```

Cabling (photo: `../bench7-rack.jpg`): patch panel 16 (tux73 E1) and 19 (tux74 E1) → MikroTik CRS326 switch. The STP BPDUs in the capture come from switch port id `0x800e`, so tux73 is on **ether14** (tux74 most likely ether18, link LED).

| Host | Interface | IP | MAC |
|---|---|---|---|
| tux73 | if_e1 | 172.16.70.1/24 | ec:75:0c:c2:3c:ab |
| tux74 | if_e1 | 172.16.70.254/24 | ec:75:0c:c2:26:6a |

## Commands

```
# tux73                                   # tux74
sudo ifconfig if_e1 172.16.70.1/24 up     sudo ifconfig if_e1 172.16.70.254/24 up
ifconfig if_e1                            ifconfig if_e1
ping -c 4 172.16.70.254                   ping -c 4 172.16.70.1
route -n ; arp -a                         route -n ; arp -a
sudo arp -d 172.16.70.254
sudo tcpdump -i if_e1 -w /tmp/exp1.pcap   # capture (Wireshark equivalent)
ping -c 10 172.16.70.254
```

Before starting, a leftover route from a previous group (`172.16.71.0/24 via 172.16.70.254` on tux73) was removed.

## Results

- Ping works both ways: 4/4 and 10/10 replies, 0% loss, RTT ≈ 0.24 ms (`logs/tux7x-04-ping.txt`, `logs/tux73-08-capture-ping.txt`).
- Routing table on each tux has a direct route `172.16.70.0/24 → if_e1` (flag `U`, no gateway), created by `ifconfig`; the default route goes through `if_mng` (`logs/tux7x-05-route.txt`).
- After ping, each ARP table holds the other tux's MAC on `if_e1`; after `arp -d` tux73 has none (`logs/tux7x-05-arp.txt`, `logs/tux73-06-arp-delete.txt`).
- Capture `exp1-tux73-if_e1.pcap` (28 frames): 1 ARP request + 1 ARP reply, 10 ICMP echo requests + 10 replies, 6 STP BPDUs from the switch.

## Answers to the guide's questions

**What are ARP packets and what are they used for?**
ARP maps an IPv4 address to the MAC address of a host on the same LAN. Before tux73 can send the first ICMP packet to 172.16.70.254 it needs tux74's MAC, so it broadcasts an ARP request ("who has 172.16.70.254? tell 172.16.70.1") and tux74 answers with a unicast ARP reply. The result is cached in the ARP table, which is why the ARP exchange happens only once at the start of the capture (frames 2–3) and not for every ping.

**What are the MAC and IP addresses of the ARP packets and why?**

| Frame | Eth src → dst | Sender MAC / IP | Target MAC / IP |
|---|---|---|---|
| 2 request | ec:75:0c:c2:3c:ab → ff:ff:ff:ff:ff:ff | ec:75:0c:c2:3c:ab / 172.16.70.1 | 00:00:00:00:00:00 / 172.16.70.254 |
| 3 reply | ec:75:0c:c2:26:6a → ec:75:0c:c2:3c:ab | ec:75:0c:c2:26:6a / 172.16.70.254 | ec:75:0c:c2:3c:ab / 172.16.70.1 |

The request goes to the broadcast MAC because tux73 does not know who owns 172.16.70.254; its target MAC is all zeros because that is the unknown being asked for. The reply is unicast straight to tux73, whose MAC it learned from the request. (`screenshots/ws-arp-request.png`, `ws-arp-reply.png`)

**What packets does the ping command generate?**
ICMP Echo Request (type 8, code 0) from tux73 and ICMP Echo Reply (type 0) from tux74, one pair per second, matched by identifier `0x3dd6` and sequence number 1…10. If the destination MAC is not cached, an ARP exchange comes first. (`screenshots/ws-icmp-request.png`, `ws-icmp-reply.png`)

**What are the MAC and IP addresses of the ping packets?**
Request: Eth ec:75:0c:c2:3c:ab → ec:75:0c:c2:26:6a, IP 172.16.70.1 → 172.16.70.254. Reply: the same addresses swapped. Both hosts are in the same subnet, so the frame goes directly to the destination's MAC (no gateway).

**How to determine if a received Ethernet frame is ARP, IP or ICMP?**
By the Ethernet `Type` field: `0x0806` = ARP, `0x0800` = IPv4. For IPv4, the IP header's `Protocol` field tells what it carries: `1` = ICMP (6 = TCP, 17 = UDP). Wireshark shows both fields in the packet details (see the expanded headers in the screenshots).

**How to determine the length of a received frame?**
Wireshark/libpcap records it per frame ("Frame 4: 98 bytes on wire"). It can be checked against the headers: ICMP frame = 14 (Ethernet) + 84 (IP `Total Length`) = 98 bytes, where 84 = 20 (IP header) + 8 (ICMP header) + 56 (data). The ARP request is 42 bytes (14 + 28) because it was captured on the sender before padding; the received ARP reply is 60 bytes (14 + 28 + 18 bytes of padding up to the Ethernet minimum, FCS not captured).

**What is the loopback interface and why is it important?**
`lo` (127.0.0.1/8) is a virtual interface: packets sent to it never leave the host and are delivered back to the local IP stack (`logs/tux73-03-ifconfig-lo.txt`: RX and TX counters are identical). It lets processes on the same machine talk over TCP/IP without a network card, and it is used to test the protocol stack and local services independently of the physical network.

## Files

| File | What |
|---|---|
| `exp1-tux73-if_e1.pcap` | Capture on tux73 if_e1 (open in Wireshark) |
| `logs/` | Raw output of every command, named `tuxNN-<step>-<what>.txt` |
| `screenshots/ws-all.png` | Wireshark: full capture (ARP, ICMP, STP) |
| `screenshots/ws-arp-request.png`, `ws-arp-reply.png` | Wireshark: ARP frames, Ethernet + ARP expanded |
| `screenshots/ws-icmp-request.png`, `ws-icmp-reply.png` | Wireshark: ICMP frames, Ethernet + IP + ICMP expanded |
| `screenshots/term-*.png` | Terminal output: ifconfig, lo, ping, route -n, arp -a, arp -d |
