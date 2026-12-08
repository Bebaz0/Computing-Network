# Lab 2: Computer Network Configuration

FTP download application (Part 1) and lab network experiments 1 to 6 (Part 2), RCOM 2026/27.

## Folders

| Folder | Contents |
|---|---|
| `download/` | FTP download application (Part 1) |
| `resources/` | Lab guide (EN and PT), Moodle pages, code examples, GNS3 configs |
| `experiments/` | One folder per experiment, plus bench photos |
| `tools/` | Helpers used while running experiments |

## Download application

```
cd download
make
./download ftp://[<user>:<password>@]<host>/<url-path>
```

The file is saved in the current directory. If something fails, the program says in which phase. `make test` checks the URL and reply parsers without network.

The path is sent to the server with its leading `/`, so `ftp://rcom:rcom@ftp.netlab.fe.up.pt/var/ftp/pipe.txt` asks for `/var/ftp/pipe.txt`.

## How we work on the benches

Claude runs the experiments over SSH from the laptop and saves every result in the repo.

**1. Start of each session**

Tell Claude the bench number (X) and which tuxes are in use. Each tux is at `10.227.20.XY`, where Y is the tux number (2, 3 or 4). Bench and tux change between sessions, so Claude always asks.

The first time on a tux, run this in a normal Terminal window and type the password yourself:

```
ssh-copy-id netedu@10.227.20.XY
```

After that Claude connects with the key. Claude never types passwords.

**2. Cabling**

Done by hand at the bench, following the guide. A photo of the rack (`experiments/benchX-rack.jpg`) lets Claude check the patch panel. On bench 7 the panel is: 1 router console, 2 switch console, 12 to 14 tux72 S0/E1/E2, 15 to 17 tux73, 18 to 20 tux74.

**3. Running an experiment**

Claude checks for configuration left by previous groups (`route -n`, `arp -a`) and removes it, then runs every step of the guide on the tuxes. Each command and its output is saved as a text log.

Packets are captured with `tcpdump` on the tux and opened in Wireshark there to take the screenshots. This runs on a separate virtual display, so it works even when the tux screen is locked.

**4. What each experiment folder contains**

```
experiments/expN/
  expN.md          setup, commands, results, answers to the guide's questions
  *.pcap           captures, open them in Wireshark
  logs/            raw output of every command: tuxNN-<step>-<what>.txt
  screenshots/     ws-*.png (Wireshark) and term-*.png (terminal output)
```

`expN.md` is written so it can go almost straight into the report: architecture, objectives, main commands, logs, and answers backed by the captures.

**5. Switch and router**

Their consoles are reached through a tux serial port: patch the tux S0 jack to panel jack 2 (switch) or 1 (router), then use GTKTerm on that tux at 115200 baud. Logging in is done by you. Once a session is logged in, Claude types the RouterOS commands through the tux serial port and saves the console output to the experiment's logs.

## Deadlines

| What | When |
|---|---|
| FTP application code on Moodle | 11 December |
| Demo and evaluation | week of 14 December |
| Report on Moodle (max 8 pages) | 23 December |
