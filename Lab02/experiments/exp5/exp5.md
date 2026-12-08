# Experiment 5: DNS

Bench 2 · 2026-12-08 · tux22 + tux23 + tux24 + Rc (MikroTik RB3011UiAS) · guide slide 18

## Architecture

Same network as experiment 4, no new cables. The DNS server is on the management network, which every tux reaches directly through `if_mng`.

```
                                management network 10.227.20.0/24
  tux23 if_mng .23 ──┐
  tux24 if_mng .24 ──┼── DNS server services.netlab.fe.up.pt .3
  tux22 if_mng .22 ──┘── gateway .254 → internet

  tux23 if_e1 172.16.20.1 ── tux24 ── 172.16.21.0/24 ── Rc (NAT) ── 172.16.1.0/24 ── FTP server 172.16.1.10
```

| Destination (from tux23) | Interface | Next hop |
|---|---|---|
| DNS server 10.227.20.3 | if_mng | direct, same network |
| Internet | if_mng | 10.227.20.254 |
| FTP server 172.16.1.10 | if_e1 | 172.16.20.254 (tux24), then Rc |

(`logs/tux23-03-routes.txt`)

Before starting, `/etc/resolv.conf` already had `nameserver 10.227.20.3` on the three tuxes. It was emptied so that the step could be done from scratch. tux24 had its default route through Rc (172.16.21.254), and pings from it to the internet failed with `Destination Host Unreachable` from 172.16.1.29 (Rc); the default route was changed to 10.227.20.254, as on the other two tuxes.

## Objectives

Configure the DNS service on the tuxes, check that names can be used instead of IP addresses, and observe the DNS packets exchanged before a ping to a name.

## Commands

On tux22, tux23 and tux24:
```
echo "nameserver 10.227.20.3" | sudo tee /etc/resolv.conf
ping -c 2 ftp.netlab.fe.up.pt
ping -c 2 www.debian.org
```

tux24 only (default route):
```
sudo ip route replace default via 10.227.20.254 dev if_mng
```

Step 3, on tux23, capturing on both interfaces at the same time:
```
sudo tcpdump -p -i if_mng -w exp5-internet-tux23-mng.pcap 'host 10.227.20.23 and (port 53 or icmp)'
sudo tcpdump -p -i if_e1  -w exp5-internet-tux23-e1.pcap  'port 53 or icmp'
ping -c 3 www.gnu.org                # name not used before in this session
```
The same was repeated with `ping -c 3 ftp.netlab.fe.up.pt` (`exp5-ftp-*.pcap`).

## Results

- **Without DNS (`logs/tux22-01-dns-config.txt`, `logs/tux23-01-dns-config.txt`):** with an empty `resolv.conf`, `ping ftp.netlab.fe.up.pt` fails with `Name or service not known`. The FTP server still answered pings to its address 172.16.1.10: the network works, only the names do not.
- **With DNS (same logs, `logs/tux24-01-dns-check.txt`):** the three tuxes resolve and reach `ftp.netlab.fe.up.pt` (172.16.1.10) and `www.debian.org` (130.89.148.77).
- **Step 3, internet name (`logs/tux23-03-ping-internet.txt`, `exp5-internet-tux23-mng.pcap`):** 3/3 replies. All the traffic is on if_mng; the if_e1 capture is empty.

| Frame | Time (s) | From → to | Content |
|---|---|---|---|
| 7 | 1.212173 | tux23 → DNS | Query 0x6e4e, A `www.gnu.org` |
| 8 | 1.212186 | tux23 → DNS | Query 0x7d43, AAAA `www.gnu.org` |
| 9 | 1.262672 | DNS → tux23 | Response 0x7d43, AAAA 2001:470:142:5::116 |
| 10 | 1.262674 | DNS → tux23 | Response 0x6e4e, A 209.51.188.116, TTL 21 s |
| 11–12 | 1.263008 | tux23 ↔ 209.51.188.116 | First echo request and reply |
| 13 | 1.370045 | tux23 → DNS | Query 0x272a, PTR `116.188.51.209.in-addr.arpa` |
| 18 | 2.504211 | DNS → tux23 | Response 0x272a, PTR `wildebeest1p.gnu.org` (through a CNAME) |
| 19–21, 24 | 2.504370 | tux23 ↔ 209.51.188.116 | Second and third echo request and reply |

  The frames not listed are pings from lab machines (10.227.20.213 and 10.227.20.8) to tux23, unrelated to the experiment.

- **Step 3, lab name (`logs/tux23-03-ping-ftp.txt`, `exp5-ftp-*.pcap`):** 3/3 replies. The DNS packets are on if_mng (`ws-ftp-mng.png`) and the pings on if_e1 (`ws-ftp-e1.png`), because the two destinations have different routes. The replies arrive with TTL 62: two routers, tux24 and Rc.

## Answers to the guide's questions

**How to configure the DNS service in a host?**
By writing the address of the DNS server in `/etc/resolv.conf`, in a line `nameserver <IP>`; here `nameserver 10.227.20.3`. It takes effect on the next lookup, without restarting anything. It has to be an IP address, because a name would itself need a DNS server to be resolved. The line is not tied to any domain: the host sends every lookup to that server. `/etc/hosts`, which maps individual names to addresses by hand, is read first (`hosts: files ... dns` in `/etc/nsswitch.conf`, `logs/tux23-03-routes.txt`).

**What packets are exchanged by DNS and what information is transported?**
A query from the host to the server and a response back, each in one UDP datagram, to and from port 53 of the server.

- **Query** (`ws-internet-query.png`): transaction ID (0x6e4e), flags (standard query, recursion desired) and the question: the name `www.gnu.org`, the type `A` and the class `IN`.
- **Response** (`ws-internet-response.png`): the same transaction ID, which is how the host matches it to the query, the flags (response, recursion available, reply code "No error"), a copy of the question, and the answer: name, type, class, time to live (how long the answer may be cached, 21 s here) and the address 209.51.188.116.

`ping` caused three types of query: `A` (name → IPv4 address), `AAAA` (name → IPv6 address), sent together, and `PTR` (address → name), sent after the first reply to print the host name in the output. The first echo request leaves 0.3 ms after the `A` response and goes to the address it carried: the name is resolved before any ICMP packet is sent.

The two names are answered differently. For `ftp.netlab.fe.up.pt` the response has the Authoritative flag set, a TTL of 7 days, and takes 0.7 ms: the server holds the `netlab.fe.up.pt` zone itself. It has no IPv6 address, so the `AAAA` response has no answer, only the zone's SOA record. For `www.gnu.org` the flag is not set and the response takes 50.5 ms, which is consistent with the server having to ask other DNS servers (recursion). The `PTR` query for 172.16.1.10 returns "Server failure", so `ping` prints the address instead of a name; this does not affect the connection.

## Files

| File | What |
|---|---|
| `exp5-internet-tux23-mng.pcap` | `ping www.gnu.org` from tux23, captured on if_mng: DNS and ICMP |
| `exp5-internet-tux23-e1.pcap` | Same ping on if_e1: empty, nothing goes through the bench network |
| `exp5-ftp-tux23-mng.pcap` | `ping ftp.netlab.fe.up.pt` from tux23, if_mng: the DNS packets |
| `exp5-ftp-tux23-e1.pcap` | Same ping on if_e1: the ICMP packets |
| `logs/` | Raw output of the commands |
| `screenshots/ws-internet.png` | Wireshark, whole sequence, filter `dns \|\| ip.addr==209.51.188.116` |
| `screenshots/ws-internet-query.png`, `ws-internet-response.png` | `A` query and response with the DNS fields open |
| `screenshots/ws-ftp-mng.png`, `ws-ftp-e1.png` | Ping to the FTP server by name, one per interface |
