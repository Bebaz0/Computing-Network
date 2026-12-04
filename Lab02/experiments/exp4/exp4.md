# Experiment 4: Configure a commercial router and implement NAT

Bench 2 · 2026-12-04 · tux22 + tux23 + tux24 + Rc (MikroTik RB3011UiAS) · guide slides 14–17

## Architecture

```
                bridge20 172.16.20.0/24          bridge21 172.16.21.0/24            lab network 172.16.1.0/24
  tux23 .1 ── ether2                ether10 ── tux22 .1
  tux24 .254 ── ether4   [tux24]    ether12 ── tux24 .253
                                    ether15 ── Rc ether2 .254 ─[ Rc, NAT ]─ ether1 .29 ── jack 24 ── FTP server .10
                                                                                                   gateway .254 → internet
```

| Host | Interface | IP | MAC | Switch port / jack |
|---|---|---|---|---|
| tux23 | if_e1 | 172.16.20.1/24 | 8c:90:2d:fd:b1:10 | ether2 (bridge20) |
| tux24 | if_e1 | 172.16.20.254/24 | ec:75:0c:c2:51:46 | ether4 (bridge20) |
| tux24 | if_e2 | 172.16.21.253/24 | ec:75:0c:c2:26:30 | ether12 (bridge21) |
| tux22 | if_e1 | 172.16.21.1/24 | 8c:90:2d:fd:a5:7b | ether10 (bridge21) |
| Rc | ether2 | 172.16.21.254/24 | 74:4d:28:eb:18:db | ether15 (bridge21) |
| Rc | ether1 | 172.16.1.29/24 | 74:4d:28:eb:18:da | panel jack 24 (lab network) |

Cabling: experiment 3, plus Rc ether1 → panel jack 24 and Rc ether2 → switch ether15. The router console is reached from tux23: router console → jack 6, jack 7 → jack 15 (tux23 S0); the rollover pair is shared, so the switch console was unplugged after the switch was configured.

Before starting, the router had a previous group's config (ether1 `172.16.1.21`, a static route pointing at itself, ether2 still in the defconf bridge; `logs/router-00-initial-state.txt`). It was reset with `/system reset-configuration`, which restores the factory defconf (LAN bridge, DHCP client on ether1, firewall, masquerade NAT rule).

## Objectives

Add a commercial router with NAT between the bench networks and the lab network, configure static routes on the tuxes and on the router, observe ICMP redirects when a host uses a non-optimal gateway, and see what NAT does by pinging the lab FTP server with NAT on and off.

## Commands

Switch: put Rc's port in bridge21:
```
/interface bridge port remove [find interface=ether15]
/interface bridge port add bridge=bridge21 interface=ether15
```

Rc (after `/system reset-configuration`):
```
/interface bridge port remove [find interface=ether2]       # ether2 out of the defconf LAN bridge
/ip address add address=172.16.1.29/24 interface=ether1
/ip address add address=172.16.21.254/24 interface=ether2
/ip route add dst-address=0.0.0.0/0 gateway=172.16.1.254
/ip route add dst-address=172.16.20.0/24 gateway=172.16.21.253
```

Tuxes (on top of experiment 3):
```
tux23: sudo route add -net 172.16.1.0/24 gw 172.16.20.254
tux24: sudo route add -net 172.16.1.0/24 gw 172.16.21.254
tux22: sudo route add -net 172.16.1.0/24 gw 172.16.21.254
```

Step 4 (tux22):
```
sudo sysctl net.ipv4.conf.if_e1.accept_redirects=0
sudo sysctl net.ipv4.conf.all.accept_redirects=0
sudo route del -net 172.16.20.0/24 gw 172.16.21.253
sudo route add -net 172.16.20.0/24 gw 172.16.21.254          # via Rc
ping -c 5 172.16.20.1 ; traceroute -n 172.16.20.1             # 4a
(route back via 172.16.21.253) ; traceroute -n 172.16.20.1    # 4b
sysctl accept_redirects=1 (if_e1 and all), route via Rc again,
ip route flush cache ; ping -c 5 172.16.20.1 ; ip route get 172.16.20.1 ; traceroute    # 4c
```

Steps 5–7:
```
tux23: ping -c 5 172.16.1.10                  # NAT on
Rc:    /ip firewall nat disable 0
tux23: ping -c 5 -W 2 172.16.1.10             # NAT off
Rc:    /ip firewall nat enable 0              # restored for experiments 5 and 6
```

## Results

- **Step 3 (`logs/tux23-03-pings.txt`, `exp4-step3-tux23.pcap`):** tux23 reaches all five interfaces (172.16.20.254, 172.16.21.253, 172.16.21.1, 172.16.21.254, 172.16.1.29), 3/3 each. Every frame on tux23 goes to or comes from tux24's if_e1 MAC: tux24 is tux23's only gateway.
- **Step 4a, via Rc, redirects ignored (`logs/tux22-04a-via-rc-no-redirects.txt`):** 5/5 replies. From the 2nd ping on, Rc answers each request with an ICMP Redirect (“New nexthop: 172.16.21.253”), which tux22 ignores. traceroute: 3 hops, `172.16.21.254 → 172.16.21.253 → 172.16.20.1`.
- **Step 4b, via tux24 (`logs/tux22-04b-via-tux24.txt`):** traceroute: 2 hops, `172.16.21.253 → 172.16.20.1`.
- **Step 4c, via Rc, redirects accepted (`logs/tux22-04c-redirects-on.txt`):** pings 1–3 go to Rc; Rc sends one redirect on ping 3; pings 4–5 go straight to tux24. `ip route get 172.16.20.1` changes from `via 172.16.21.254` to `via 172.16.21.253 … cache <redirected> expires 297sec`, and traceroute drops to 2 hops even though the routing table still says Rc.
- **Step 5, NAT on (`logs/tux23-05-ping-ftp-nat-on.txt`):** 5/5 replies from 172.16.1.10, TTL 62 (two routers: tux24 and Rc).
- **Step 7, NAT off (`logs/tux23-07-ping-ftp-nat-off.txt`):** 100% loss. On tux24 if_e2 the 5 echo requests leave towards Rc and nothing comes back (`exp4-step7-tux24e2.pcap`). After re-enabling NAT the ping works again (`logs/router-04-nat-reenable.txt`).

Final state, left for experiments 5–6: NAT enabled on Rc, tux22 routing 172.16.20.0/24 via tux24 with `accept_redirects=0`.

## Answers to the guide's questions

**How to configure a static route in a commercial router?**
In RouterOS: `/ip route add dst-address=<network/mask> gateway=<next hop>`, e.g. `/ip route add dst-address=172.16.20.0/24 gateway=172.16.21.253` (Rc reaches the tux23 network through tux24) and the default route `/ip route add dst-address=0.0.0.0/0 gateway=172.16.1.254`. `/ip route print` shows them with flags `A S` (active, static), next to the connected routes `ADC` that RouterOS creates from each interface address (`logs/router-04-nat-reenable.txt`). The next hop must be on a directly connected network.

**What are the paths followed by the packets, with and without ICMP redirect enabled, and why?**

| Case | Echo request path | Echo reply path |
|---|---|---|
| tux22 → Rc, redirects ignored (4a) | tux22 → **Rc** → tux24 → tux23 | tux23 → tux24 → tux22 |
| tux22 → tux24 (4b) | tux22 → tux24 → tux23 | tux23 → tux24 → tux22 |
| tux22 → Rc, redirects accepted (4c) | first packets via Rc, then tux22 → tux24 → tux23 | tux23 → tux24 → tux22 |

The MAC addresses show it (`ws-exp4-step4a-tux22.png`, `ws-exp4-step4c-tux22.png`): in 4a every request leaves tux22 to Rc's MAC `74:4d:28:eb:18:db`, but every reply arrives from tux24's MAC `ec:75:0c:c2:26:30`. The path is asymmetric: tux23's own route to 172.16.21.0/24 is via tux24, so replies never touch Rc.

Rc receives the packet on ether2 and has to send it back out of the same interface to tux24, on the same network as the sender. That is the condition for an ICMP Redirect (type 5, code 1 "redirect for host"): Rc forwards the packet anyway and tells tux22 that a better next hop for 172.16.20.1 is 172.16.21.253. With `accept_redirects=0` tux22 ignores it, keeps sending through Rc, and Rc keeps redirecting. With `accept_redirects=1` tux22 stores a cached route (`<redirected>`, valid ~300 s) and from the next packet sends straight to tux24's MAC, without changing the routing table. In 4c Rc sent only one redirect: redirects to the same host are rate-limited, and 4a had triggered four of them shortly before.

**How to configure NAT in a commercial router?**
A source-NAT rule with action masquerade on the interface towards the outside: `/ip firewall nat add chain=srcnat action=masquerade out-interface=ether1` (guide slide 51). After the reset the router already has the equivalent defconf rule `chain=srcnat action=masquerade out-interface-list=WAN`, and ether1 is in the WAN list; it is turned off and on with `/ip firewall nat disable 0` / `enable 0` (`logs/router-03-nat-disable.txt`).

**What does NAT do?**
It rewrites addresses at the boundary between the private networks and the lab network. For each packet leaving ether1, masquerade replaces the source address 172.16.20.1 (or any 172.16.2x.x) with Rc's own ether1 address 172.16.1.29, and remembers the mapping in its connection table. When the reply comes back to 172.16.1.29 it rewrites the destination back to 172.16.20.1 and forwards it inside. The FTP server only ever sees 172.16.1.29, so it only needs to know how to reach that address, which is on its own network. This is also why the capture on tux24 if_e2 (`exp4-step5-tux24e2.pcap`) still shows 172.16.20.1 ↔ 172.16.1.10: translation happens as packets leave Rc's ether1, which we cannot capture.

**What happens when tuxY3 pings the FTP server with the NAT disabled? Why?**
The request reaches the FTP server (Rc has a default route to the lab network), but with source address 172.16.20.1. The server replies to 172.16.20.1, which is not on its network, so the reply goes to its gateway, and nothing on the lab network has a route back to 172.16.20.0/24: only Rc knows it, and every bench uses the same 172.16.Y0.0 addresses, so the lab network cannot route to them. The reply is lost and the ping gets 100% loss: the capture on tux24 if_e2 has 5 requests and 0 replies (`ws-exp4-step7-tux24e2.png`), versus 5 requests and 5 replies with NAT on (`ws-exp4-step5-tux24e2.png`).

## Files

| File | What |
|---|---|
| `exp4-step3-tux23.pcap` | Step 3: tux23 pings every interface |
| `exp4-step4a-tux22.pcap` | tux22 via Rc, redirects off: ping + traceroute |
| `exp4-step4b-tux22.pcap` | tux22 via tux24: traceroute |
| `exp4-step4c-tux22.pcap` | tux22 via Rc, redirects on: ping + traceroute |
| `exp4-step5-tux23.pcap`, `exp4-step5-tux24e2.pcap` | Ping to the FTP server, NAT on |
| `exp4-step7-tux23.pcap`, `exp4-step7-tux24e2.pcap` | Ping to the FTP server, NAT off |
| `logs/` | Raw output of every command; `router-*.txt` are the router console sessions, `switch-01-*.txt` the switch |
| `screenshots/ws-exp4-*.png` | Wireshark, filter `icmp.type==0 \|\| icmp.type==8 \|\| icmp.type==5`, with Eth src/dst and TTL columns |
