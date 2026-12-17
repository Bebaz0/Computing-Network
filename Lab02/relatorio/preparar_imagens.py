# Copia para relatorio/imagens/ os screenshots usados no relatorio.
# Os do Wireshark sao recortados: fica so a barra de filtro e a lista de pacotes,
# sem a area em branco nem o painel de detalhes, para se lerem numa pagina A4.
# Uso (a partir de Lab02/): python3 relatorio/preparar_imagens.py
import os
from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.join(AQUI, "..", "experiments")
IMAGENS = os.path.join(AQUI, "imagens")

# (origem em experiments/, destino em imagens/, recorte: True, "altura" ou False)
FIGURAS = [
    ("exp6/screenshots/ws-small-ftp.png", "parte1-ftp.png", True),
    ("exp1/screenshots/ws-all.png", "exp1-arp-icmp.png", True),
    ("exp2/screenshots/term-switch-bridges.png", "exp2-bridges.png", False),
    ("exp2/screenshots/ws-bcast70-tux72.png", "exp2-bcast70-tux72.png", True),
    ("exp2/screenshots/ws-bcast70-tux74.png", "exp2-bcast70-tux74.png", True),
    ("exp3/screenshots/ws-exp3-tux24-e1.png", "exp3-tux24-e1.png", True),
    ("exp3/screenshots/ws-exp3-tux24-e2.png", "exp3-tux24-e2.png", True),
    ("exp4/screenshots/ws-exp4-step4a-tux22.png", "exp4-redirect.png", True),
    ("exp4/screenshots/ws-exp4-step5-tux24e2.png", "exp4-nat-on.png", True),
    ("exp4/screenshots/ws-exp4-step7-tux24e2.png", "exp4-nat-off.png", True),
    ("exp5/screenshots/ws-internet.png", "exp5-dns.png", True),
    ("exp5/screenshots/ws-internet-response.png", "exp5-dns-resposta.png", False),
    ("exp6/screenshots/ws-small-syn-fin.png", "exp6-syn-fin.png", True),
    ("exp6/screenshots/ws-iso-arq.png", "exp6-arq.png", "altura")  # linhas escuras longas: so a altura,
]


def branca(img, y, x1):
    """Linha y quase toda branca (ignora a margem esquerda e direita)."""
    pixels = [img.getpixel((x, y)) for x in range(20, x1, 4)]
    return all(min(p[:3]) > 235 for p in pixels)


def recortar(img, aparar_direita=True):
    img = img.convert("RGB")
    w, h = img.size
    # topo: barra de filtro (fundo verde claro)
    # (sem filtro a barra fica branca: usa-se a primeira linha branca abaixo da barra de ferramentas)
    cor = (175, 255, 175)
    if not any(img.getpixel((w // 3, y)) == cor for y in range(h // 4)):
        cor = (255, 255, 255)
    topo = next(y for y in range(50, h) if img.getpixel((w // 3, y)) == cor) - 4
    # fundo: primeira faixa de 15 linhas brancas abaixo do cabecalho da lista
    y = topo + 40
    while y < h - 15 and not all(branca(img, y + k, w - 20) for k in range(15)):
        y += 1
    fundo = y + 4
    if not aparar_direita:
        return img.crop((0, topo, w, fundo))
    # direita: ultima coluna com texto escuro, ignorando linhas de fundo escuro ou selecionadas
    linhas = [yy for yy in range(topo + 30, fundo) if max(img.getpixel((w - 40, yy))) >= 150]
    dir_ = w - 1
    while dir_ > w // 2 and not any(max(img.getpixel((dir_, yy))) < 140 for yy in linhas):
        dir_ -= 1
    return img.crop((0, topo, min(w, dir_ + 30), fundo))


os.makedirs(IMAGENS, exist_ok=True)
for origem, destino, cortar in FIGURAS:
    img = Image.open(os.path.join(EXP, origem))
    if cortar:
        img = recortar(img, cortar is True)
    img.save(os.path.join(IMAGENS, destino))
    print(destino, img.size)
