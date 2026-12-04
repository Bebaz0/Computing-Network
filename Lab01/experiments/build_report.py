#!/usr/bin/env python3
"""Build Relatorio_Lab1.docx from the draft and the measured results, and estimate its page count."""
import copy
import csv
import os
import statistics as st
import sys

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyze as a

SRC = sys.argv[1]
DST = os.path.join(HERE, "..", "relatorio", "Relatorio_Lab1.docx")
FIG = os.path.join(HERE, "results", "figura1.png")

summary = a.summarise(a.load(os.path.join(HERE, "results", "runs.csv")))


def cell(series, **kw):
    hits = [d for d in summary if d["series"] == series and all(d[k] == v for k, v in kw.items())]
    assert len(hits) == 1, (series, kw, len(hits))
    return hits[0]


def n(x, dec=3):
    return f"{x:.{dec}f}".replace(".", ",")


def thousands(x):
    return f"{round(x):,}".replace(",", " ")


# Values every sentence below relies on: fail the build if the data stops supporting them.
free = [d for d in summary if d["ber"] == 0 and d["series"] != "c_low"]
assert len(free) == 27 and all(d["ok"] == d["runs"] for d in free)
assert max(abs(d["S"] - d["S_model"]) for d in free) < 0.0004
assert max(d["S_sd"] for d in free) < 0.001
ber = sorted((d for d in summary if d["series"] == "ber"), key=lambda d: d["ber"])
errs = ber[1:]
assert max(abs(d["S"] - a.s_model(9600, 0, 997) * (1 - d["fer"])) for d in errs) < 0.032
assert max(abs(d["S"] - d["S_err"]) for d in errs) < 0.033
assert sum(d["corrupt"] for d in ber) == 7 and sum(d["tx_failed"] for d in ber) == 6
assert sum(d["runs"] for d in summary) == 196
assert len(a.frames(16)) == 688 and len(a.frames(997)) == 14

T = {t: cell("tprop", tprop=t) for t in (0.0, 1.0)}
ref = T[0.0]
K = {k: cell("k", K=k) for k in (16, 997)}
c0 = {c: cell("c_tprop0", C=c) for c in (4800, 115200)}
c5 = {c: cell("c_tprop50", C=c) for c in (4800, 115200)}
lo = {c: cell("c_low", C=c) for c in (1200, 2400)}
b = {d["ber"]: d for d in ber}
slides1s = a.s_slides(9600, 1.0, 997)
a1s = 1.0 / (10 * max(a.frames(997)) / 9600)
a5l, a5h = (0.05 / (10 * max(a.frames(997)) / c) for c in (4800, 115200))
cycle = 10 * (a.n_full(997) + a.ACK) / 9600
rows = a.load(os.path.join(HERE, "results", "runs.csv"))
rb = [r for r in rows if r["series"] == "ber"]
nrej, nto = sum(int(r["rej_received"]) for r in rb), sum(int(r["timeouts"]) for r in rb)

d = docx.Document(SRC)
body = list(d.element.body.iterchildren())


def P(i):
    return Paragraph(body[i], d)


def put(par, text):
    r0 = par.runs[0]
    r0.text = text
    for r in par.runs[1:]:
        r._r.getparent().remove(r._r)
    return par


def after(el, template, text):
    new = copy.deepcopy(template._p)
    el.addnext(new)
    return put(Paragraph(new, d), text)


def drop(*idx):
    for i in idx:
        body[i].getparent().remove(body[i])


def fill(tb, table):
    for row, vals in zip(tb.rows, table):
        for c, v in zip(row.cells, vals):
            put(c.paragraphs[0], v)


put(P(5), "Este trabalho mede a eficiência S de um protocolo Stop-and-Wait ARQ com RR, REJ, BCC e retransmissões, numa ligação "
    f"RS-232 emulada. Em 196 transferências de um ficheiro de 10 968 bytes, S atingiu {n(ref['S'])} sem erros nem atraso e desceu para "
    f"{n(T[1.0]['S'])} com Tprop = 1 s, {n(K[16]['S'])} com K = 16 bytes e {n(b[1e-4]['S'])} com FER = {n(b[1e-4]['fer'], 2)}. Sem erros e "
    "com C ≥ 4800 bit/s, um modelo com 8N1 e tramas de controlo difere no máximo 0,0003 das medições. A BCC2 por XOR deixou passar "
    "erros a partir de BER = 5×10⁻⁵.")

put(P(7), "O objetivo do Lab 1 é implementar um serviço de ligação de dados para transferir ficheiros entre dois sistemas Linux através de RS-232. "
    "Neste relatório, o desempenho é caracterizado pelo débito útil R e pela eficiência S, medidos sob condições controladas e relacionados com o custo das "
    "tramas, a espera por confirmação e os mecanismos de recuperação.")

put(P(9), "A aplicação envia START, fragmentos DATA e END em tramas I; a ligação abre por SET/UA e fecha por DISC/DISC/UA, sobre uma "
    "porta série em 8N1. BCC1 protege A e C por XOR; BCC2 protege o pacote antes de stuffing, que escapa 0x7E e 0x7D. O emissor aguarda RR "
    "com o próximo número esperado antes de alternar Ns; o recetor descarta e volta a confirmar uma trama com Ns diferente do esperado. "
    "Numa trama nova, BCC2 incorreto origina REJ e reenvio imediato; cabeçalhos inválidos e perdas de tramas ou confirmações recuperam "
    "por timeout de 4 s. O emissor desiste ao quarto timeout ou ao décimo REJ da mesma trama.")
put(P(11), "Um fragmento de K bytes úteis (K ≤ 997) ocupa uma trama I de nI = K + 9 + e bytes, incluindo flags, cabeçalhos e e bytes de "
    "stuffing, ou seja, L = 8nI bits. RR e REJ têm 5 bytes.")

put(P(15), "As experiências usaram o cabo virtual cable.c com socat em macOS, variando um parâmetro de cada vez (Tabela 1). Cada "
    "transferência enviou penguin.gif (B = 10 968 bytes): na referência, 14 tramas I, isto é, START, 11 fragmentos de 997 bytes, 1 de 1 byte e "
    "END. A referência é C = 9600 bit/s, Tprop = 0, BER = 0 e K = 997 bytes. K foi definido numa compilação de teste.")
put(P(16), "Tabela 1. Parâmetros das experiências (196 transferências).")
fill(Table(body[17], d), [
    ("Parâmetro", "Valores ensaiados (repetições)", "Condições fixas"),
    ("BER para variar FER", "0, 1×10⁻⁵, 2×10⁻⁵, 5×10⁻⁵, 1×10⁻⁴, 2×10⁻⁴ (10)", "C, Tprop e K de referência"),
    ("Tprop por sentido", "0, 10, 50, 100, 250, 500, 1000 ms (5)", "C, BER e K de referência"),
    ("C", "4800 a 115 200 bit/s, com Tprop = 0 e 50 ms (5); 1200 e 2400 bit/s (3)", "BER e K de referência"),
    ("K", "16, 32, 64, 128, 256, 512, 997 bytes (5)", "C, Tprop e BER de referência"),
])
put(P(18), "No cabo virtual, baud define C e prop define o atraso, aproximado a múltiplos de 10/C. O comando ber altera cada byte, nos dois "
    "sentidos, com probabilidade 1 − (1 − b)⁸, invertendo um dos seus bits.")
put(P(19), "O tempo t foi medido no emissor com clock_gettime(), desde antes de enviar START até à confirmação de END, excluindo abertura e fecho. "
    "Cada ficheiro recebido foi comparado byte a byte e as médias de t, R e S usam só transferências com ficheiro idêntico:")
put(P(21), "C é o baudrate. Cada byte ocupa dez tempos de bit em 8N1, logo S ≤ 0,8. Os slides dão S = (1 − FER)/(1 + 2a), com a = Tprop/Tf e "
    "Tf = 10nI/C. O modelo completo inclui 8N1 e confirmações, somando o ciclo sem erros de cada trama I:")
put(P(22), "dᵢ = 10(nᵢ + 5)/C + 2Tprop                 S₀ = 8B/(C Σdᵢ)")
put(P(23), "A soma inclui START, END e o último fragmento, com nᵢ dos bytes reais do ficheiro. Com erros, compara-se S com S₀(1 − FER) e com um "
    "modelo que acrescenta um ciclo por REJ e 4 s por timeout medidos. A FER medida é (REJ + timeouts)/(tramas I enviadas), em todas as repetições, "
    f"sem SET e DISC; a estimada é 1 − (1 − b)^(8nI), com nI = {round(a.n_full(997))} bytes.")

put(P(27), "A série sem erros confirma o modelo completo. Nas 27 condições com BER = 0 e C ≥ 4800 bit/s, todos os ficheiros chegaram idênticos, "
    "S difere no máximo 0,0003 de S₀ e o desvio-padrão de S fica abaixo de 0,001, porque o emulador impõe um ritmo determinístico.")
put(P(29), "Tabela 2. Síntese das séries (médias por condição).")
fill(Table(body[30], d), [
    ("Série", "Tempo e eficiência", "Discussão"),
    ("FER", f"0 a {n(b[1e-4]['fer'], 2)}: t de {n(ref['t'], 2)} a {n(b[1e-4]['t'], 2)} s; S de {n(ref['S'])} a {n(b[1e-4]['S'])}",
     f"{nrej} REJ e {nto} timeouts; cada REJ custa {n(cycle, 2)} s"),
    ("Tprop", f"0 a 1000 ms: t de {n(T[0.0]['t'], 2)} a {n(T[1.0]['t'], 2)} s; S de {n(T[0.0]['S'])} a {n(T[1.0]['S'])}",
     "14 ciclos × 2Tprop somam 28 s a 1 s"),
    ("C", f"4800 a 115 200 bit/s: t de {n(c0[4800]['t'], 2)} a {n(c0[115200]['t'], 2)} s; S = {n(c0[4800]['S'])} (Tprop = 0), de {n(c5[4800]['S'])} a {n(c5[115200]['S'])} (50 ms)",
     f"Com 50 ms, R vai de {thousands(c5[4800]['R'])} a {thousands(c5[115200]['R'])} bit/s"),
    ("L", f"16 a 997 bytes: t de {n(K[16]['t'], 2)} a {n(K[997]['t'], 2)} s; S de {n(K[16]['S'])} a {n(K[997]['S'])}",
     "688 contra 14 tramas I; stuffing de 0,6 %"),
])

def set_widths(el, widths):
    q = docx.oxml.ns.qn
    for g, w in zip(el.find(q("w:tblGrid")), widths):
        g.set(q("w:w"), str(w))
    for tr in el.findall(q("w:tr")):
        for tc, w in zip(tr.findall(q("w:tc")), widths):
            tc.find(q("w:tcPr")).find(q("w:tcW")).set(q("w:w"), str(w))


set_widths(body[17], [2000, 5280, 2800])
set_widths(body[30], [750, 5130, 4200])

# Figure and its caption replace the placeholder paragraph
fig_p = P(31)
put(fig_p, "")
fig_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
fig_p.paragraph_format.keep_with_next = True
pic = fig_p.runs[0].add_picture(FIG, width=Inches(6.3))
pic._inline.docPr.set("descr", "Quatro gráficos de S medida e modelos em função de FER, Tprop, C e K")
cap = after(fig_p._p, P(29), "Figura 1. S medida e modelos em função de (a) FER, (b) Tprop, (c) C e (d) K. Barras: desvio-padrão.")

tprop_par = after(cap._p, P(27),
    f"O atraso reduz S porque cada trama I espera 2Tprop pela confirmação. Com Tprop = 1 s (a = {n(a1s, 2)}), os slides dão {n(slides1s)} e a medição "
    f"{n(T[1.0]['S'])}; a diferença vem de 8N1, cabeçalhos, confirmações e dos três ciclos de START, END e último fragmento, quase sem dados úteis. "
    f"O mesmo a explica S(C): com Tprop = 50 ms, a vai de {n(a5l, 2)} a {n(a5h, 2)} e S desce de {n(c5[4800]['S'])} para {n(c5[115200]['S'])}.")
low_par = after(tprop_par._p, P(27),
    f"Abaixo de 4800 bit/s domina o timeout fixo. A 1200 e 2400 bit/s, Tf atinge 8,5 s e 4,25 s, acima dos 4 s do temporizador: cada transferência teve "
    f"{round(lo[1200]['timeouts'])} e {round(lo[2400]['timeouts'])} timeouts prematuros, com igual número de duplicados, e S caiu para "
    f"{n(lo[1200]['S'])} e {n(lo[2400]['S'])}, cerca de metade de S₀, com ficheiro idêntico.")
k_par = after(low_par._p, P(27),
    f"O tamanho de trama pesa através dos 14 bytes fixos por ciclo (9 da trama I e 5 da confirmação), o que aproxima S de 0,8K/(K + 14 + e). Com a = 0, os "
    "slides dão 1 para qualquer L e não captam este custo.")
fer_par = after(k_par._p, P(27),
    "A FER reduz S quase na proporção prevista (Tabela 3): S₀(1 − FER) difere até 0,031 das medições e o modelo com REJ e timeouts até 0,033. Os timeouts "
    "são raros porque a maioria dos erros atinge bytes de dados e recupera por REJ. A FER medida inclui tramas curtas e tende a ficar abaixo da estimada.")
cap3 = after(fer_par._p, P(29), "Tabela 3. Efeito do BER (10 transferências por condição).")

# Table 3 reuses the cell formatting of Table 2, with its own column layout
widths = [1000, 1050, 1100, 2130, 1500, 1500, 1800]
t3 = copy.deepcopy(body[30])
cap3._p.addnext(t3)
tb3 = Table(t3, d)
grid = t3.find(docx.oxml.ns.qn("w:tblGrid"))
for g in list(grid):
    grid.remove(g)
for w in widths:
    g = docx.oxml.OxmlElement("w:gridCol")
    g.set(docx.oxml.ns.qn("w:w"), str(w))
    grid.append(g)
head, proto = t3.findall(docx.oxml.ns.qn("w:tr"))[0], t3.findall(docx.oxml.ns.qn("w:tr"))[1]
for tr in t3.findall(docx.oxml.ns.qn("w:tr"))[2:]:
    t3.remove(tr)
for _ in range(len(ber) - 1):
    head.getparent().append(copy.deepcopy(proto))
for tr in t3.findall(docx.oxml.ns.qn("w:tr")):
    tcs = tr.findall(docx.oxml.ns.qn("w:tc"))
    for tc in tcs[1:]:
        tr.remove(tc)
    for _ in widths[1:]:
        tr.append(copy.deepcopy(tcs[0]))
    for tc, w in zip(tr.findall(docx.oxml.ns.qn("w:tc")), widths):
        tc.find(docx.oxml.ns.qn("w:tcPr")).find(docx.oxml.ns.qn("w:tcW")).set(docx.oxml.ns.qn("w:w"), str(w))
tb3 = Table(t3, d)
BER = {0.0: "0", 1e-5: "1×10⁻⁵", 2e-5: "2×10⁻⁵", 5e-5: "5×10⁻⁵", 1e-4: "1×10⁻⁴", 2e-4: "2×10⁻⁴"}
table3 = [("BER", "FER est.", "FER med.", "Idênticos / alterados / falhados", "t (s)", "S", "S₀(1 − FER)")]
for x in ber:
    table3.append((BER[x["ber"]], n(x["fer_est"], 2), n(x["fer"], 2), f"{x['ok']} / {x['corrupt']} / {x['tx_failed']}",
                   f"{n(x['t'], 2)} ± {n(x['t_sd'], 2)}" if x["ok"] > 1 else n(x["t"], 2),
                   f"{n(x['S'])} ± {n(x['S_sd'])}" if x["ok"] > 1 else n(x["S"]),
                   n(a.s_model(9600, 0, 997) * (1 - x["fer"]))))
fill(tb3, table3)
for row in tb3.rows:
    for c in row.cells:
        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

int_par = after(t3, P(27), "")
int_par.paragraph_format.space_before = Pt(5)
put(int_par,
    "A integridade degrada-se antes de a transferência falhar. Sete transferências terminaram com sucesso reportado e ficheiro alterado, porque “File "
    "received OK” só compara o número de bytes e o XOR da BCC2 não deteta duas inversões do mesmo bit na mesma trama. Em 8 transferências adicionais a "
    "BER = 1×10⁻⁴, fora das tabelas, 3 ficheiros tinham 2 bytes errados no mesmo fragmento, com o mesmo bit invertido. Este mecanismo prevê ficheiro "
    f"alterado com probabilidade {n(b[5e-5]['p_corrupt'], 2)} e {n(b[1e-4]['p_corrupt'], 2)} para BER de 5×10⁻⁵ e 1×10⁻⁴; observou-se 1 e 3 em 10.")

# BER = 2e-4 check: current code vs a test build without the 10-REJ limit (not part of the 196 runs)
check = list(csv.DictReader(open(os.path.join(HERE, "results", "ber_check.csv"))))
cb = [r for r in check if r["series"] == "base"]
cn = [r for r in check if r["series"] == "nocap"]
assert len(cb) == len(cn) == 12
ferc = lambda g: sum(int(r["rej_received"]) + int(r["timeouts"]) for r in g) / sum(int(r["i_sent"]) for r in g)
failb, failn = sum(r["status"] == "tx_failed" for r in cb), sum(r["status"] == "tx_failed" for r in cn)
intact = [8 * a.B / (9600 * float(r["t_data"])) for r in cn if r["status"] == "ok"]
altered, completed = sum(r["status"] == "integrity_fail" for r in cn), sum(r["t_data"] != "" for r in cn)
assert (failb, failn, len(intact), altered, completed) == (8, 1, 6, 5, 11)
after(int_par._p, P(27),
    f"Com BER = 2×10⁻⁴, S = {n(b[2e-4]['S'])} assenta numa só transferência, porque 6 das 10 desistiram ao décimo REJ, quase sem timeouts. Em 12 transferências "
    f"adicionais de cada versão, uma compilação de teste sem esse limite reduziu as falhas de {failb} para {failn}, com FER de {n(ferc(cb), 2)} e {n(ferc(cn), 3)}, e deu "
    f"S = {n(st.mean(intact))} ± {n(st.stdev(intact))} nas {len(intact)} intactas, valor mais fiável do que o da Tabela 3; {altered} de {completed} ficheiros concluídos "
    f"chegaram alterados, abaixo da previsão de {n(b[2e-4]['p_corrupt'], 2)}.")

put(P(33), "Os testes funcionais usaram C, Tprop e K de referência, e os ficheiros recebidos ficaram idênticos. (1) Transferência normal: "
    "14 tramas I, sem retransmissões, t = 11,74 s. (2) Corte de 5 s: 2 timeouts, 1 REJ e 3 retransmissões, t = 20,80 s. (3) Ausência de recetor: 4 envios de SET "
    "em 16,03 s, após os quais o emissor termina. (4) Interrupção de 10 s: 3 timeouts, 1 REJ e 4 retransmissões, t = 24,80 s. (5) Ruído com BER = 5×10⁻⁵: 8 REJ e "
    "8 retransmissões, t = 20,21 s. (6) Corte Rx → Tx de 5 s: 2 timeouts e 2 duplicados descartados e confirmados com RR, t = 19,74 s.")

put(P(41), f"A eficiência máxima medida é {n(ref['S'])}, limitada a 0,8 por 8N1 e reduzida pelos cabeçalhos, stuffing e confirmações. Tprop = 1 s reduz S para {n(T[1.0]['S'])}, K = 16 bytes para {n(K[16]['S'])} e FER = {n(b[1e-4]['fer'], 2)} para {n(b[1e-4]['S'])}; C só altera S "
    "em conjunto com Tprop, através de a. As fórmulas dos slides descrevem o efeito de FER e Tprop, mas sobrestimam S e ignoram o custo de L; o modelo completo reproduz as medições sem erros. "
    "Com K = 997, a eficiência cai para C ≤ 2400 bit/s, porque Tf excede o timeout, e a integridade falhou nos ensaios a partir de BER = 5×10⁻⁵, porque a BCC2 deixa passar erros que "
    "um CRC detetaria. A principal limitação experimental é a emulação, sem a variabilidade temporal de portas série reais.")

# Captions stay with their table
for par in (P(16), P(29), cap3):
    par.paragraph_format.keep_with_next = True
d.core_properties.author = "Francisco Poeira, Afonso Lima"
d.core_properties.title = "Eficiência do protocolo de ligação de dados"
d.core_properties.last_modified_by = "Francisco Poeira, Afonso Lima"

drop(10, 12, 13, 24, 25, 28, 32, 34, 35, 36, 37, 38, 39)
os.makedirs(os.path.dirname(DST), exist_ok=True)
d.save(DST)

# Page estimate from real font metrics: Word's wrapping can differ, so width gets a 3 % safety margin.
FONTS = "/System/Library/Fonts/Supplemental/"
reg = ImageFont.truetype(FONTS + "Times New Roman.ttf", 110)
bold = ImageFont.truetype(FONTS + "Times New Roman Bold.ttf", 110)
LINE = 12.65


def lines(text, width_pt, font=reg):
    out, cur = 1, 0.0
    sp = font.getlength(" ") / 10
    for w in text.split():
        wl = font.getlength(w) / 10
        if cur and cur + sp + wl > width_pt * 0.97:
            out, cur = out + 1, wl
        else:
            cur += (sp if cur else 0) + wl
    return out


r = docx.Document(DST)
page = (11 - 2 * 0.65) * 72
y, pg, words, log = 0.0, 1, 0, []


def place(h, label=""):
    """Advance by an unsplittable block; returns the wasted space when it moves to a new page."""
    global y, pg
    if y + h > page:
        log.append(f"  page {pg} ends with {page - y:.0f} pt free, before {label}")
        pg, y = pg + 1, 0.0
    y += h


q = docx.oxml.ns.qn
blocks = list(r.element.body.iterchildren())
for i, el in enumerate(blocks):
    tag = el.tag.split("}")[1]
    if tag == "p":
        p = Paragraph(el, r)
        name = p.style.name
        pf = p.paragraph_format
        spc = {"Heading 1": 4, "Title": 7}.get(name, 5)
        before = (8 if name == "Heading 1" else 0) + (pf.space_before.pt if pf.space_before else 0)
        if el.findall(".//" + q("w:drawing")):
            place(pic.height.pt + before + spc + LINE + 5, "Figura 1")  # kept with its caption
            y -= LINE + 5
            log.append(f"  Figura 1 on page {pg}")
        else:
            words += len(p.text.split())
            nl = lines(p.text, 504, bold if name in ("Heading 1", "Title", "Caption") else reg)
            if name in ("Heading 1", "Caption"):  # keep with next content
                place(nl * LINE + before + spc + LINE * 2, name)
                y -= LINE * 2
            else:
                y += before
                for _ in range(nl):
                    place(LINE, "text")
                y += spc
    elif tag == "tbl":
        tb = Table(el, r)
        grid = [int(g.get(q("w:w"))) for g in el.find(q("w:tblGrid"))]
        for ri, row in enumerate(tb.rows):
            h = max(lines(c.text, (w - 130) / 20, bold if ri == 0 else reg) for c, w in zip(row.cells, grid))
            place(h * LINE + 7.5, "table row")
            words += sum(len(c.text.split()) for c in row.cells)
print(f"words {words}; estimated {pg - 1 + y / page:.2f} pages")
print("\n".join(log))
