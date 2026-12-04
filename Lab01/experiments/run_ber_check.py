#!/usr/bin/env python3
"""BER = 2e-4 check: current code vs a test-only build without the 10-REJ limit, interleaved."""
import csv
import os
import time

import run_efficiency as h

BASE = h.BUILD
NOCAP = os.path.join(BASE, "norejcap")
OUT = os.path.join(h.RESULTS, "ber_check.csv")
REPS, BER, C, K = 12, "2e-4", 9600, 997
h.expected_s = lambda *_: 100  # 600 s limit: a slow transfer must not be cut short and censored

cable = h.Cable(name="ber_check_cable")
try:
    cable.configure(C, 0, BER)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, h.FIELDS, extrasaction="ignore")
        w.writeheader()
        for rep in range(1, REPS + 1):
            for series, build in (("base", BASE), ("nocap", NOCAP)):
                h.BUILD = build
                tag = f"berchk_{series}_r{rep}"
                r = h.transfer(cable, K, C, 0, tag)
                w.writerow(dict(r, series=series, C=C, tprop_us=0, ber=BER, K=K, rep=rep))
                f.flush()
                print(time.strftime("%H:%M:%S"), tag, r["status"], r["t_data"], "sent", r["i_sent"],
                      "rej", r["rej_received"], "to", r["timeouts"], flush=True)
                h.settle(r, C, 0, K)
finally:
    cable.quit()
