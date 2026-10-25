// Layout helpers for the CASCADE paper: IEEE-style two-column A4, Times New Roman,
// native Word equations, in-order IEEE citations from a reference table.
const fs = require("fs");
const path = require("path");
const D = require("docx");
const {
  Paragraph, TextRun, AlignmentType, Table, TableRow, TableCell, WidthType, BorderStyle,
  ImageRun, TabStopType, Math: OMath, MathRun, VerticalAlign, ShadingType, HighlightColor,
} = D;

const FONT = "Times New Roman";
const PAGE = { w: 11906, h: 16838, top: 1080, bottom: 1300, side: 965 };
const TEXT_W = PAGE.w - 2 * PAGE.side;           // 9976 dxa
const GAP = 288;
const COL_W = (TEXT_W - GAP) / 2;                // 4844 dxa
const PX = (dxa) => Math.round(dxa / 1440 * 96); // dxa -> image px (96 dpi)

// ---------- citations (numbered in order of first use)
const REFS = require("./refs.js");
const order = [];
function cite(keys) {
  const nums = keys.split(",").map(k => k.trim()).map(k => {
    if (!REFS[k]) throw new Error("unknown ref " + k);
    if (!order.includes(k)) order.push(k);
    return order.indexOf(k) + 1;
  });
  return nums.map(n => `[${n}]`).join(", ");
}

// ---------- inline markup: **bold**, *italic*, [@key,key], ^sup^, ~sub~, {{placeholder}}
function runs(s, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*|\[@[^\]]+\]|\^[^^]+\^|~[^~]+~|\{\{[^}]+\}\})/g;
  let last = 0, m;
  const push = (text, o = {}) => text && out.push(new TextRun({ text, font: FONT, size: base.size || 20, ...base, ...o }));
  while ((m = re.exec(s))) {
    push(s.slice(last, m.index));
    const t = m[0];
    if (t.startsWith("**")) push(t.slice(2, -2), { bold: true });
    else if (t.startsWith("[@")) push(cite(t.slice(2, -1)));
    else if (t.startsWith("*")) push(t.slice(1, -1), { italics: true });
    else if (t.startsWith("^")) push(t.slice(1, -1), { superScript: true });
    else if (t.startsWith("~")) push(t.slice(1, -1), { subScript: true });
    else push(t.slice(2, -2), { highlight: "yellow" });
    last = m.index + t.length;
  }
  push(s.slice(last));
  return out;
}

const P = (s, o = {}) => new Paragraph({
  alignment: o.align || AlignmentType.JUSTIFIED,
  indent: o.noIndent ? undefined : { firstLine: 202 },
  spacing: { after: o.after || 0, before: o.before || 0, line: 238 },
  keepNext: o.keepNext, children: runs(s, o.run || {}),
});
const BUL = (s) => new Paragraph({
  alignment: AlignmentType.JUSTIFIED, indent: { left: 260, hanging: 180 }, spacing: { line: 238 },
  children: runs("• " + s),
});
let h1n = 0, h2n = 0;
const ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"];
function H1(t, numbered = true) {
  h2n = 0;
  const label = numbered ? `${ROMAN[h1n++]}. ${t}` : t;
  return new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 200, after: 90 }, keepNext: true,
    children: [new TextRun({ text: label, font: FONT, size: 20, smallCaps: true })] });
}
function H2(t) {
  const label = `${String.fromCharCode(65 + h2n++)}. ${t}`;
  return new Paragraph({ spacing: { before: 110, after: 50 }, keepNext: true,
    children: [new TextRun({ text: label, font: FONT, size: 20, italics: true })] });
}

// ---------- figures
let figN = 0;
function pngSize(file) {
  const b = fs.readFileSync(file);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20), data: b };
}
function figure(file, caption, wide = false, scale = 1) {
  const { w, h, data } = pngSize(path.join(__dirname, "figures", file));
  const width = Math.round(PX(wide ? TEXT_W : COL_W) * 0.98 * scale);
  const height = Math.round(width * h / w);
  figN++;
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 100, after: 40 }, keepNext: true,
      children: [new ImageRun({ type: "png", data, transformation: { width, height },
        altText: { title: `Fig. ${figN}`, description: caption, name: file } })] }),
    new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 140 },
      children: [new TextRun({ text: `Fig. ${figN}. `, font: FONT, size: 16 }), ...runs(caption, { size: 16 })] }),
  ];
}

// ---------- tables (IEEE look: caption above, top/bottom rules, header rule)
let tabN = 0;
function table(caption, widths, rows, o = {}) {
  tabN++;
  const total = widths.reduce((a, b) => a + b, 0);
  const rule = { style: BorderStyle.SINGLE, size: 6, color: "000000" };
  const none = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
  const thin = { style: BorderStyle.SINGLE, size: 2, color: "9a9a9a" };
  const fsz = o.size || 15;
  const t = new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: widths, alignment: AlignmentType.CENTER,
    rows: rows.map((r, i) => new TableRow({ tableHeader: i === 0, cantSplit: true, children: r.map((c, j) =>
      new TableCell({
        width: { size: widths[j], type: WidthType.DXA }, verticalAlign: VerticalAlign.CENTER,
        margins: { top: 25, bottom: 25, left: 55, right: 55 },
        shading: i === 0 ? { fill: "EFEFEF", type: ShadingType.CLEAR, color: "auto" }
          : (o.highlightRow && o.highlightRow(i) ? { fill: "EAF1FB", type: ShadingType.CLEAR, color: "auto" } : undefined),
        borders: {
          top: i === 0 ? rule : (i === 1 ? rule : (o.grid ? thin : none)),
          bottom: i === rows.length - 1 ? rule : none, left: none, right: none,
        },
        children: [new Paragraph({ keepNext: i < rows.length - 1, keepLines: true, alignment: (j === 0 || o.leftAll) ? AlignmentType.LEFT : AlignmentType.CENTER,
          children: runs(String(c), { size: fsz, bold: i === 0 }) })],
      })) })),
  });
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120 }, keepNext: true,
      children: [new TextRun({ text: `TABLE ${ROMAN[tabN - 1]}`, font: FONT, size: 16, smallCaps: false })] }),
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 60 }, keepNext: true,
      children: runs(caption, { size: 16 }) }),
    t,
    new Paragraph({ spacing: { after: 100 }, children: o.note ? runs(o.note, { size: 14 }) : [] }),
  ];
}

// ---------- equations (native Word math), numbered at the right margin of the column
let eqN = 0;
function eq(mathChildren, width = COL_W) {
  eqN++;
  return new Paragraph({
    tabStops: [{ type: TabStopType.CENTER, position: Math.round(width / 2) }, { type: TabStopType.RIGHT, position: width }],
    spacing: { before: 70, after: 70 }, keepLines: true,
    children: [new TextRun({ text: "\t", font: FONT, size: 20 }), new OMath({ children: mathChildren }),
      new TextRun({ text: `\t(${eqN})`, font: FONT, size: 20 })],
  });
}
const M = (t) => new MathRun(t);

// ---------- algorithm block
let algN = 0;
function algorithm(title, lines) {
  algN++;
  const rule = { style: BorderStyle.SINGLE, size: 6, color: "000000" };
  const none = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
  const head = new Paragraph({ spacing: { before: 20, after: 20 }, keepNext: true,
    children: [new TextRun({ text: `Algorithm ${algN}: `, font: FONT, size: 17, bold: true }), ...runs(title, { size: 17 })] });
  const body = lines.map((l, i) => {
    const ind = (l.match(/^ */)[0].length / 2) * 200;
    return new Paragraph({ indent: { left: ind + 230, hanging: 230 }, spacing: { line: 220 }, keepNext: i < lines.length - 1,
      children: [new TextRun({ text: `${i + 1}:`.padEnd(4, " "), font: FONT, size: 15, color: "555555" }),
        ...runs(l.trim(), { size: 16 })] });
  });
  return [new Table({
    width: { size: COL_W, type: WidthType.DXA }, columnWidths: [COL_W],
    rows: [
      new TableRow({ cantSplit: true, children: [new TableCell({ width: { size: COL_W, type: WidthType.DXA },
        borders: { top: rule, bottom: rule, left: none, right: none }, margins: { left: 40, right: 40 }, children: [head] })] }),
      new TableRow({ cantSplit: true, children: [new TableCell({ width: { size: COL_W, type: WidthType.DXA },
        borders: { top: none, bottom: rule, left: none, right: none }, margins: { left: 40, right: 40, top: 30, bottom: 40 }, children: body })] }),
    ],
  }), new Paragraph({ spacing: { after: 80 }, children: [] })];
}

function referenceList() {
  return order.map((k, i) => new Paragraph({
    alignment: AlignmentType.JUSTIFIED, indent: { left: 400, hanging: 400 }, spacing: { after: 30, line: 220 },
    tabStops: [{ type: TabStopType.LEFT, position: 400 }],
    children: [new TextRun({ text: `[${i + 1}]\t`, font: FONT, size: 16 }), ...runs(REFS[k], { size: 16 })],
  }));
}

module.exports = { D, FONT, PAGE, TEXT_W, COL_W, GAP, P, BUL, H1, H2, figure, table, eq, M, algorithm,
  referenceList, runs, cite, order, REFS };
