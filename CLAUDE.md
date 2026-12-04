# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

RCOM (Redes de Computadores, FEUP 2026/27) lab work, group of 2. Each lab lives in its own folder.

- `Lab01/` — serial-port data link protocol (finished, delivered). Its `Makefile` and `cable/` must not be changed; see `Lab01/README.txt`.
- `Lab02/` — FTP download client + lab network configuration (current work).
- `Lab02/resources/` — course material from Moodle: lab guide (`Lab2-Guide-v7.2-EN.pdf`, PT version too), `moodle-pages.md` (deadlines, FTP test servers, 1st class telnet guide, RFC list), `code-examples/` (`clientTCP.c`, `getip.c` to reuse), `gns3/` (MikroTik configs for a home GNS3 setup), `netlab/` (NetLab site `https://10.227.20.8`: patch panel jack map, console path through the rollover jacks 6/7, management IPs of the bench router/switch, reference RouterOS configs). Read these before answering questions about the lab.

## Lab machines (NetLab, room I322)

Connect with:

```
ssh -X netedu@10.227.20.XY
```

X = bench number, Y = tux number (2, 3 or 4). Example: bench 5, tux 3 → `10.227.20.53`.
Key auth is set up per tux with `ssh-copy-id` (the user types the password, never Claude). On the tux: `sudo` needs no password; interfaces are literally named `if_e1`, `if_e2`, `if_mng` (management); `tcpdump` is installed, so captures can be taken remotely (`sudo tcpdump -i if_e1 -w /tmp/x.pcap`) and copied back with `scp`. Previous groups leave config behind: check `route -n` and clean leftovers before an experiment.
**Bench and tux change every session: always ask the user which bench and which tux before connecting or giving bench-specific commands.** Never reuse a value from an earlier session.

The guide writes the bench number as `Y` (tuxY2/Y3/Y4, `172.16.Y0.0/24`, bridgeY0). That `Y` is the same number as the bench `X` in the SSH address above: substitute it when producing commands.

## Lab 2 — Part 1: download application

`download ftp://[<user>:<password>@]<host>/<url-path>` (RFC 1738 URL), downloads one file into the CWD using FTP (RFC 959), passive mode.
Flow: parse URL → `gethostbyname` → TCP connect to port 21 → read 220 (replies can be multi-line: `220-...` until a line with `220 `) → `USER`/`PASS` (default `anonymous`) → `TYPE I` → `PASV` → parse `(h1,h2,h3,h4,p1,p2)`, port = `p1*256+p2` → second TCP socket → `RETR <path>` → read data until EOF → expect `226` → `QUIT`.
Commands end in `\r\n`. On failure, report which phase failed.

Test servers: `ftp.netlab.fe.up.pt` (anonymous or `rcom`/`rcom`, only inside I322 once exp. 6 is configured), public ones in `resources/moodle-pages.md` (e.g. `ftp://demo:password@test.rebex.net/readme.txt`).
Must compile and run on the tux (Linux, gcc); develop locally on macOS, but use only POSIX socket APIs that exist on both.

## Lab 2 — Part 2: network experiments (on the benches)

Topology per bench Y: `172.16.Y0.0/24` (tuxY3 .1, tuxY4 .254), `172.16.Y1.0/24` (tuxY2 .1, tuxY4 .253, Rc .254), Rc ether1 → lab network `172.16.1.0/24` as `172.16.1.Y9` (FTP server at `.10`, gateway `.254`). Management network `10.227.20.0/24` (the SSH addresses).
Experiments: 1 IP network (ifconfig, arp, ping) · 2 two bridges on the MikroTik switch · 3 tuxY4 as Linux router (`ip_forward=1`, `icmp_echo_ignore_broadcasts=0`) · 4 MikroTik router Rc + NAT, ICMP redirects · 5 DNS (`services.netlab.fe.up.pt`, `10.227.20.3`, in `/etc/resolv.conf`) · 6 run the download app on tuxY3, Wireshark TCP analysis.
Command reference (Linux and RouterOS) is on slides 46–51 of the guide. Switch/router console: GTKTerm on `/dev/ttyS0`, 115200 baud, user `admin`, blank password (the user logs in, never Claude).
Driving the console from Claude: over SSH on the tux whose S0 is patched, `stty -F /dev/ttyS0 115200 raw -echo`, write characters to `/dev/ttyS0` and read it with `cat`. If the prompt shows `>>` (yellow second `>`), RouterOS HotLock autocomplete is on and garbles input: send Ctrl+V (`\026`) to turn it off. Use `without-paging` on every `print`, or the pager swallows the next command.
At the demo the bridge IP addresses are changed, so keep configs parameterized by bench number.

## Deliverables

- FTP code on Moodle by 11 Dec; demo in the week of 14 Dec.
- Report by 23 Dec: max 8 A4 pages, 11pt. Part 1 architecture + a successful download with Wireshark FTP captures; for each experiment 1–6: architecture, objectives, main commands, logs, and answers to the guide's questions backed by the captured logs.
