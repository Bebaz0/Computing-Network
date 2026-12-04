# NetLab site — bench info

Taken from the NetLab site (`https://10.227.20.8`, only reachable from the lab network, self-signed certificate) on 2026-12-04. Page for bench N: `/bancada/N`.

## Bench 2 addresses (management network 10.227.20.0/24)

| Device | IP |
|---|---|
| tux22 / tux23 / tux24 | 10.227.20.22 / .23 / .24 |
| PC Mesa (bench PC) | 10.227.20.25 |
| Cisco switch / router | 10.227.20.26 / .27 |
| MikroTik switch / router | 10.227.20.28 / .29 |
| Rack switch (benches 1–7) | 10.227.20.250 |
| Gateway | 10.227.20.254 |

Rule for any bench N: tuxes are `10.227.20.N1`–`N4`, PC Mesa `N5`, Cisco SW/RT `N6`/`N7`, MikroTik SW/RT `N8`/`N9` (bench subnet `10.227.20.N0/28`).

Lab services: DHCP `10.227.20.2`, DNS `10.227.20.3`, FTP `10.227.20.4`, NFS `10.227.20.6`.

## Patch panel (same layout on every bench)

![Bench 2 patch panel](bancada2-patch-panel.png)

| Jack | What |
|---|---|
| 1 | Cisco router console |
| 2 | Cisco switch console |
| 3 | **MikroTik router console** |
| 4 | **MikroTik switch console** |
| 5 | free |
| 6 | Rollover: console side ("Conector Consola") |
| 7 | Rollover: terminal side ("Conector Terminal") |
| 8–11 | free (tuxN1 is not wired on bench 2) |
| 12 / 13 / 14 | tuxN2 S0 / E1 / E2 |
| 15 / 16 / 17 | tuxN3 S0 / E1 / E2 |
| 18 / 19 / 20 | tuxN4 S0 / E1 / E2 |
| 21–22 | free |
| 23–24 | Lab network 172.16.1.0/24 ("Rede 172.16.0.x") |

**Console access needs two patch cables through the rollover:**
`console jack (3 router / 4 switch) → jack 6`, then `jack 7 → tux S0 (12 / 15 / 18)`.
There is only one rollover pair, so only one MikroTik console can be reached at a time: to switch from the switch to the router console, move the cable at jack 4 to jack 3.

## Reference configurations

What the bench equipment is supposed to look like (RouterOS exports, downloaded from `/api/mikrotik-config/2/{switch,router}`):

- `bancada2-switch-reference.rsc`: CRS326-24G-2S+, RouterOS 6.43.16. Default `bridge` with all ports, except **ether1 and ether2 in `bridge99`** with a DHCP client: that is the switch's management link (10.227.20.28). Identity `Bancada2_SW_MKTIK`.
- `bancada2-router-reference.rsc`: RB3011UiAS, RouterOS 6.48.6, admin MAC `74:4D:28:EB:18:DB`. Factory defconf: ether1 = WAN with DHCP client, ether2–10 + sfp1 in a LAN bridge `192.168.88.1/24` with a DHCP server, defconf firewall (drops new connections from WAN), masquerade rule present but **disabled**. Identity `Bancada2_RT_MKTIK`.

For exp 4 the router's ether2 must leave the defconf bridge (or reset the router, guide slide 48) before it gets 172.16.Y1.254.

## Status API (JSON)

- `/api/status`: reachability of the lab services (DNS, FTP, NFS, internet).
- `/api/status/bench/N`: per-tux agent report: IPs, gateway/internet/DNS/FTP checks, and the state and IP of `if_e1`/`if_e2`. Quick way to check from outside whether a tux interface is up.
