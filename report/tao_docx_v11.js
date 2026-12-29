const fs = require('fs'), path = require('path');
const D = require('docx');
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell,
  AlignmentType, HeadingLevel, WidthType, ShadingType, BorderStyle,
  TableOfContents, StyleLevel, Footer, PageNumber, LevelFormat, NumberFormat,
  PageBorderDisplay, PageBorderOffsetFrom
} = D;

const FONT = 'Times New Roman';
const ROOT = __dirname;
const HIN = path.join(ROOT, 'hinh_v5');
const TW = 9070;
const J = AlignmentType.JUSTIFIED, CT = AlignmentType.CENTER, L = AlignmentType.LEFT, R_AL = AlignmentType.RIGHT;

const ABBR = [
  ['AI', 'Trí tuệ nhân tạo (Artificial Intelligence)'],
  ['API', 'Giao diện lập trình ứng dụng (Application Programming Interface)'],
  ['APK', 'Tệp đóng gói cài đặt ứng dụng Android (Android Package Kit)'],
  ['CPU, NPU, DSP', 'Bộ xử lý trung tâm, bộ xử lý thần kinh chuyên dụng, bộ xử lý tín hiệu số'],
  ['FP32, FP16', 'Số thực dấu phẩy động 32 bit và 16 bit'],
  ['INT8', 'Số nguyên 8 bit dùng trong lượng tử hóa mô hình'],
  ['KIE', 'Trích xuất thông tin chính từ chứng từ (Key Information Extraction)'],
  ['KT1 – KT5', 'Năm kỹ thuật tối ưu suy luận được lựa chọn và triển khai trong báo cáo'],
  ['LLM', 'Mô hình ngôn ngữ lớn (Large Language Model)'],
  ['NNAPI', 'Giao diện tăng tốc mạng nơ-ron trên Android (Neural Networks API)'],
  ['OCR', 'Nhận dạng ký tự quang học (Optical Character Recognition)'],
  ['ONNX', 'Định dạng biểu diễn mạng nơ-ron mở (Open Neural Network Exchange)'],
  ['p50, p95', 'Trung vị (phân vị thứ 50) và phân vị thứ 95 của thời gian phản hồi'],
  ['Prompt', 'Câu lệnh chỉ dẫn hệ thống và ngữ cảnh gửi cho LLM'],
  ['PSS, VmRSS', 'Bộ nhớ thực tính theo tỷ lệ chia sẻ (Proportional Set Size) và tổng bộ nhớ thường trú (Resident Set Size)'],
  ['RAM', 'Bộ nhớ truy cập ngẫu nhiên (Random Access Memory)'],
  ['Token', 'Đơn vị văn bản nhỏ (từ hoặc mảnh từ) mà LLM dùng để xử lý và tính chi phí'],
  ['VAD', 'Phát hiện đoạn âm thanh có tiếng nói (Voice Activity Detection)'],
  ['WER', 'Tỷ lệ lỗi từ trong nhận dạng giọng nói (Word Error Rate)'],
];

function runs(text, opt = {}) {
  const out = [];
  const s = String(text);
  const re = /(\*\*[^*]+\*\*|\{\{[^}]*\}\}|`[^`]+`|\$[^$]+\$)/g;
  let last = 0, m;
  while ((m = re.exec(s))) {
    if (m.index > last) out.push(new TextRun({ text: s.slice(last, m.index), ...opt }));
    const t = m[0];
    if (t.startsWith('**')) {
      out.push(new TextRun({ ...opt, text: t.slice(2, -2), bold: true }));
    } else if (t.startsWith('`')) {
      out.push(new TextRun({ ...opt, text: t.slice(1, -1), font: 'Consolas', size: (opt.size || 26) - 4 }));
    } else if (t.startsWith('$')) {
      const mathTxt = t.slice(1, -1).replace(/-/g, '−');
      out.push(new TextRun({ ...opt, text: mathTxt, italics: true }));
    } else {
      out.push(new TextRun({ ...opt, text: t, highlight: 'yellow' }));
    }
    last = m.index + t.length;
  }
  if (last < s.length) out.push(new TextRun({ text: s.slice(last), ...opt }));
  return out;
}

const para = (t, o = {}) => new Paragraph({
  children: runs(t),
  alignment: J,
  indent: { firstLine: 567 },
  spacing: { after: 95, line: 292 },
  ...o,
});

const TABLE_WIDTHS = {
  '__ABBR__': [1850, 7220],
  'Bảng: Kết quả khảo sát AI trong ứng dụng Android': [1650, 3520, 3900],
  'Bảng: Ba tác vụ đại diện và dạng tải': [2050, 1550, 3370, 2100],
  'Bảng: So sánh các giải pháp hiện có': [1650, 2200, 2670, 2550],
  'Bảng: Kết quả sàng lọc các kỹ thuật': [3250, 1400, 4420],
  'Bảng: Khác biệt giữa hai phiên bản': [1900, 3470, 3700],
  'Bảng: Các phép đo chính': [2800, 1650, 3120, 1500],
  'Bảng: Đọc hóa đơn trên POCO C40 với ba kiểu số, 454 ảnh': [3870, 1730, 1730, 1740],
  'Bảng: Trợ lý trước và sau tối ưu, 100 câu trên Redmi Note 11': [4570, 2250, 2250],
  'Bảng: Tổng hợp mức cải thiện trên Redmi Note 11': [1350, 2920, 1600, 1600, 1600],
  'Bảng: Đánh đổi và điều kiện áp dụng của từng kỹ thuật': [950, 2820, 2750, 2550],
};

const lineBorder = { style: BorderStyle.SINGLE, size: 4, color: '808080' };
const borders = { top: lineBorder, bottom: lineBorder, left: lineBorder, right: lineBorder };

function mkTable(caption, head, dataRows, widthKey = null) {
  let widths = TABLE_WIDTHS[widthKey || caption];
  if (!widths || widths.length !== head.length) {
    const eq = Math.floor(TW / head.length);
    widths = head.map((_, i) => (i === head.length - 1 ? TW - eq * (head.length - 1) : eq));
  }
  const isShortCenter = (txt, colIdx) => {
    if (colIdx === 0) return false;
    const clean = txt.trim();
    return /^[-+−]?\d[\d.,/% a-zA-Z]*$/.test(clean) && clean.length <= 16;
  };
  const cell = (x, i, isHead, isLast) => new TableCell({
    width: { size: widths[i], type: WidthType.DXA },
    borders,
    verticalAlign: isHead ? 'center' : undefined,
    shading: isHead ? { type: ShadingType.CLEAR, fill: 'E7ECF4', color: 'auto' } : undefined,
    margins: { top: 42, bottom: 42, left: 85, right: 85 },
    children: [new Paragraph({
      keepNext: !isLast && dataRows.length <= 8,
      children: runs(x, { size: 22, bold: isHead || (widthKey === '__ABBR__' && i === 0) || undefined }),
      alignment: isHead || (widthKey !== '__ABBR__' && isShortCenter(x, i)) ? CT : L,
      spacing: { after: 0, line: 248 },
    })],
  });
  const rows = [new TableRow({ tableHeader: true, cantSplit: true, children: head.map((h, i) => cell(h, i, true, false)) })];
  dataRows.forEach((r, k) => rows.push(new TableRow({
    cantSplit: true,
    children: r.map((x, i) => cell(x, i, false, k === dataRows.length - 1)),
  })));
  const out = [];
  if (caption) out.push(new Paragraph({ style: 'BangCaption', children: runs(caption, { size: 24, italics: true }) }));
  out.push(new Table({ width: { size: TW, type: WidthType.DXA }, columnWidths: widths, rows }));
  out.push(new Paragraph({ children: [], spacing: { after: 0, line: 150 } }));
  return out;
}

function mkFig(imgSpec, caption) {
  let filePath = null;
  if (imgSpec.startsWith('![')) {
    const m = imgSpec.match(/\(([^)]+)\)/);
    if (m) filePath = path.join(ROOT, m[1]);
  } else if (imgSpec.includes('cần vẽ')) {
    const candidate = path.join(HIN, 'h1_4_chi_phi.png');
    if (fs.existsSync(candidate)) filePath = candidate;
  }

  if (filePath && fs.existsSync(filePath)) {
    const buf = fs.readFileSync(filePath);
    const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);
    const W = Math.round(5.90 * 96);
    return [
      new Paragraph({
        alignment: CT,
        keepNext: true,
        spacing: { before: 85, after: 0 },
        children: [new ImageRun({
          type: 'png',
          data: buf,
          transformation: { width: W, height: Math.round(W * h / w) },
          altText: { title: caption, description: caption, name: path.basename(filePath) },
        })],
      }),
      new Paragraph({ style: 'HinhCaption', children: runs(caption, { size: 24, italics: true }) }),
    ];
  }

  const dash = { style: BorderStyle.DASH_SMALL_GAP, size: 6, color: '888888' };
  const label = imgSpec.includes('nhóm chụp')
    ? '{{Chèn ảnh nhóm chụp: Trang theo dõi số đo của hai phiên bản khi chạy demo}}'
    : `{{Chèn hình: ${caption}}}`;
  return [
    new Table({
      width: { size: TW, type: WidthType.DXA },
      columnWidths: [TW],
      rows: [new TableRow({
        cantSplit: true,
        children: [new TableCell({
          width: { size: TW, type: WidthType.DXA },
          borders: { top: dash, bottom: dash, left: dash, right: dash },
          shading: { type: ShadingType.CLEAR, fill: 'FAFAFA', color: 'auto' },
          margins: { top: 340, bottom: 340, left: 200, right: 200 },
          children: [new Paragraph({
            alignment: CT,
            keepNext: true,
            spacing: { after: 0 },
            children: runs(label, { size: 23, italics: true }),
          })],
        })],
      })],
    }),
    new Paragraph({ style: 'HinhCaption', children: runs(caption, { size: 24, italics: true }) }),
  ];
}

function mkCode(cap, codeText) {
  const lines = codeText.split('\n');
  const b = { style: BorderStyle.SINGLE, size: 4, color: 'B0B0B0' };
  const n = { style: BorderStyle.NONE, size: 0, color: 'auto' };
  return [
    new Paragraph({ keepNext: true, spacing: { before: 70, after: 45 }, children: [new TextRun({ text: cap, bold: true, size: 24 })] }),
    new Table({
      width: { size: TW, type: WidthType.DXA },
      columnWidths: [TW],
      rows: [new TableRow({
        cantSplit: true,
        children: [new TableCell({
          width: { size: TW, type: WidthType.DXA },
          borders: { top: b, bottom: b, left: n, right: n },
          shading: { type: ShadingType.CLEAR, fill: 'F7F7F7', color: 'auto' },
          margins: { top: 65, bottom: 65, left: 120, right: 120 },
          children: lines.map(x => {
            const k = x.match(/^ */)[0].length;
            return new Paragraph({
              indent: { left: k * 100 + 200, hanging: 200 },
              spacing: { after: 0, line: 240 },
              children: [new TextRun({ text: x.trim(), font: 'Consolas', size: 19 })],
            });
          }),
        })],
      })],
    }),
    new Paragraph({ children: [], spacing: { after: 0, line: 150 } }),
  ];
}

// Parse BAO_CAO_V11.md
const md = fs.readFileSync(path.join(ROOT, 'BAO_CAO_V11.md'), 'utf8').replace(/\r\n/g, '\n');
const rawLines = md.split('\n');
const body = [];
let firstH1 = true;
let currentH1 = '';
let i = 0;

while (i < rawLines.length) {
  const line = rawLines[i].trim();
  if (!line) { i++; continue; }

  if (line.startsWith('# ')) {
    const title = line.slice(2).trim();
    currentH1 = title;
    body.push(new Paragraph({
      heading: HeadingLevel.HEADING_1,
      pageBreakBefore: !firstH1,
      children: [new TextRun(title)],
    }));
    firstH1 = false;
    i++;
    continue;
  }

  if (line.startsWith('## ')) {
    body.push(new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(line.slice(3).trim())] }));
    i++;
    continue;
  }

  if (line.startsWith('### ')) {
    body.push(new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(line.slice(4).trim())] }));
    i++;
    continue;
  }

  if (line.startsWith('Bảng:')) {
    const caption = line;
    i++;
    while (i < rawLines.length && !rawLines[i].trim()) i++;
    const tLines = [];
    while (i < rawLines.length && rawLines[i].trim().startsWith('|')) {
      tLines.push(rawLines[i].trim());
      i++;
    }
    const parseRow = r => r.replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim());
    const head = parseRow(tLines[0]);
    const dataRows = tLines.slice(2).map(parseRow);
    body.push(...mkTable(caption, head, dataRows));
    continue;
  }

  if (line.startsWith('![') || line.startsWith('[HÌNH:')) {
    const imgSpec = line;
    i++;
    while (i < rawLines.length && !rawLines[i].trim()) i++;
    let caption = 'Hình minh họa';
    if (i < rawLines.length && rawLines[i].trim().startsWith('Hình:')) {
      caption = rawLines[i].trim();
      i++;
    }
    body.push(...mkFig(imgSpec, caption));
    continue;
  }

  if (line.startsWith('Thuật toán:')) {
    const cap = line;
    i++;
    while (i < rawLines.length && !rawLines[i].trim()) i++;
    const codeLines = [];
    if (i < rawLines.length && rawLines[i].trim().startsWith('```')) {
      i++;
      while (i < rawLines.length && !rawLines[i].trim().startsWith('```')) {
        codeLines.push(rawLines[i]);
        i++;
      }
      if (i < rawLines.length) i++;
    }
    body.push(...mkCode(cap, codeLines.join('\n')));
    continue;
  }

  if (line.startsWith('- ')) {
    const itemText = line.slice(2).trim();
    if (currentH1.toUpperCase().includes('TÀI LIỆU THAM KHẢO')) {
      body.push(new Paragraph({
        numbering: { reference: 'bulRef', level: 0 },
        children: runs(itemText, { size: 24 }),
        alignment: J,
        spacing: { after: 55, line: 268 },
      }));
    } else {
      body.push(new Paragraph({
        numbering: { reference: 'bul', level: 0 },
        children: runs(itemText),
        alignment: J,
        spacing: { after: 60, line: 292 },
      }));
    }
    i++;
    continue;
  }

  if (/^\d+\.\s+/.test(line)) {
    body.push(new Paragraph({
      children: runs(line),
      alignment: J,
      indent: { left: 420, hanging: 280 },
      spacing: { after: 60, line: 288 },
    }));
    i++;
    continue;
  }

  if (line === 'Nhóm sinh viên thực hiện') {
    body.push(new Paragraph({
      alignment: R_AL,
      indent: { right: 360 },
      spacing: { before: 200, after: 80 },
      children: [new TextRun({ text: line, bold: true, italics: true, size: 26 })],
    }));
    i++;
    continue;
  }

  body.push(para(line));
  i++;
}

// Cover page
const cv = (t, o = {}) => new Paragraph({
  alignment: o.al || CT,
  indent: o.left ? { left: o.left } : undefined,
  spacing: { before: o.before || 0, after: o.after ?? 120, line: o.line },
  children: Array.isArray(t) ? t : [new TextRun({ text: t, bold: o.b, size: o.size || 28 })],
});
const logo = fs.readFileSync(path.join(HIN, 'logo_kma.png'));
const sv = 3889;
const cover = [
  cv('HỌC VIỆN KỸ THUẬT MẬT MÃ', { before: 200, after: 0 }),
  cv('KHOA CÔNG NGHỆ THÔNG TIN', { b: true, size: 32, after: 700 }),
  new Paragraph({
    alignment: CT,
    spacing: { after: 640 },
    children: [new ImageRun({
      type: 'png',
      data: logo,
      transformation: { width: 189, height: 200 },
      altText: { title: 'Logo', description: 'Logo Học viện Kỹ thuật Mật mã', name: 'logo' },
    })],
  }),
  cv('BÁO CÁO MÔN HỌC', { size: 44, after: 240 }),
  cv('TỐI ƯU PHẦN MỀM DI ĐỘNG', { b: true, size: 44, after: 280 }),
  cv('Đề tài:', { b: true, size: 32, al: L, after: 140 }),
  cv([
    new TextRun({ text: 'NGHIÊN CỨU CÁC PHƯƠNG PHÁP TỐI ƯU SUY LUẬN AI', bold: true, size: 32 }),
    new TextRun({ text: 'TRÊN THIẾT BỊ DI ĐỘNG', bold: true, size: 32, break: 1 }),
  ], { after: 680, line: 360 }),
  cv([new TextRun({ text: 'Sinh viên thực hiện: ', bold: true, size: 28 }), new TextRun({ text: 'Châu Tùng Dương - CT070117', size: 28 })], { al: L, left: 1440 }),
  cv('Võ Hồng An - CT070301', { al: L, left: sv }),
  cv('Vũ Quốc Huy - CT070131', { al: L, left: sv }),
  cv('Dương Thế Duy - CT070213', { al: L, left: sv }),
  cv('Nhóm 12', { al: L, left: sv, b: true, after: 380 }),
  cv([new TextRun({ text: 'Giảng viên hướng dẫn: ', bold: true, size: 28 }), new TextRun({ text: 'ThS. Lê Bá Cường', size: 28 })], { al: L, left: 1440, after: 760 }),
  cv('Hà Nội, 2026', { b: true, before: 300, after: 0 }),
];

const ft = (t, br = true) => new Paragraph({
  alignment: CT,
  pageBreakBefore: br,
  spacing: { before: br ? 0 : 280, after: 160 },
  children: [new TextRun({ text: t, bold: true, size: 32 })],
});
const front = [
  ft('MỤC LỤC', false),
  new TableOfContents('Mục lục', { hyperlink: true, headingStyleRange: '1-2' }),
  ft('DANH MỤC HÌNH', true),
  new TableOfContents('Danh mục hình', { hyperlink: true, stylesWithLevels: [new StyleLevel('HinhCaption', 1)] }),
  ft('DANH MỤC BẢNG', false),
  new TableOfContents('Danh mục bảng', { hyperlink: true, stylesWithLevels: [new StyleLevel('BangCaption', 1)] }),
  ft('DANH MỤC TỪ VIẾT TẮT VÀ THUẬT NGỮ', true),
  ...mkTable(null, ['Từ viết tắt', 'Diễn giải'], ABBR, '__ABBR__'),
];

const foot = () => ({
  default: new Footer({
    children: [new Paragraph({ alignment: CT, children: [new TextRun({ children: [PageNumber.CURRENT], size: 24 })] })],
  }),
});
const size = { width: 11906, height: 16838 };
const margin = { top: 1134, bottom: 1134, left: 1701, right: 1134 };
const bd = { style: BorderStyle.DOUBLE, size: 12, space: 24, color: '000000' };
const hs = (id, name, sz, extra, pr) => ({
  id, name, basedOn: 'Normal', next: 'Normal', quickFormat: true,
  run: { font: FONT, size: sz, bold: true, color: '000000', ...extra },
  paragraph: pr,
});
const cap = (id, name, sp, kn) => ({
  id, name, basedOn: 'Normal', next: 'Normal', quickFormat: true,
  run: { font: FONT, size: 24, italics: true },
  paragraph: { alignment: CT, spacing: sp, keepNext: kn },
});
const tocS = (n, b, left) => ({
  id: 'TOC' + n, name: 'toc ' + n, basedOn: 'Normal',
  run: { font: FONT, size: 25, bold: b },
  paragraph: { indent: { left }, spacing: { after: 10, line: 248 }, tabStops: [{ type: 'right', position: TW, leader: 'dot' }] },
});

const doc = new Document({
  creator: 'Nhóm 12',
  title: 'Nghiên cứu các phương pháp tối ưu suy luận AI trên thiết bị di động',
  styles: {
    default: { document: { run: { font: FONT, size: 26 } } },
    paragraphStyles: [
      hs('Heading1', 'Heading 1', 32, {}, { alignment: CT, spacing: { before: 0, after: 180 }, keepNext: true, outlineLevel: 0 }),
      hs('Heading2', 'Heading 2', 28, {}, { spacing: { before: 180, after: 90 }, keepNext: true, outlineLevel: 1 }),
      hs('Heading3', 'Heading 3', 26, {}, { spacing: { before: 130, after: 70 }, keepNext: true, outlineLevel: 2 }),
      cap('HinhCaption', 'HinhCaption', { before: 55, after: 140 }, false),
      cap('BangCaption', 'BangCaption', { before: 110, after: 75 }, true),
      tocS(1, false, 0),
      tocS(2, false, 280),
    ],
  },
  numbering: {
    config: [
      { reference: 'bul', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•', alignment: L, style: { paragraph: { indent: { left: 720, hanging: 300 } } } }] },
      { reference: 'bulRef', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•', alignment: L, style: { paragraph: { indent: { left: 480, hanging: 240 } } } }] },
    ],
  },
  sections: [
    {
      properties: {
        page: {
          size,
          margin: { ...margin, left: 1417 },
          borders: {
            pageBorders: { display: PageBorderDisplay.ALL_PAGES, offsetFrom: PageBorderOffsetFrom.PAGE },
            pageBorderTop: bd, pageBorderBottom: bd, pageBorderLeft: bd, pageBorderRight: bd,
          },
        },
      },
      children: cover,
    },
    {
      properties: { page: { size, margin, pageNumbers: { start: 1, formatType: NumberFormat.LOWER_ROMAN } } },
      footers: foot(),
      children: front,
    },
    {
      properties: { page: { size, margin, pageNumbers: { start: 1, formatType: NumberFormat.DECIMAL } } },
      footers: foot(),
      children: body,
    },
  ],
});

const outPath = path.join(ROOT, 'BaoCao_ToiUuAI_Finmi_Nhom12_v11.docx');
Packer.toBuffer(doc).then(b => {
  fs.writeFileSync(outPath, b);
  console.log('Created:', outPath, 'bytes:', b.length);
});
