# Experiment 2: Implement two bridges in a switch

Bench 7 · 2026-12-03 · tux72 + tux73 + tux74 · guide slides 9–10

## Architecture

```
  bridge70  172.16.70.0/24                 bridge71  172.16.71.0/24
  ether14 ── tux73 if_e1 .1                ether24 ── tux72 if_e1 .1
  ether18 ── tux74 if_e1 .254
                 (MikroTik CRS326 switch, two separate bridges)
```

| Host | Interface | IP | MAC | Switch port | Bridge |
|---|---|---|---|---|---|
| tux73 | if_e1 | 172.16.70.1/24 | ec:75:0c:c2:3c:ab | ether14 | bridge70 |
| tux74 | if_e1 | 172.16.70.254/24 | ec:75:0c:c2:26:6a | ether18 | bridge70 |
| tux72 | if_e1 | 172.16.71.1/24 | ec:75:0c:c2:3c:d1 | ether24 | bridge71 |

Cabling: panel jack 13 (tux72 E1) → switch ether24 was added; tux73 and tux74 unchanged from exp1. The switch console is reached from tux73 (S0 → panel jack 2, `/dev/ttyS0`, 115200 baud). Switch ports were identified with `/interface ethernet print where running`.

## Commands

tux72:
```
sudo ifconfig if_e1 172.16.71.1/24 up
```

Switch (bridge70/bridge71 left by a previous group were removed first):
```
/interface bridge add name=bridge70
/interface bridge add name=bridge71
/interface bridge port remove [find interface=ether14]
/interface bridge port remove [find interface=ether18]
/interface bridge port remove [find interface=ether24]
/interface bridge port add bridge=bridge70 interface=ether14
/interface bridge port add bridge=bridge70 interface=ether18
/interface bridge port add bridge=bridge71 interface=ether24
/interface bridge port print brief
```

Tests (captures with `sudo tcpdump -i if_e1 -w <file>.pcap` on each tux):
```
tux73: ping 172.16.70.254          # tux74, same bridge
tux73: ping 172.16.71.1            # tux72, other bridge
tux73: ping -b 172.16.70.255       # captured on tux72, tux73, tux74
tux72: ping -b 172.16.71.255       # captured on tux72, tux73, tux74
```

## Results

- **tux73 → tux74:** 4/4 replies (`logs/tux73-05-ping-tux74.txt`).
- **tux73 → tux72:** 100% loss. tux73 has no route to 172.16.71.0/24, so the packets left through the default route on the management network and were dropped there (`Packet filtered` from 193.136.25.81). Nothing for tux72 appears on tux73's if_e1 (`logs/tux73-05-ping-tux72.txt`, `exp2-step4-tux73.pcap`).
- **Broadcast from tux73 (172.16.70.255):**

  | Capture | ICMP echo requests |
  |---|---|
  | tux73 | 5 |
  | tux74 | 5 |
  | tux72 | 0 (only STP) |

- **Broadcast from tux72 (172.16.71.255):**

  | Capture | ICMP echo requests |
  |---|---|
  | tux72 | 5 |
  | tux73 | 0 |
  | tux74 | 0 |

- No host replied to the broadcast pings because `net.ipv4.icmp_echo_ignore_broadcasts = 1` on all tuxes (default). Experiment 3 sets it to 0.

## Answers to the guide's questions

**How to configure bridge70?**
In the MikroTik switch console: create the bridge (`/interface bridge add name=bridge70`), remove the tux73 and tux74 ports from the default bridge (`/interface bridge port remove [find interface=ether14]`, same for ether18), then add them to the new bridge (`/interface bridge port add bridge=bridge70 interface=ether14`, same for ether18). A port can only belong to one bridge, which is why it must leave the default `bridge` first. `/interface bridge port print brief` confirms ether14 and ether18 in bridge70 and ether24 in bridge71 (`screenshots/term-switch-bridges.png`).

**How many broadcast domains are there? How can you conclude it from the logs?**
Two: one per bridge. A broadcast frame (destination MAC `ff:ff:ff:ff:ff:ff`) is flooded by a bridge to all its own ports, but never to ports of another bridge.
- The broadcast ping from tux73 was received by tux74 but not by tux72 (`ws-bcast70-tux74.png` has the 5 requests, `ws-bcast70-tux72.png` has only STP).
- The broadcast ping from tux72 was not received by tux73 or tux74 (`ws-bcast71-tux73.png`, `ws-bcast71-tux74.png`).

The STP frames confirm it too: tux73 and tux74 receive BPDUs from root bridge `c4:ad:34:1c:8b:c8` (bridge70, ports 0x8001 and 0x8002), while tux72 receives them from a different root `c4:ad:34:1c:8b:d2` (bridge71) (`logs/stp-bridge-ids.txt`).

## Files

| File | What |
|---|---|
| `exp2-step4-tux73.pcap` | tux73 pings tux74 and tux72 |
| `exp2-bcast70-tux7{2,3,4}.pcap` | Broadcast ping from tux73, captured on each tux |
| `exp2-bcast71-tux7{2,3,4}.pcap` | Broadcast ping from tux72, captured on each tux |
| `logs/` | Raw output of every command; `switch-config-clean.txt` is the switch session |
| `screenshots/ws-bcast70-*.png`, `ws-bcast71-*.png` | Wireshark: each tux's capture for each broadcast |
| `screenshots/ws-*-detail.png` | Wireshark: broadcast ICMP frame, Ethernet + IP expanded |
| `screenshots/ws-step4-tux73.png` | Wireshark: tux73 ping to tux74 |
| `screenshots/term-*.png` | Terminal output: tux72 ifconfig, switch config, pings, broadcast pings |
