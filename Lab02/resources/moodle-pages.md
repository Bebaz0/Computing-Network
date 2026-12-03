# Lab 2 — Moodle pages (RCOM 2026/27, course id 4941)

Source: https://moodle2627.up.pt/course/view.php?id=4941, section "Lab 2 - Computer Network Configuration". Saved 2026-12-03.

Not downloaded: two GNS3 tutorial videos (MikroTik-GNS3.mp4, gns3-mikrotik.mp4), and the GNS3 README.txt (404 on Moodle).

## Schedule (Planeamento das aulas laboratoriais, Lab 2 part)

- Week of 9/nov — Part 1: telnet experiments (protocol focus); sockets + gethostbyname; download client architecture.
- Week of 16/nov — Part 2, steps 1–2: Linux, lab, cabling, ifconfig, route, arp, wireshark.
- Weeks of 23/nov, 30/nov — Part 2, steps 2–6.
- Week of 7/dez — Moodle quiz; optional demo of the app on the lab network.
- **FTP code submission on Moodle: by 11 December.**
- Week of 14/dez — Lab 2 evaluation + demo on the configured lab network.
- **Report submission on Moodle: by 23 December.**

## FTP servers for the demo

NetLab FTP server: `ftp://ftp.netlab.fe.up.pt` — anonymous, or user `rcom` / pass `rcom`.
Reachable only inside lab I322 and only once the bench is configured per experiment 6.
The two modes list different files, so each mode can be checked separately.

| Mode | Files |
|---|---|
| anonymous | `pipe.txt` (~189 B), `/pub/teste.txt` (~6 B), `/pub/ubuntu-24.04.2-desktop-amd64.iso` (~6.3 GB) |
| rcom:rcom | `/var/ftp/pipe.txt`, `/var/ftp/pub/teste.txt`, `/var/ftp/pub/ubuntu-24.04.2-desktop-amd64.iso` |

Public test URLs:
- `ftp://ftp.up.pt/pub/archlinux/archive/iso/arch-0.8-base-i686.iso`
- `ftp://demo:password@test.rebex.net/readme.txt`
- `ftp://anonymous:anonymous@ftp.bit.nl/speedtest/100mb.bin`

DNS fallback if NetLab DNS fails: `193.136.28.10`, `193.136.28.9`, `8.8.8.8`.

## Guide of 1st class — text protocols (summary)

- Look up HTTP/SMTP/FTP/POP3 ports in `/etc/services`. SMTP/POP3 need FEUP network (VPN + `ssh <user>@tom.fe.up.pt`).
- HTTP: `telnet example.com 80`, send `GET / HTTP/1.1`, `HOST: example.com`, blank line → `200 OK`. Same against google.com → `301 Moved Permanently` with `Location:`.
- FTP (RFC 959): control connection + a new TCP data connection per transfer; passive mode = client opens the data connection.
  1. term_A: `telnet mirrors.up.pt 21`, `USER anonymous`, `PASS anonymous` (→ 230), `pasv` → `227 Entering Passive Mode (h1,h2,h3,h4,p1,p2)`.
  2. IP = `h1.h2.h3.h4`, port = `p1*256 + p2`. term_B: `telnet <ip> <port>`.
  3. term_A: `retr debian/README.html` → `150 ...` then `226 Transfer complete`; file content appears on term_B.

## Relevant RFCs

768 UDP · 791 IP · 793 TCP · 821 SMTP · 822 message format · **959 FTP** · 1521 MIME · 1939 POP3 · 1945 HTTP/1.0 · 2068 HTTP/1.1.
Entities: IETF, IANA. Also: Beej's Guide to Network Programming (sockets).

## MikroTik RouterOS guides (links on Moodle)

- CLI: Console, Command Line Interface.
- Access: First Time Configuration, Serial Console.
- Switch bridges: Bridging and Switching (Summary — STP not needed; Bridge Interface Setup).
- NAT: Introduction, Masquerade.

## Linux networking HOWTOs

Linux Network Administrators Guide; Linux Networking-HOWTO.

## Assignments

- Lab 2 - Upload FTP Download Application Code for Demo [LEIC16]
- Lab 2 - Upload Report [LEIC16]
