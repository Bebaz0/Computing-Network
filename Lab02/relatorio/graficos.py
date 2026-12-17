# Gera os graficos da experiencia 6 a partir da saida de tools/tcpstats.py.
# Uso (a partir de Lab02/): python3 relatorio/graficos.py
import os
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

AQUI = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(AQUI, "..", "experiments", "exp6", "logs")
IMAGENS = os.path.join(AQUI, "imagens")

AZUL, LARANJA = "#257de0", "#f47230"  # tux23, tux22
TEXTO, TEXTO2, GRELHA = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": TEXTO2, "axes.labelcolor": TEXTO,
    "xtick.color": TEXTO2, "ytick.color": TEXTO2, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRELHA,
    "grid.linewidth": 0.6, "lines.linewidth": 1.6, "legend.frameon": False,
})


def ler(nome):
    """Devolve (inicio em epoch, lista de (t, Mbit/s, RTT ms))."""
    inicio, linhas = None, []
    with open(os.path.join(LOGS, nome)) as f:
        for linha in f:
            if "start (epoch)" in linha:
                inicio = float(linha.split("start (epoch)")[1].split(",")[0])
            campos = linha.split()
            if len(campos) == 8 and campos[0][0].isdigit():
                linhas.append((float(campos[0]), float(campos[1]), float(campos[6])))
    return inicio, linhas


def guardar(fig, nome):
    fig.tight_layout()
    fig.savefig(os.path.join(IMAGENS, nome), dpi=200)
    plt.close(fig)
    print("gerado", nome)


os.makedirs(IMAGENS, exist_ok=True)

# Dois downloads: tux23 de 0 a 75 s, tux22 a partir de ~25 s (alinhados pelo inicio em epoch)
i23, d23 = ler("stats-two-tux23.txt")
i22, d22 = ler("stats-two-tux22.txt")
desvio = i22 - i23
t23 = [t for t, _, _ in d23]
t22 = [t + desvio for t, _, _ in d22]

fig, ax = plt.subplots(figsize=(6.3, 2.2))
ax.axvspan(t22[0], t22[-1] + 1, color="#f2f2f2", zorder=0)
ax.text((t22[0] + t22[-1] + 1) / 2, 30, "dois downloads em simultâneo", ha="center", color=TEXTO2)
ax.plot(t23, [m for _, m, _ in d23], color=AZUL, label="tux23 (ligação de dados)")
ax.plot(t22, [m for _, m, _ in d22], color=LARANJA, label="tux22 (ligação de dados)")
ax.set_xlabel("tempo desde o início do download no tux23 (s)")
ax.set_ylabel("débito útil (Mbit/s)")
ax.set_ylim(0, 105)
ax.set_xlim(0, t23[-1] + 1)
ax.legend(loc="lower left", ncol=2)
guardar(fig, "exp6-two-throughput.png")

# RTT: (a) download sozinho, intervalos de 50 ms; (b) dois downloads, intervalos de 1 s
_, d50 = ler("stats-iso-tux23-50ms.txt")
fig, (a, b) = plt.subplots(1, 2, figsize=(6.3, 2.2))
a.plot([t for t, _, _ in d50], [r for _, _, r in d50], color=AZUL)
a.set_title("(a) tux23 sozinho, intervalos de 50 ms", fontsize=9, color=TEXTO)
a.set_xlabel("tempo (s)")
a.set_ylabel("RTT (ms)")
a.set_ylim(0, None)
b.axvspan(t22[0], t22[-1] + 1, color="#f2f2f2", zorder=0)
b.plot(t23, [r for _, _, r in d23], color=AZUL, label="tux23")
b.plot(t22, [r for _, _, r in d22], color=LARANJA, label="tux22")
b.set_title("(b) dois downloads, intervalos de 1 s", fontsize=9, color=TEXTO)
b.set_xlabel("tempo (s)")
b.set_ylim(0, None)
b.set_xlim(0, t23[-1] + 1)
b.legend(loc="upper right")
guardar(fig, "exp6-rtt.png")
