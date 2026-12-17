// Converte relatorio.md em relatorio.docx com formatacao controlada (A4, 11 pt, margens de 2 cm).
// Suporta o subconjunto de Markdown usado no relatorio: titulos #/##/###, paragrafos com
// **negrito**, *italico* e `codigo`, listas "- " e "1. ", tabelas, blocos ``` e imagens
// ![legenda](imagens/x.png){width=NN%}.
// Uso (a partir de Lab02/relatorio/, com o pacote npm "docx" instalado): node gerar_docx.js
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, WidthType,
  AlignmentType, BorderStyle, ShadingType, LevelFormat, Footer, PageNumber, HeadingLevel,
} = require("docx");

const AQUI = __dirname;
const md = fs.readFileSync(path.join(AQUI, "relatorio.md"), "utf8").split("\n");

// Pagina A4, margens de 2 cm: largura util 11906 - 2*1134 = 9638 DXA
const MARGEM = 1134;
const LARGURA = 11906 - 2 * MARGEM;
const FONTE = "Calibri";
const MONO = "Courier New"; // existe no Word, no LibreOffice (Liberation Mono) e no Google Docs
const COR_TITULO = "1F3864";
const COR_BORDA = "BFBFBF";

// ---------------------------------------------------------------- texto em linha
function inline(texto, base = {}) {
  const runs = [];
  let bold = false, italics = false, buf = "";
  const flush = () => {
    if (buf) runs.push(new TextRun({ text: buf, bold, italics, font: FONTE, ...base }));
    buf = "";
  };
  for (let i = 0; i < texto.length; i++) {
    const c = texto[i];
    if (c === "`") {
      const fim = texto.indexOf("`", i + 1);
      flush();
      runs.push(new TextRun({ text: texto.slice(i + 1, fim), bold, italics, font: MONO,
                              ...base, size: Math.round((base.size || 22) * 0.9) }));
      i = fim;
    } else if (c === "*" && texto[i + 1] === "*") {
      flush(); bold = !bold; i++;
    } else if (c === "*" && (italics || /\S/.test(texto[i + 1] || ""))) { // abre antes de texto, fecha sempre
      flush(); italics = !italics;
    } else buf += c;
  }
  flush();
  return runs;
}

// ---------------------------------------------------------------- blocos
const P = (texto, opts = {}) => new Paragraph({
  children: inline(texto, opts.run || {}),
  alignment: opts.alignment ?? AlignmentType.JUSTIFIED,
  spacing: { after: 100, line: 259, ...(opts.spacing || {}) },
  ...(opts.extra || {}),
});

function titulo(texto, nivel) {
  const cfg = {
    1: { size: 32, before: 0, after: 120, heading: HeadingLevel.TITLE, align: AlignmentType.CENTER },
    2: { size: 26, before: 220, after: 100, heading: HeadingLevel.HEADING_1 },
    3: { size: 23, before: 160, after: 80, heading: HeadingLevel.HEADING_2 },
  }[nivel];
  return new Paragraph({
    heading: cfg.heading,
    alignment: cfg.align ?? AlignmentType.LEFT,
    keepNext: true,
    spacing: { before: cfg.before, after: cfg.after },
    children: inline(texto, { size: cfg.size, bold: true, color: COR_TITULO }),
  });
}

function codigo(linhas) {
  const borda = { style: BorderStyle.SINGLE, size: 4, color: COR_BORDA, space: 4 };
  return linhas.map((l, i) => new Paragraph({
    shading: { type: ShadingType.CLEAR, fill: "F3F3F3", color: "auto" },
    border: { left: borda, right: borda, ...(i === 0 ? { top: borda } : {}),
              ...(i === linhas.length - 1 ? { bottom: borda } : {}) },
    spacing: { before: 0, after: i === linhas.length - 1 ? 140 : 0, line: 240 },
    keepLines: true,
    keepNext: i < linhas.length - 1,
    indent: { left: 60, right: 60 },
    children: [new TextRun({ text: l.length ? l : " ", font: MONO, size: 16 })],
  }));
}

function tabela(linhas) {
  const celulas = (l) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
  const cab = celulas(linhas[0]);
  const sep = celulas(linhas[1]).map((c) => Math.max(c.replace(/:/g, "").length, 3));
  const corpo = linhas.slice(2).map(celulas);
  // largura das colunas: tracos do separador se forem diferentes, senao o texto mais longo
  let pesos = sep;
  if (new Set(sep).size === 1) {
    pesos = cab.map((_, j) => Math.max(...[cab, ...corpo].map((r) => Math.min((r[j] || "").length, 45)), 6));
  }
  const total = pesos.reduce((a, b) => a + b, 0);
  const larguras = pesos.map((p) => Math.floor((LARGURA * p) / total));
  larguras[larguras.length - 1] += LARGURA - larguras.reduce((a, b) => a + b, 0);
  const borda = { style: BorderStyle.SINGLE, size: 4, color: COR_BORDA };
  const bordas = { top: borda, bottom: borda, left: borda, right: borda };
  const linha = (r, cabecalho) => new TableRow({
    tableHeader: cabecalho,
    cantSplit: true,
    children: r.map((texto, j) => new TableCell({
      width: { size: larguras[j], type: WidthType.DXA },
      borders: bordas,
      shading: cabecalho ? { type: ShadingType.CLEAR, fill: "DCE6F2", color: "auto" } : undefined,
      margins: { top: 40, bottom: 40, left: 80, right: 80 },
      children: [new Paragraph({
        spacing: { before: 0, after: 0 },
        children: inline(texto, { size: 19, ...(cabecalho ? { bold: true } : {}) }),
      })],
    })),
  });
  return [
    new Table({
      width: { size: LARGURA, type: WidthType.DXA },
      columnWidths: larguras,
      rows: [linha(cab, true), ...corpo.map((r) => linha(r, false))],
    }),
    new Paragraph({ spacing: { before: 0, after: 80 }, children: [] }),
  ];
}

function tamanhoPng(ficheiro) {
  const b = fs.readFileSync(ficheiro);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20), dados: b };
}

function imagem(linha) {
  const m = linha.match(/^!\[(.*)\]\((.*?)\)(\{width=(\d+)%\})?\s*$/);
  const [, legenda, ficheiro, , pct] = m;
  const { w, h, dados } = tamanhoPng(path.join(AQUI, ficheiro));
  const largura = (LARGURA / 15) * ((pct ? +pct : 100) / 100); // DXA -> pixels a 96 dpi
  return [
    new Paragraph({
      alignment: AlignmentType.CENTER,
      keepNext: true,
      spacing: { before: 60, after: 40 },
      children: [new ImageRun({ type: "png", data: dados,
                                transformation: { width: Math.round(largura), height: Math.round((largura * h) / w) } })],
    }),
    P(legenda, { alignment: AlignmentType.CENTER, run: { size: 18, italics: true, color: "404040" },
                 spacing: { after: 160 } }),
  ];
}

// ---------------------------------------------------------------- documento
const filhos = [];
let i = 0;
let paragrafo = [];
const fecharParagrafo = () => {
  if (paragrafo.length) {
    // um paragrafo que apresenta um bloco de codigo, tabela ou figura fica na mesma pagina
    let k = i;
    while (k < md.length && md[k].trim() === "") k++;
    const seguinte = md[k] || "";
    const junto = /^(```|\||!\[)/.test(seguinte);
    filhos.push(P(paragrafo.join(" "), { extra: { keepNext: junto } }));
  }
  paragrafo = [];
};

while (i < md.length) {
  const l = md[i];
  if (l.startsWith("```")) {
    fecharParagrafo();
    const bloco = [];
    for (i++; !md[i].startsWith("```"); i++) bloco.push(md[i]);
    filhos.push(...codigo(bloco));
    i++;
  } else if (/^#{1,3} /.test(l)) {
    fecharParagrafo();
    const nivel = l.match(/^#+/)[0].length;
    const texto = l.slice(nivel + 1);
    if (texto.startsWith("Anexo A")) filhos.push(new Paragraph({ pageBreakBefore: true, children: [] }));
    filhos.push(titulo(texto, nivel));
    i++;
  } else if (l.startsWith("|")) {
    fecharParagrafo();
    const bloco = [];
    for (; i < md.length && md[i].startsWith("|"); i++) bloco.push(md[i]);
    filhos.push(...tabela(bloco));
  } else if (l.startsWith("![")) {
    fecharParagrafo();
    filhos.push(...imagem(l));
    i++;
  } else if (/^- /.test(l) || /^\d+\. /.test(l)) {
    fecharParagrafo();
    const numerada = /^\d+\. /.test(l);
    filhos.push(new Paragraph({
      numbering: { reference: numerada ? "numeros" : "pontos", level: 0 },
      alignment: AlignmentType.JUSTIFIED,
      spacing: { after: 40, line: 259 },
      children: inline(l.replace(/^(- |\d+\. )/, "")),
    }));
    i++;
    // espaco depois da ultima entrada da lista
    if (!(md[i] || "").match(/^(- |\d+\. )/)) filhos[filhos.length - 1] = new Paragraph({
      numbering: { reference: numerada ? "numeros" : "pontos", level: 0 },
      alignment: AlignmentType.JUSTIFIED,
      spacing: { after: 120, line: 259 },
      children: inline(l.replace(/^(- |\d+\. )/, "")),
    });
  } else if (l.trim() === "") {
    fecharParagrafo();
    i++;
  } else {
    paragrafo.push(l.trim());
    i++;
  }
}
fecharParagrafo();

// as duas linhas logo a seguir ao titulo (cadeira, autores) ficam centradas
const idx = filhos.findIndex((f) => f === filhos[0]);
for (const k of [idx + 1, idx + 2]) {
  const texto = md.filter((x) => x.trim())[k];
  filhos[k] = P(texto, { alignment: AlignmentType.CENTER, spacing: { after: 60 } });
}

const doc = new Document({
  creator: "Francisco Poeira, Afonso Lima",
  title: "Lab 2 — Configuração de uma Rede de Computadores",
  styles: {
    default: { document: { run: { font: FONTE, size: 22 } } },
    paragraphStyles: [
      { id: "Title", name: "Title", basedOn: "Normal", run: { font: FONTE, size: 32, bold: true, color: COR_TITULO },
        paragraph: { spacing: { before: 0, after: 120 }, keepNext: true } },
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONTE, size: 26, bold: true, color: COR_TITULO },
        paragraph: { spacing: { before: 220, after: 100 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONTE, size: 23, bold: true, color: COR_TITULO },
        paragraph: { spacing: { before: 160, after: 80 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: {
    config: [
      { reference: "pontos", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
                                         style: { paragraph: { indent: { left: 360, hanging: 240 } } } }] },
      { reference: "numeros", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
                                          style: { paragraph: { indent: { left: 360, hanging: 300 } } } }] },
    ],
  },
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 },
                          margin: { top: MARGEM, bottom: MARGEM, left: MARGEM, right: MARGEM } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new TextRun({ children: [PageNumber.CURRENT], font: FONTE, size: 18, color: "595959" })] })] }) },
    children: filhos,
  }],
});

Packer.toBuffer(doc).then((b) => {
  fs.writeFileSync(path.join(AQUI, "relatorio.docx"), b);
  console.log("gerado relatorio.docx");
});
