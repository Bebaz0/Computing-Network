# Gera os dois diagramas do relatorio: sessao FTP e topologia da bancada.
# Uso (a partir de Lab02/): python3 relatorio/diagramas.py
import os
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

AQUI = os.path.dirname(os.path.abspath(__file__))
IMAGENS = os.path.join(AQUI, "imagens")
AZUL, LARANJA = "#257de0", "#f47230"  # ligacao de controlo, ligacao de dados
TEXTO, TEXTO2, LINHA = "#191919", "#666666", "#9a9a9a"
plt.rcParams.update({"font.size": 8, "text.color": TEXTO})


def caixa(ax, x, y, w, h, texto, cor="#ffffff", borda=LINHA, peso="normal", tam=8):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.08",
                                fc=cor, ec=borda, lw=1))
    ax.text(x + w / 2, y + h / 2, texto, ha="center", va="center", fontweight=peso, fontsize=tam)


def seta(ax, x0, y0, x1, y1, cor, texto="", lado="center", dy=0.06):
    ax.annotate("", (x1, y1), (x0, y0), arrowprops=dict(arrowstyle="-|>", color=cor, lw=1.2,
                                                       shrinkA=0, shrinkB=0))
    if texto:
        ax.text((x0 + x1) / 2, (y0 + y1) / 2 + dy, texto, ha=lado, va="bottom", fontsize=7.5)


def guardar(fig, nome):
    fig.savefig(os.path.join(IMAGENS, nome), dpi=220, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)
    print("gerado", nome)


os.makedirs(IMAGENS, exist_ok=True)

# ---------------------------------------------------------------- sessao FTP
fig, ax = plt.subplots(figsize=(6.3, 3.4))
ax.set_xlim(0, 10)
ax.set_ylim(-0.2, 9.9)
ax.axis("off")
C, S = 2.0, 8.0  # linhas de vida
caixa(ax, C - 1.6, 8.85, 3.2, 1.0, "cliente download\n(portas efémeras)", peso="bold", tam=7.5)
caixa(ax, S - 1.6, 8.85, 3.2, 1.0, "servidor FTP\n(porta 21 / porta PASV)", peso="bold", tam=7.5)
for x in (C, S):
    ax.plot([x, x], [0, 8.85], color=LINHA, lw=0.8, ls=(0, (3, 2)))

passos = [  # (sentido, texto, ligacao)
    ("ida", "SYN / SYN+ACK / ACK  (ligação de controlo → porta 21)", "c"),
    ("volta", "220  (pode ter várias linhas: 220- … 220 )", "c"),
    ("ida", "USER anonymous  →  331      PASS  →  230", "c"),
    ("ida", "TYPE I  →  200", "c"),
    ("ida", "PASV  →  227 (h1,h2,h3,h4,p1,p2)", "c"),
    ("ida", "SYN / SYN+ACK / ACK  (ligação de dados → porta p1×256+p2)", "d"),
    ("ida", "RETR /caminho  →  150", "c"),
    ("volta", "conteúdo do ficheiro … FIN (o servidor fecha: EOF)", "d"),
    ("volta", "226 Transfer complete", "c"),
    ("ida", "QUIT  →  221, FIN nos dois sentidos", "c"),
]
y = 8.1
for sentido, texto, lig in passos:
    cor = AZUL if lig == "c" else LARANJA
    x0, x1 = (C, S) if sentido == "ida" else (S, C)
    seta(ax, x0, y, x1, y, cor, texto)
    y -= 0.82
ax.plot([], [], color=AZUL, lw=1.5, label="ligação de controlo (porta 21)")
ax.plot([], [], color=LARANJA, lw=1.5, label="ligação de dados (modo passivo)")
ax.legend(loc="lower center", ncol=2, frameon=False, bbox_to_anchor=(0.5, -0.08), fontsize=7.5)
guardar(fig, "diagrama-ftp.png")

# ---------------------------------------------------------------- topologia
fig, ax = plt.subplots(figsize=(6.3, 3.0))
ax.set_xlim(0, 15)
ax.set_ylim(0, 7.0)
ax.axis("off")
T = 7  # tamanho de letra

# switch com as duas bridges
ax.add_patch(FancyBboxPatch((3.3, 2.0), 5.6, 1.9, boxstyle="round,pad=0,rounding_size=0.1",
                            fc="#f4f4f4", ec=LINHA, lw=1))
ax.text(8.75, 2.25, "switch MikroTik", ha="right", va="center", color=TEXTO2, fontsize=T)
caixa(ax, 3.5, 2.55, 2.5, 1.1, "bridgeY0\n172.16.Y0.0/24", cor="#e3effc", borda=AZUL, tam=T)
caixa(ax, 6.2, 2.55, 2.5, 1.1, "bridgeY1\n172.16.Y1.0/24", cor="#fde9de", borda=LARANJA, tam=T)

# tux e router
caixa(ax, 0.1, 4.6, 2.4, 1.1, "tuxY3\nif_e1 .1", peso="bold", tam=T)
caixa(ax, 3.6, 4.6, 4.9, 1.1, "tuxY4 (router Linux)\nif_e1 .254 · if_e2 .253", peso="bold", tam=T)
caixa(ax, 0.1, 0.3, 2.4, 1.1, "tuxY2\nif_e1 .1", peso="bold", tam=T)
caixa(ax, 9.5, 2.55, 2.0, 1.1, "Rc (NAT)\nether2 .254", peso="bold", tam=T)


def linha(xy0, xy1, cor=LINHA, texto="", **kw):
    ax.plot([xy0[0], xy1[0]], [xy0[1], xy1[1]], color=cor, lw=1.2)
    if texto:
        ax.text((xy0[0] + xy1[0]) / 2, (xy0[1] + xy1[1]) / 2, texto, fontsize=6.5,
                color=TEXTO2, **kw)


linha((1.3, 4.6), (4.2, 3.65), AZUL, "ether2  ", ha="right", va="top")
linha((4.9, 4.6), (4.9, 3.65), AZUL, " ether4", ha="left", va="center")
linha((7.4, 4.6), (7.4, 3.65), LARANJA, " ether12", ha="left", va="center")
linha((1.3, 1.4), (7.0, 2.55), LARANJA, "ether10", ha="left", va="top")
linha((8.7, 3.1), (9.5, 3.1), LARANJA, "\nether15", ha="center", va="top")

# rede do laboratorio
caixa(ax, 12.5, 1.3, 2.4, 3.6, "rede do\nlaboratório\n172.16.1.0/24\n\nservidor\nFTP .10\n\ngateway .254\n→ Internet",
      cor="#f4f4f4", tam=T)
linha((11.5, 3.1), (12.5, 3.1), LINHA, "\nether1\n.Y9", ha="center", va="top")

# rede de gestao
caixa(ax, 0.1, 6.15, 14.8, 0.7, "rede de gestão 10.227.20.0/24 (if_mng de todos os tux)  ·  DNS 10.227.20.3",
      cor="#f4f4f4", tam=T)
guardar(fig, "diagrama-topologia.png")
