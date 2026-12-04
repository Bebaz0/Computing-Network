#!/usr/bin/env python3
"""Summarise runs.csv against the efficiency models and draw Figure 1.

Usage: analyze.py [runs.csv] [outdir]
Writes summary.csv and figura1.png to outdir. Run with --check for the model self-check.
"""
import csv
import math
import os
import statistics as st
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "..", "penguin.gif")
NAME = b"penguin.gif"
TIMEOUT = 4.0
ACK = 5  # bytes of an RR/REJ frame
DATA = open(FILE, "rb").read()
B = len(DATA)


def n_frame(packet):
    """Bytes on the wire for an I frame carrying packet, stuffing included."""
    bcc2 = 0
    for x in packet:
        bcc2 ^= x
    return 5 + sum(2 if x in (0x7E, 0x7D) else 1 for x in packet + bytes([bcc2]))


def frames(K):
    """Wire size of every I frame of the transfer: START, DATA..., END."""
    ctl = lambda c: bytes([c, 0, 4]) + B.to_bytes(4, "big") + bytes([1, len(NAME)]) + NAME
    out = [n_frame(ctl(1))]
    for i in range(0, B, K):
        chunk = DATA[i : i + K]
        out.append(n_frame(bytes([2, len(chunk) >> 8, len(chunk) & 255]) + chunk))
    out.append(n_frame(ctl(3)))
    return out


def n_full(K):
    """Mean wire size of the DATA frames that carry K bytes."""
    full = frames(K)[1 : 1 + B // K]
    return sum(full) / len(full)


def t_model(C, tprop, K):
    """Error-free duration of the START..END phase."""
    return sum(10 * (n + ACK) / C + 2 * tprop for n in frames(K))


def s_model(C, tprop, K):
    return 8 * B / (C * t_model(C, tprop, K))


def t_model_err(C, tprop, K, rej, timeouts):
    """t_model plus one cycle per REJ and one timeout per timeout (measured counts).

    Errors hit frames in proportion to their length, so the retried cycle is length-weighted.
    """
    fr = frames(K)
    cycle = sum(n * (10 * (n + ACK) / C + 2 * tprop) for n in fr) / sum(fr)
    return t_model(C, tprop, K) + rej * cycle + timeouts * TIMEOUT


def s_slides(C, tprop, K, fer=0.0):
    """S = (1 - FER) / (1 + 2a) from the theory slides, with a = Tprop / Tf of a full frame."""
    a = tprop / (10 * max(frames(K)) / C)
    return (1 - fer) / (1 + 2 * a)


def fer_est(ber, K):
    """Probability that at least one byte of an average full-size frame is altered."""
    return 1 - (1 - ber) ** (8 * n_full(K))


def p_file_corrupt(ber, K):
    """Probability that BCC2 (XOR) misses an error in some full fragment of the file.

    The cable flips one uniform bit per corrupted byte, so a frame passes when the flips cancel.
    Each fragment is retried until accepted, hence P(corrupt | accepted) per fragment.
    """
    n = n_full(K)
    q = 1 - (1 - ber) ** 8
    p0 = (1 - q) ** n
    pxor = sum(math.comb(8, w) * (1 - q + q * (8 - 2 * w) / 8) ** n for w in range(9)) / 256
    pu = pxor - p0
    return 1 - (1 - pu / (pu + p0)) ** (B // K)


def num(x):
    return float(x) if x not in ("", None) else None


def load(path):
    rows = list(csv.DictReader(open(path)))
    for r in rows:
        r["C"], r["K"] = int(float(r["C"])), int(float(r["K"]))
        r["tprop"] = float(r["tprop_us"]) / 1e6
        r["tprop_real"] = float(r["actual_prop_us"] or r["tprop_us"]) / 1e6
        r["ber"] = float(r["ber"])
        r["ok"] = r["status"] == "ok" and r["identical"] == "1" and r["t_data"] != ""
    return rows


def summarise(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["series"], r["C"], r["tprop"], r["ber"], r["K"])].append(r)
    out = []
    for (series, C, tprop, ber, K), g in groups.items():
        ok = [r for r in g if r["ok"]]
        real = g[0]["tprop_real"]
        d = dict(series=series, C=C, tprop=tprop, ber=ber, K=K, runs=len(g), ok=len(ok))
        if ok:
            ts = [float(r["t_data"]) for r in ok]
            ss = [8 * B / (C * t) for t in ts]
            mean = lambda k: st.mean(num(r[k]) or 0 for r in ok)
            rej, tout = mean("rej_received"), mean("timeouts")
            d.update(
                t=st.mean(ts), t_sd=st.stdev(ts) if len(ts) > 1 else 0.0,
                t_total=mean("t_total"), R=st.mean(8 * B / t for t in ts),
                S=st.mean(ss), S_sd=st.stdev(ss) if len(ss) > 1 else 0.0,
                sent=mean("i_sent"),
                retr=mean("retransmissions"), rej=rej, timeouts=tout,
                duplicates=mean("duplicates"), rej_sent=mean("rej_sent"),
            )
            d["S_err"] = 8 * B / (C * t_model_err(C, real, K, rej, tout))
        # Failed attempts over all runs, failed transfers included: every attempt samples the channel
        sent = sum(num(r["i_sent"]) or 0 for r in g)
        bad = sum((num(r["rej_received"]) or 0) + (num(r["timeouts"]) or 0) for r in g)
        d["attempts"], d["fer"] = sent, bad / sent if sent else None
        d["corrupt"] = sum(r["status"] == "integrity_fail" for r in g)
        d["tx_failed"] = sum(r["status"] == "tx_failed" for r in g)
        d["p_corrupt"] = p_file_corrupt(ber, K) if ber else 0.0
        d["S_model"] = s_model(C, real, K)
        d["S_slides"] = s_slides(C, tprop, K, d.get("fer") or 0)
        d["fer_est"] = fer_est(ber, K)
        d["nI"] = st.mean(frames(K)[1:-1])
        out.append(d)
    return out


def split_panels(summary):
    """Assign each series to a panel by the parameter it varies; pilot runs are ignored."""
    by = defaultdict(list)
    for d in summary:
        if "pilot" not in d["series"].lower():
            by[d["series"]].append(d)
    panels = defaultdict(list)
    for series, g in by.items():
        for key, panel in (("ber", "fer"), ("tprop", "tprop"), ("K", "k"), ("C", "c")):
            if len({d[key] for d in g}) > 1:
                panels[panel] += g
                break
    return panels


def figure(panels, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker

    INK, MUTED, GRID, BASE = "#0b0b0b", "#52514e", "#e1e0d9", "#c3c2b7"
    BLUE, ORANGE = "#2a78d6", "#eb6834"
    plt.rcParams.update({
        "font.family": "Arial", "font.size": 8.5, "axes.edgecolor": BASE, "axes.linewidth": 0.8,
        "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK,
        "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
        "legend.fontsize": 7.5, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
    })
    comma = matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}".replace(".", ","))
    fig, axes = plt.subplots(2, 2, figsize=(7.0, 3.7), sharey=True)
    axes[0, 0].yaxis.set_major_formatter(comma)
    axes[0, 0].xaxis.set_major_formatter(comma)
    (ax_f, ax_t), (ax_c, ax_k) = axes
    for ax in axes.flat:
        ax.set_ylim(0, 1.06)
        ax.grid(True, color=GRID, linewidth=0.5)
        ax.set_axisbelow(True)
    for ax in axes[:, 0]:
        ax.set_ylabel("Eficiência S")

    def measured(ax, g, x, color=BLUE, label="Medido"):
        g = [d for d in g if d["ok"]]
        ax.errorbar([x(d) for d in g], [d["S"] for d in g], yerr=[d["S_sd"] for d in g], fmt="o",
                    ms=3.5, color=color, ecolor=color, elinewidth=1, capsize=2, mec="#fcfcfb",
                    mew=0.5, label=label, zorder=3)

    def line(ax, xs, ys, style, color=MUTED, label=None):
        ax.plot(xs, ys, style, color=color, lw=1.2, label=label, zorder=2)

    C0, K0 = 9600, 997
    # S(FER)
    g = sorted(panels["fer"], key=lambda d: d["ber"])
    xs = [i / 100 for i in range(0, 101)]
    measured(ax_f, g, lambda d: d["fer"])
    done = [d for d in g if d["ok"]]
    ax_f.plot([d["fer"] for d in done], [d["S_err"] for d in done], "D", ms=3.5, mfc="none",
              color=ORANGE, mew=0.9, label="Com REJ e timeouts", zorder=3)
    line(ax_f, xs, [s_model(C0, 0, K0) * (1 - x) for x in xs], "-", label="S$_0$ (1 − FER)")
    line(ax_f, xs, [1 - x for x in xs], "--", label="Slides: 1 − FER")
    ax_f.set_xlabel("FER medida")
    ax_f.set_xlim(left=0, right=0.8)
    lone = [d for d in done if d["ok"] == 1]
    for d in lone:
        ax_f.annotate("n = 1", (d["fer"], d["S"]), xytext=(0, -11), textcoords="offset points",
                      ha="center", fontsize=7, color=MUTED)
    # S(Tprop)
    g = sorted(panels["tprop"], key=lambda d: d["tprop"])
    xs = [i / 1000 for i in range(0, 1001, 10)]
    measured(ax_t, g, lambda d: d["tprop"] * 1e3)
    line(ax_t, [x * 1e3 for x in xs], [s_model(C0, x, K0) for x in xs], "-", label="S$_0$ (modelo completo)")
    line(ax_t, [x * 1e3 for x in xs], [s_slides(C0, x, K0) for x in xs], "--", label="Slides: 1/(1 + 2a)")
    ax_t.set_xlabel("Tprop por sentido (ms)")
    # S(C), one measured set per Tprop
    allc = panels["c"]
    cs = sorted({d["C"] for d in allc})
    for tprop, color in zip(sorted({d["tprop"] for d in allc}), (BLUE, ORANGE)):
        g = sorted((d for d in allc if d["tprop"] == tprop), key=lambda d: d["C"])
        measured(ax_c, g, lambda d: d["C"], color, f"Medido, Tprop = {tprop * 1e3:.0f} ms")
        own = [d["C"] for d in g]
        line(ax_c, own, [s_model(c, tprop, K0) for c in own], "-", color, f"S$_0$, Tprop = {tprop * 1e3:.0f} ms")
    ax_c.set_xscale("log", base=2)
    ax_c.set_xticks(cs)
    ax_c.set_xticklabels(["" if c == 57600 else f"{c / 1000:g}k".replace(".", ",") for c in cs])
    ax_c.minorticks_off()
    ax_c.set_xlabel("C (bit/s)")
    ax_c.annotate("Tf > timeout", (1200, 0.3924), xytext=(1700, 0.53), ha="center", fontsize=7, color=MUTED)
    # S(L)
    g = sorted(panels["k"], key=lambda d: d["K"])
    ks = sorted(d["K"] for d in g)
    measured(ax_k, g, lambda d: d["K"])
    line(ax_k, ks, [s_model(C0, 0, k) for k in ks], "-", label="S$_0$ (modelo completo)")
    line(ax_k, ks, [1 for _ in ks], "--", label="Slides: 1/(1 + 2a), a = 0")
    ax_k.set_xscale("log", base=2)
    ax_k.set_xticks(ks)
    ax_k.set_xticklabels([str(k) for k in ks])
    ax_k.minorticks_off()
    ax_k.set_xlabel("K (bytes úteis por trama), L = 8(K + 9 + e) bit")
    for ax, tag in ((ax_f, "a"), (ax_t, "b"), (ax_c, "c"), (ax_k, "d")):
        ax.set_title(f"({tag})", loc="left", fontsize=8, fontweight="bold", color=INK, pad=3)
    # Lower left is the only empty corner; a legend handle over the curves reads as a data point.
    ax_f.legend(loc="lower left", fontsize=7, labelspacing=0.25, borderaxespad=0.2, handlelength=1.6)
    ax_t.legend(loc="upper right")
    ax_c.legend(loc="lower right", ncol=2, columnspacing=0.8, handletextpad=0.3, fontsize=6.5)
    ax_k.legend(loc="lower right")
    fig.tight_layout(pad=0.4, w_pad=0.8, h_pad=0.6)
    fig.savefig(path, dpi=300, facecolor="white")


def check():
    for got, want, tol in (
        (s_model(9600, 0, 997), 0.779, 1e-3), (s_model(9600, 1.0, 997), 0.230, 1e-3),
        (s_model(9600, 0, 16), 0.424, 1e-3), (s_model(115200, 0.05, 997), 0.320, 1e-3),
        (s_slides(9600, 0, 997, 0.25), 0.75, 1e-9), (len(frames(997)), 14, 0),
    ):
        assert abs(got - want) <= tol, (got, want)
    assert t_model_err(9600, 0, 997, 0, 1) == t_model(9600, 0, 997) + TIMEOUT
    print("model check ok")


if __name__ == "__main__":
    check()
    if "--check" in sys.argv:
        sys.exit()
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "results", "runs.csv")
    dst = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "results")
    summary = summarise(load(src))
    keys = ["series", "C", "tprop", "ber", "K", "runs", "ok", "t", "t_sd", "t_total", "R", "S", "S_sd",
            "S_model", "S_err", "S_slides", "fer", "fer_est", "attempts", "corrupt", "tx_failed", "p_corrupt", "nI", "sent", "retr",
            "rej", "timeouts", "duplicates", "rej_sent"]
    with open(os.path.join(dst, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, keys, extrasaction="ignore")
        w.writeheader()
        for d in sorted(summary, key=lambda d: (d["series"], d["C"], d["tprop"], d["ber"], d["K"])):
            w.writerow({k: f"{v:.4g}" if isinstance(v, float) else v for k, v in d.items()})
    figure(split_panels(summary), os.path.join(dst, "figura1.png"))
    print("wrote", dst)
