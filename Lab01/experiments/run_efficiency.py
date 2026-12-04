#!/usr/bin/env python3
"""Measurement harness for the Lab 1 efficiency campaign (stdlib only).

Usage, from anywhere (always under caffeinate for long runs):
    caffeinate -i python3 -u experiments/run_efficiency.py pilot|campaign|functional

Rows go to experiments/results/{pilot,runs}.csv; runs.csv is resumable.
Logs of cable/Tx/Rx go to experiments/results/logs/ with relative timestamps.
"""
import csv
import filecmp
import math
import os
import pty
import re
import select
import signal
import subprocess
import sys
import threading
import time
import tty

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(LAB, "experiments", "build")
RESULTS = os.path.join(LAB, "experiments", "results")
LOGS = os.path.join(RESULTS, "logs")
RX_OUT = os.path.join(RESULTS, "rx_tmp.gif")
TX_DEV, RX_DEV = "/tmp/ttyS10", "/tmp/ttyS11"
FILE_BYTES = 10968
RX_GRACE_S = 25  # a lost UA makes Rx retry for 16 s

FIELDS = ("series C tprop_us ber K rep t_data t_total i_sent retransmissions timeouts "
          "rej_received i_received duplicates rej_sent identical status actual_prop_us "
          "rx_killed wall_s").split()

RE_TIMING = re.compile(r"TIMING t_data=([\d.]+) t_total=([\d.]+)")
RE_TX = re.compile(r"Statistics: (\d+) I frames sent, (\d+) retransmissions, (\d+) timeouts, (\d+) REJ received")
RE_RX = re.compile(r"Statistics: (\d+) I frames received, (\d+) duplicates, (\d+) REJ sent")
RE_PROP = re.compile(r"PROPAGATION DELAY SET TO (\d+) usec")


class PtyLog:
    """Stdout sink for a child: a pty, so its printf is line buffered and output
    survives a kill. Keeps a raw copy for parsing and a timestamped log file."""

    def __init__(self, path):
        self.master, self.slave = pty.openpty()
        tty.setraw(self.slave)
        self.file = open(path, "wb", buffering=0)
        self.raw = bytearray()
        self.stop = False
        self.t0 = time.monotonic()
        self.at_line_start = True
        self.thread = threading.Thread(target=self._pump, daemon=True)
        self.thread.start()

    def _pump(self):
        while True:
            ready, _, _ = select.select([self.master], [], [], 0.1)
            if ready:
                data = os.read(self.master, 65536)
                self.raw += data
                for line in data.splitlines(True):
                    if self.at_line_start:
                        self.file.write(b"%9.3f " % (time.monotonic() - self.t0))
                    self.file.write(line)
                    self.at_line_start = line.endswith(b"\n")
            elif self.stop:
                return

    def text(self):
        return self.raw.decode("latin-1")

    def close(self):
        self.stop = True
        self.thread.join()
        os.close(self.master)
        os.close(self.slave)
        self.file.close()


class Cable:
    """One cable process. Never restarted between repetitions: it has no srand(),
    so a restart would replay the same error sequence."""

    def __init__(self, exe="cable", name=None):
        for proc in ("socat", "cable", "cable_rxcut"):
            found = subprocess.run(["pgrep", "-x", proc], capture_output=True, text=True).stdout.split()
            if found:
                raise RuntimeError(f"stale {proc} processes: {found}; refusing to start")
        name = name or f"cable_{time.strftime('%Y%m%d_%H%M%S')}"
        self.log = PtyLog(os.path.join(LOGS, name + ".log"))
        self.proc = subprocess.Popen([os.path.join(BUILD, exe)], cwd=LAB, stdin=subprocess.PIPE,
                                     stdout=self.log.slave, stderr=self.log.slave)
        self.state = {"C": 9600, "prop": 0, "ber": "0"}
        self.actual_prop = 0
        self._wait(r"Cable ready", 0, 15)

    def _wait(self, pattern, mark, timeout=3):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if re.search(pattern, self.log.text()[mark:]):
                return
            if self.proc.poll() is not None and pattern != "END OF THE PROGRAM":
                raise RuntimeError("cable exited unexpectedly")
            time.sleep(0.03)
        raise RuntimeError(f"cable did not confirm {pattern!r}: {self.log.text()[mark:]!r}")

    def send(self, command, expect):
        """Send one command and confirm it in the cable output. The pause keeps
        commands in separate reads (a merged read is one BAD COMMAND)."""
        mark = len(self.log.raw)
        self.proc.stdin.write(command.encode() + b"\n")
        self.proc.stdin.flush()
        self._wait(expect, mark)
        props = RE_PROP.findall(self.log.text()[mark:])
        if props:
            self.actual_prop = int(props[-1])
        time.sleep(0.3)

    def configure(self, C, prop_us, ber):
        """Only call while no transfer is running."""
        if self.state["C"] != C:
            self.send(f"baud {C}", rf"BAUD RATE: {C}\b[\s\S]*PROPAGATION DELAY SET TO")
        if self.state["prop"] != prop_us:
            self.send(f"prop {prop_us}", rf"PROPAGATION DELAY SET TO \d+ usec \(DESIRED = {prop_us} usec\)")
        if self.state["ber"] != ber:
            self.send(f"ber {ber}", r"BER SET TO")
        self.state = {"C": C, "prop": prop_us, "ber": ber}

    def alive(self):
        return (self.proc.poll() is None and os.path.exists(TX_DEV) and os.path.exists(RX_DEV))

    def quit(self):
        if self.proc.poll() is None:
            try:
                self.send("quit", "END OF THE PROGRAM")
                self.proc.wait(5)
            except (RuntimeError, subprocess.TimeoutExpired, BrokenPipeError):
                self.proc.kill()
                self.proc.wait()
        time.sleep(0.5)
        self.log.close()
        left = subprocess.run(["pgrep", "-x", "socat"], capture_output=True, text=True).stdout.split()
        if left:
            print(f"WARNING: socat left after quit: {left}", flush=True)


def expected_s(C, prop_us, K):
    frames = math.ceil(FILE_BYTES / K) + 2
    line_bytes = FILE_BYTES * 1.02 + frames * 13 + 40
    return line_bytes * 10 / C + frames * 2 * prop_us / 1e6 + 2


def transfer(cable, K, C, prop_us, tag, hook=None, start_rx=True):
    """One Tx/Rx run with the cable already configured. Returns the parsed fields."""
    if not cable.alive():
        raise RuntimeError("cable or its socat links are gone")
    exe = os.path.join(BUILD, f"main_{K}")
    limit = max(120, 6 * expected_s(C, prop_us, K))
    if os.path.exists(RX_OUT):
        os.remove(RX_OUT)
    rx_log = PtyLog(os.path.join(LOGS, tag + "_rx.log"))
    tx_log = PtyLog(os.path.join(LOGS, tag + "_tx.log"))
    rx = tx = None
    hit_limit = rx_killed = False
    start = time.monotonic()
    try:
        if start_rx:
            rx = subprocess.Popen([exe, RX_DEV, str(C), "rx", RX_OUT], cwd=LAB,
                                  stdout=rx_log.slave, stderr=rx_log.slave)
            time.sleep(0.5)
        start = time.monotonic()
        # cwd + relative name so the name sent in START is exactly penguin.gif
        tx = subprocess.Popen([exe, TX_DEV, str(C), "tx", "penguin.gif"], cwd=LAB,
                              stdout=tx_log.slave, stderr=tx_log.slave)
        events = hook(cable, start) if hook else []
        try:
            tx.wait(limit - (time.monotonic() - start))
        except subprocess.TimeoutExpired:
            hit_limit = True
        wall = time.monotonic() - start
        if hit_limit:
            tx.kill()
            tx.wait()
        if rx:
            try:
                rx.wait(0 if hit_limit else RX_GRACE_S)
            except subprocess.TimeoutExpired:
                rx_killed = True
    finally:
        for proc in (tx, rx):
            if proc and proc.poll() is None:
                proc.kill()
                proc.wait()
    rx_log.close()
    tx_log.close()

    tx_text, rx_text = tx_log.text(), rx_log.text()
    identical = os.path.exists(RX_OUT) and filecmp.cmp(os.path.join(LAB, "penguin.gif"), RX_OUT, shallow=False)
    if os.path.exists(RX_OUT):
        os.remove(RX_OUT)
    timing, tx_stats, rx_stats = RE_TIMING.search(tx_text), RE_TX.search(tx_text), RE_RX.search(rx_text)
    if hit_limit:
        status = "timeout"
    elif not timing:
        status = "tx_failed"
    elif not identical:
        status = "integrity_fail"
    else:
        status = "ok"
    return {
        "t_data": timing.group(1) if timing else "",
        "t_total": timing.group(2) if timing else "",
        "i_sent": tx_stats.group(1) if tx_stats else "",
        "retransmissions": tx_stats.group(2) if tx_stats else "",
        "timeouts": tx_stats.group(3) if tx_stats else "",
        "rej_received": tx_stats.group(4) if tx_stats else "",
        "i_received": rx_stats.group(1) if rx_stats else "",
        "duplicates": rx_stats.group(2) if rx_stats else "",
        "rej_sent": rx_stats.group(3) if rx_stats else "",
        "identical": int(identical),
        "status": status,
        "actual_prop_us": cable.actual_prop,
        "rx_killed": int(rx_killed),
        "wall_s": f"{wall:.3f}",
        "_events": events if hook else [],
    }


def settle(result, C, prop_us, K):
    """Let the cable drain before the next run: stale bytes in the ptys or in the
    propagation ring would otherwise reach the next receiver."""
    gap = 1 + 2 * prop_us / 1e6
    frame_s = (min(K, 997) + 30) * 10 / C
    if result["status"] != "ok":
        gap += 60 if C < 9600 else 10
    elif result["timeouts"] not in ("", "0"):
        gap += min(60, (int(result["timeouts"]) + 1) * frame_s)
    time.sleep(gap)


def run_rows(cable, path, plan):
    """plan: (series, C, prop_us, ber, K, reps). Skips rows already in path."""
    done = set()
    if os.path.exists(path):
        with open(path, newline="") as f:
            done = {(r["series"], r["C"], r["tprop_us"], r["ber"], r["K"], r["rep"]) for r in csv.DictReader(f)}
    with open(path, "a", newline="") as f:
        writer = csv.DictWriter(f, FIELDS, extrasaction="ignore")
        if not done:
            writer.writeheader()
        for series, C, prop_us, ber, K, reps in plan:
            for rep in range(1, reps + 1):
                if (series, str(C), str(prop_us), ber, str(K), str(rep)) in done:
                    continue
                cable.configure(C, prop_us, ber)
                tag = f"{series}_C{C}_P{prop_us}_B{ber}_K{K}_r{rep}"
                result = transfer(cable, K, C, prop_us, tag)
                row = dict(result, series=series, C=C, tprop_us=prop_us, ber=ber, K=K, rep=rep)
                writer.writerow(row)
                f.flush()
                os.fsync(f.fileno())
                print(time.strftime("%H:%M:%S"), tag, {k: result[k] for k in
                      ("status", "t_data", "t_total", "i_sent", "retransmissions", "timeouts", "rej_received",
                       "duplicates", "rej_sent", "identical", "actual_prop_us", "rx_killed")}, flush=True)
                settle(result, C, prop_us, K)


C_VALUES = [4800, 9600, 19200, 38400, 57600, 115200]


def campaign_plan():
    plan = [("ber", 9600, 0, b, 997, 10) for b in ("0", "1e-5", "2e-5", "5e-5", "1e-4", "2e-4")]
    plan += [("tprop", 9600, ms * 1000, "0", 997, 5) for ms in (0, 10, 50, 100, 250, 500, 1000)]
    plan += [("c_tprop0", c, 0, "0", 997, 5) for c in C_VALUES]
    plan += [("c_tprop50", c, 50000, "0", 997, 5) for c in C_VALUES]
    plan += [("c_low", c, 0, "0", 997, 3) for c in (1200, 2400)]
    plan += [("k", 9600, 0, "0", k, 5) for k in (16, 32, 64, 128, 256, 512, 997)]
    return plan


PILOT_PLAN = [
    ("pilot_ref", 9600, 0, "0", 997, 2),
    ("pilot_prop", 9600, 100000, "0", 997, 1),
    ("pilot_ber", 9600, 0, "5e-5", 997, 1),
]


# --- Functional tests -------------------------------------------------------

def build_rxcut():
    """Patched COPY of cable.c with rxoff/rxon; cable/cable.c is never edited."""
    src = os.path.join(BUILD, "cable_rxcut.c")
    script = r"""/^struct Parameters par = {/i\
int rxCut = FALSE;
/if (!par.cableOn)$/i\
        if (rxCut)\
            par.rx2txValid[par.rx2txIdx] = 0;
/else if (strcmp(rxStdin, "on") == 0)/i\
            else if (strcmp(rxStdin, "rxoff") == 0)\
            {\
                printf("RX CUT ON\\n");\
                rxCut = TRUE;\
            }\
            else if (strcmp(rxStdin, "rxon") == 0)\
            {\
                printf("RX CUT OFF\\n");\
                rxCut = FALSE;\
            }
"""
    with open(src, "w") as out:
        subprocess.run(["sed", script, os.path.join(LAB, "cable", "cable.c")], stdout=out, check=True)
    subprocess.run(["gcc", "-Wall", "-o", os.path.join(BUILD, "cable_rxcut"), src], check=True)


def cut(off_cmd, off_expect, on_cmd, on_expect, duration):
    def hook(cable, start):
        time.sleep(3)
        cable.send(off_cmd, off_expect)
        t_off = time.monotonic() - start
        time.sleep(max(0, duration - 0.3))
        cable.send(on_cmd, on_expect)
        return [f"{off_cmd} at t={t_off:.2f} s, {on_cmd} at t={time.monotonic() - start:.2f} s"]
    return hook


def interesting(tag, side):
    keep = re.compile(r"Timeout|No valid|REJ\d|Duplicate|BCC2|failed|Repeated|Too many|TIMING|Statistics"
                      r"|File |WARNING|DISC received|UA received|Rx timeout|mismatch|Sent supervision frame: 7E 03 03 00 7E")
    lines = []
    with open(os.path.join(LOGS, f"{tag}_{side}.log"), errors="replace") as f:
        for line in f:
            if keep.search(line):
                lines.append("    " + line.rstrip())
    return lines


def report(out, title, expected, tag, result):
    tx_lines = interesting(tag, "tx")
    sets = sum("7E 03 03 00 7E" in line for line in tx_lines)
    out.write(f"=== {title}\nExpected: {expected}\n")
    if result["_events"]:
        out.write("Commands: " + "; ".join(result["_events"]) + "\n")
    out.write(f"Status: {result['status']}  Integrity: {'identical' if result['identical'] else 'NOT identical / no file'}\n")
    out.write(f"Elapsed (Tx start to Tx exit): {result['wall_s']} s  t_data={result['t_data'] or 'n/a'} t_total={result['t_total'] or 'n/a'}\n")
    out.write(f"Tx stats: I sent={result['i_sent']} retransmissions={result['retransmissions']} "
              f"timeouts={result['timeouts']} REJ received={result['rej_received']}  SET sends={sets}\n")
    out.write(f"Rx stats: I received={result['i_received']} duplicates={result['duplicates']} "
              f"REJ sent={result['rej_sent']}  Rx killed by harness={result['rx_killed']}\n")
    out.write("Tx events (seconds since log start):\n" + "\n".join(tx_lines) + "\n")
    out.write("Rx events (seconds since log start):\n" + "\n".join(interesting(tag, "rx")) + "\n\n")
    out.flush()
    print(title, {k: result[k] for k in ("status", "identical", "wall_s", "timeouts", "retransmissions", "duplicates")}, flush=True)
    settle(result, 9600, 0, 997)


def functional():
    build_rxcut()
    path = os.path.join(RESULTS, "functional.txt")
    with open(path, "w") as out:
        out.write("Functional tests: C=9600, Tprop=0, K=997, penguin.gif (10968 bytes), timeout 4 s, 4 tries.\n\n")
        cable = Cable(name="functional_cable")
        try:
            r = transfer(cable, 997, 9600, 0, "func1")
            report(out, "Test 1: normal transfer", "complete, no errors", "func1", r)
            r = transfer(cable, 997, 9600, 0, "func2",
                         hook=cut("off", "CONNECTION OFF", "on", "CONNECTION ON", 5))
            report(out, "Test 2: cable off ~5 s mid-transfer", "timeout(s) and retransmission, then recovery", "func2", r)
            r = transfer(cable, 997, 9600, 0, "func3", start_rx=False)
            report(out, "Test 3: Tx with no Rx running", "4 SET sends, ~16 s, then exit", "func3", r)
            r = transfer(cable, 997, 9600, 0, "func4",
                         hook=cut("off", "CONNECTION OFF", "on", "CONNECTION ON", 10))
            report(out, "Test 4: cable off ~10 s mid-transfer", "several timeouts, recovery within 4 tries", "func4", r)
            cable.configure(9600, 0, "5e-5")
            r = transfer(cable, 997, 9600, 0, "func5")
            report(out, "Test 5: ber 5e-5 for a whole transfer", "REJs and retransmissions, identical file", "func5", r)
            cable.configure(9600, 0, "0")
        finally:
            cable.quit()
        time.sleep(1)
        cable = Cable(exe="cable_rxcut", name="functional_cable_rxcut")
        try:
            r = transfer(cable, 997, 9600, 0, "func6",
                         hook=cut("rxoff", "RX CUT ON", "rxon", "RX CUT OFF", 5))
            report(out, "Test 6: Rx->Tx direction cut ~5 s mid-transfer (patched cable copy)",
                   "timeout, retransmission, duplicate detected at Rx, RR resent", "func6", r)
        finally:
            cable.quit()
    print("wrote", path, flush=True)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("pilot", "campaign", "functional"):
        sys.exit(__doc__)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    os.makedirs(LOGS, exist_ok=True)
    if mode == "functional":
        return functional()
    cable = Cable(name=f"{mode}_cable_{time.strftime('%Y%m%d_%H%M%S')}")
    try:
        if mode == "pilot":
            run_rows(cable, os.path.join(RESULTS, "pilot.csv"), PILOT_PLAN)
        else:
            run_rows(cable, os.path.join(RESULTS, "runs.csv"), campaign_plan())
    finally:
        cable.quit()
    print("done", flush=True)


if __name__ == "__main__":
    main()
