# Experiment 3: Configure a router in Linux

Bench 2 · 2026-12-04 · tux22 + tux23 + tux24 · guide slides 11–13

## Architecture

```
  bridge20  172.16.20.0/24                          bridge21  172.16.21.0/24
  ether2 ── tux23 if_e1 .1                          ether10 ── tux22 if_e1 .1
  ether4 ── tux24 if_e1 .254 ─[ tux24 router ]─ tux24 if_e2 .253 ── ether12
                     (MikroTik CRS326 switch, two separate bridges)
```

| Host | Interface | IP | MAC | Switch port | Bridge |
|---|---|---|---|---|---|
| tux23 | if_e1 | 172.16.20.1/24 | 8c:90:2d:fd:b1:10 | ether2 | bridge20 |
| tux24 | if_e1 | 172.16.20.254/24 | ec:75:0c:c2:51:46 | ether4 | bridge20 |
| tux24 | if_e2 | 172.16.21.253/24 | ec:75:0c:c2:26:30 | ether12 | bridge21 |
| tux22 | if_e1 | 172.16.21.1/24 | 8c:90:2d:fd:a5:7b | ether10 | bridge21 |

Cabling: the experiment 2 cables, plus tux24 E2 → switch. The switch console is reached from tux23 (S0, `/dev/ttyS0`, 115200 baud). Switch ports were mapped to tuxes with `/interface bridge host print`.

Before starting, the switch had bridges `bridgeY0` and `bridgeY1` and three orphaned port entries left by previous groups. They were removed (`logs/switch-00-cleanup.txt`). The tuxes had no IPs on if_e1/if_e2 and no extra routes.

Note: tux23 if_e1 negotiates only 100 Mb/s (`Link is Up - 100Mbps/Full (downshifted)`) even after swapping the cable, so the fault is in the panel jack or the NIC. It does not affect the experiment.

## Objectives

Turn tuxY4 into a router between 172.16.Y0.0/24 and 172.16.Y1.0/24, add static routes on tuxY3 and tuxY2 so they reach each other through it, and observe how ARP and ICMP behave when a packet crosses a router.

## Commands

Switch:
```
/interface bridge add name=bridge20
/interface bridge add name=bridge21
/interface bridge port remove [find interface=ether2]
/interface bridge port remove [find interface=ether4]
/interface bridge port add bridge=bridge20 interface=ether2
/interface bridge port add bridge=bridge20 interface=ether4
/interface bridge port add bridge=bridge21 interface=ether10
/interface bridge port add bridge=bridge21 interface=ether12
/interface bridge port print brief without-paging
```

tux24 (router):
```
sudo ifconfig if_e1 172.16.20.254/24 up
sudo ifconfig if_e2 172.16.21.253/24 up
sudo sysctl net.ipv4.ip_forward=1
sudo sysctl net.ipv4.icmp_echo_ignore_broadcasts=0
sudo iptables -P FORWARD ACCEPT
sudo iptables -F FORWARD
```

tux23 and tux22:
```
tux23: sudo ifconfig if_e1 172.16.20.1/24 up
       sudo route add -net 172.16.21.0/24 gw 172.16.20.254
tux22: sudo ifconfig if_e1 172.16.21.1/24 up
       sudo route add -net 172.16.20.0/24 gw 172.16.21.253
```

Tests (captures with `sudo tcpdump -i <if> -w <file>.pcap`):
```
steps 5–7:  capture tux23 if_e1
            tux23: ping -c 4 172.16.20.254 ; ping -c 4 172.16.21.253 ; ping -c 4 172.16.21.1
steps 8–11: capture tux24 if_e1 and if_e2
            all tuxes: sudo ip neigh flush dev if_e1   (tux24 also if_e2)
            tux23: ping -c 10 172.16.21.1
```

## Results

- **Step 6 (`logs/tux23-06-pings.txt`):** 4/4 replies from all three addresses. Replies from 172.16.20.254 and 172.16.21.253 have TTL 64 (both are tux24, which answers itself). Replies from 172.16.21.1 (tux22) have TTL 63: they crossed the router.
- **Step 10 (`logs/tux23-10-ping-tux22.txt`):** 10/10 replies, TTL 63.
- **ARP tables before the flush (`logs/tux-09-arp-flush.txt`):** tux23 knew only 172.16.20.254, tux22 knew only 172.16.21.253, tux24 knew both hosts. Neither host ever learned the other's MAC.

## Answers to the guide's questions

**What routes are there in the tuxes? What are their meaning?** (`logs/tux2{2,3,4}-04-route.txt`, `route -n`)

| Tux | Destination | Gateway | Iface | Meaning |
|---|---|---|---|---|
| all | 0.0.0.0/0 | 10.227.20.254 | if_mng | Default route, management network |
| all | 10.227.20.0/24 | 0.0.0.0 | if_mng | Directly connected management network |
| tux23 | 172.16.20.0/24 | 0.0.0.0 | if_e1 | Directly connected (flag `U`), created by `ifconfig` |
| tux23 | 172.16.21.0/24 | 172.16.20.254 | if_e1 | Static route: reach the other network through tux24 (flag `UG`) |
| tux22 | 172.16.21.0/24 | 0.0.0.0 | if_e1 | Directly connected |
| tux22 | 172.16.20.0/24 | 172.16.21.253 | if_e1 | Static route through tux24 |
| tux24 | 172.16.20.0/24 | 0.0.0.0 | if_e1 | Directly connected |
| tux24 | 172.16.21.0/24 | 0.0.0.0 | if_e2 | Directly connected |

tux24 needs no static route: it is directly connected to both networks, and with `ip_forward=1` it forwards between them. The `169.254.0.0/16` (link-local) and `172.17.0.0/16` (Docker) routes are local to the lab machines and not part of the experiment.

**What information does an entry of the forwarding table contain?**
Destination network and Genmask (together, the prefix to match), Gateway (next hop; `0.0.0.0` means directly connected, deliver to the destination itself), Flags (`U` up, `G` uses a gateway), Metric (cost, used to choose between routes to the same prefix), Ref/Use (reference and lookup counters), and Iface (output interface). For each packet the kernel picks the entry with the longest matching prefix and sends the packet out of Iface to the gateway, or straight to the destination if there is none.

**What ARP messages, and associated MAC addresses, are observed and why?** (`ws-exp3-tux24-e1.png`, `ws-exp3-tux24-e2.png`)
After the ARP tables were flushed, each side of the router resolves only its own hop:

| Capture | Frame | Message | Eth src → Eth dst |
|---|---|---|---|
| tux24 if_e1 | 3–4 | Who has 172.16.20.254? Tell 172.16.20.1 / 172.16.20.254 is at ec:75:0c:c2:51:46 | 8c:90:2d:fd:b1:10 → ff:ff:ff:ff:ff:ff, reply unicast |
| tux24 if_e2 | 3–4 | Who has 172.16.21.1? Tell 172.16.21.253 / 172.16.21.1 is at 8c:90:2d:fd:a5:7b | ec:75:0c:c2:26:30 → ff:ff:ff:ff:ff:ff, reply unicast |
| tux24 if_e1 | 21–22 | Who has 172.16.20.1? Tell 172.16.20.254 / reply | ec:75:0c:c2:51:46 → 8c:90:2d:fd:b1:10 (unicast) |
| tux24 if_e2 | 19–20 | Who has 172.16.21.253? Tell 172.16.21.1 / reply | 8c:90:2d:fd:a5:7b → ec:75:0c:c2:26:30 (unicast) |

- tux23 asks for the MAC of its **gateway** (172.16.20.254), not of tux22: the destination 172.16.21.1 is not on its network, so the routing table says to send it to the gateway. tux22's MAC never appears on the 172.16.20.0 side.
- When the echo request reaches tux24, it must forward it out of if_e2, so tux24 broadcasts an ARP request for 172.16.21.1 on that network. Both requests happen in the same millisecond (14:49:32.893).
- About 5 s later, the reverse requests (tux24 → tux23, tux22 → tux24) are **unicast**, sent to the MAC already known. They are Linux checking that a cache entry learned from the first exchange is still valid (neighbour state STALE → PROBE), not a new resolution.

**What ICMP packets are observed and why?**
Only ICMP Echo Request (type 8) and Echo Reply (type 0): 10 pairs on each side of tux24, same id (0x1427) and sequence numbers on both captures, because it is the same ping crossing the router. No ICMP errors (destination unreachable, redirect) appear because the routes are correct and each host's gateway is on the direct path.

**What are the IP and MAC addresses associated to ICMP packets and why?**

| Capture | Direction | Eth src | Eth dst | IP src | IP dst | TTL |
|---|---|---|---|---|---|---|
| tux24 if_e1 | request | 8c:90:2d:fd:b1:10 (tux23) | ec:75:0c:c2:51:46 (tux24 e1) | 172.16.20.1 | 172.16.21.1 | 64 |
| tux24 if_e2 | request | ec:75:0c:c2:26:30 (tux24 e2) | 8c:90:2d:fd:a5:7b (tux22) | 172.16.20.1 | 172.16.21.1 | 63 |
| tux24 if_e2 | reply | 8c:90:2d:fd:a5:7b (tux22) | ec:75:0c:c2:26:30 (tux24 e2) | 172.16.21.1 | 172.16.20.1 | 64 |
| tux24 if_e1 | reply | ec:75:0c:c2:51:46 (tux24 e1) | 8c:90:2d:fd:b1:10 (tux23) | 172.16.21.1 | 172.16.20.1 | 63 |

The IP addresses are end to end: they stay the same (tux23 ↔ tux22) on both networks. The MAC addresses are hop by hop: on each network they belong to the two interfaces of that link, so the router rewrites the Ethernet header when it forwards. The router also decrements the TTL (64 → 63) and the IP header checksum is recalculated. That is why the IP header identifies the packet (id 57332 on both sides) and only the TTL changes.

## Files

| File | What |
|---|---|
| `exp3-tux23.pcap` | Steps 5–7: tux23 pings 172.16.20.254, 172.16.21.253, 172.16.21.1 |
| `exp3-tux24-e1.pcap`, `exp3-tux24-e2.pcap` | Steps 8–11: tux23 pings tux22 after ARP flush, captured on each tux24 interface |
| `logs/` | Raw output of every command; `switch-00-cleanup.txt` is the switch cleanup session |
| `screenshots/ws-exp3-*.png` | Wireshark, filter `arp or icmp`, with Eth src/dst and TTL columns |
| `screenshots/term-switch-bridges.png` | GTKTerm: bridge20/bridge21 and their ports |
