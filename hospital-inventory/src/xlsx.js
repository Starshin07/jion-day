/* 엑셀(.xlsx)과 CSV 파일 읽기/쓰기. 압축 처리는 fflate(MIT)를 쓴다. */
(function (root) {
  'use strict';
  const HM = root.HM;
  const MAX_FILE = 20 * 1024 * 1024, MAX_OPEN = 150 * 1024 * 1024;
  const MAX_ROW = 20000, MAX_COL = 200;
  const bad = msg => { const e = new Error(msg); e.friendly = true; return e; };

  /* ================= 읽기 ================= */
  HM.readTable = function (name, bytes) {
    if (!bytes.length) throw bad('빈 파일입니다.');
    if (bytes.length > MAX_FILE) throw bad('파일이 너무 큽니다. 20MB보다 작은 파일만 올릴 수 있습니다.');
    const b = bytes;
    if (b[0] === 0x50 && b[1] === 0x4B) return readXlsx(bytes);
    if (b[0] === 0xD0 && b[1] === 0xCF && b[2] === 0x11 && b[3] === 0xE0) {
      throw bad('옛날 엑셀 파일(.xls)이거나 암호가 걸린 파일입니다. 엑셀에서 연 다음 [다른 이름으로 저장]에서 "Excel 통합 문서(*.xlsx)"로 저장해 다시 올려 주세요.');
    }
    if (/\.(csv|txt|tsv)$/i.test(name)) return { sheets: [{ name: name, rows: parseCsv(decodeText(bytes)) }] };
    throw bad('엑셀(.xlsx)이나 CSV 파일이 아닙니다. 병원 문서 보안이 걸린 파일이면 보안을 해제한 뒤 올려 주세요.');
  };

  function decodeText(b) {
    if (b[0] === 0xEF && b[1] === 0xBB && b[2] === 0xBF) return new TextDecoder('utf-8').decode(b.subarray(3));
    if (b[0] === 0xFF && b[1] === 0xFE) return new TextDecoder('utf-16le').decode(b.subarray(2));
    if (b[0] === 0xFE && b[1] === 0xFF) return new TextDecoder('utf-16be').decode(b.subarray(2));
    try { return new TextDecoder('utf-8', { fatal: true }).decode(b); }
    catch (e) { return new TextDecoder('euc-kr').decode(b); }          // 한글 엑셀이 저장한 CSV
  }
  HM.decodeText = decodeText;

  function parseCsv(text) {
    if (text.indexOf('\u0000') >= 0) throw bad('CSV 파일이 아니거나 내용이 깨져 있습니다.');
    let head = '', q0 = false;                                            // 따옴표 밖의 첫 줄로 구분 기호를 고른다
    for (const ch of text) { if (ch === '"') q0 = !q0; else if (!q0) { if (ch === '\n' && head.trim()) break; head += ch; } }
    const sep = [',', '\t', ';'].map(s => [s, head.split(s).length]).sort((a, b) => b[1] - a[1])[0][0];
    const rows = []; let row = [], cell = '', q = false;
    const endCell = () => { row.push(cell === '' ? null : cell); cell = ''; };
    const endRow = () => { endCell(); rows.push(row); row = []; if (rows.length > MAX_ROW) throw bad('줄이 너무 많습니다. ' + MAX_ROW.toLocaleString() + '줄까지 올릴 수 있습니다.'); };
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) { if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += c; }
      else if (c === '"' && cell === '') q = true;
      else if (c === sep) endCell();
      else if (c === '\n') endRow();
      else if (c !== '\r') cell += c;
    }
    if (cell !== '' || row.length) endRow();
    return rows.map(r => r.map(unguard));
  }
  HM.parseCsv = parseCsv;

  const els = (node, name) => Array.prototype.filter.call(node.getElementsByTagName('*'), n => n.localName === name);
  const kid = (node, name) => Array.prototype.find.call(node.children, n => n.localName === name);
  function xml(u8) {
    const d = new DOMParser().parseFromString(new TextDecoder('utf-8').decode(u8), 'application/xml');
    if (d.getElementsByTagName('parsererror').length) throw bad('엑셀 파일 안쪽이 손상되었습니다. 엑셀에서 열어 다시 저장해 주세요.');
    return d;
  }
  /* 셀 안의 글자. 한자 읽기(rPh)는 뺀다 */
  function textOf(node) {
    let s = '';
    Array.prototype.forEach.call(node.children, n => {
      if (n.localName === 't') s += n.textContent; else if (n.localName === 'r') s += textOf(n);
    });
    return s.replace(/_x([0-9A-Fa-f]{4})_/g, (m, h) => String.fromCharCode(parseInt(h, 16)));
  }
  function isDateFormat(id, code) {
    if ((id >= 14 && id <= 17) || id === 22 || (id >= 27 && id <= 31) || id === 36 || (id >= 50 && id <= 54) || id === 57 || id === 58) return true;
    if (!code) return false;
    const c = code.split(';')[0].replace(/"[^"]*"|\\.|\[[^\]]*\]|_.|\*./g, '');
    return /[yd]/i.test(c) || (/m/i.test(c) && !/[hs]/i.test(c));
  }
  function colIndex(ref) {
    let n = 0;
    for (let i = 0; i < ref.length; i++) { const c = ref.charCodeAt(i) & 0xDF; if (c < 65 || c > 90) break; n = n * 26 + c - 64; }
    return n - 1;
  }

  function readXlsx(bytes) {
    let zip, open = 0;
    try {
      zip = root.fflate.unzipSync(bytes, { filter: f => {
        if (!/\.(xml|rels)$/i.test(f.name) || /(drawings|media|theme|charts|pivot)/i.test(f.name)) return false;
        open += f.originalSize; if (open > MAX_OPEN) throw bad('파일 내용이 너무 큽니다.');
        return true;
      } });
    } catch (e) { throw e.friendly ? e : bad('엑셀 파일이 손상되어 열 수 없습니다. 엑셀에서 열어 다시 저장해 주세요.'); }
    const files = {}; Object.keys(zip).forEach(k => { files[k.replace(/\\/g, '/').replace(/^\//, '').toLowerCase()] = zip[k]; });
    const wbPath = files['xl/workbook.xml'] ? 'xl/workbook.xml' : Object.keys(files).find(k => /workbook\d*\.xml$/.test(k));
    if (!wbPath) throw bad('엑셀 통합 문서(.xlsx)가 아닙니다.');
    const base = wbPath.slice(0, wbPath.lastIndexOf('/') + 1);
    const wb = xml(files[wbPath]);
    const relFile = files[base + '_rels/' + wbPath.slice(base.length) + '.rels'];
    const rels = {};
    if (relFile) els(xml(relFile), 'Relationship').forEach(r => {
      const t = r.getAttribute('Target');
      rels[r.getAttribute('Id')] = { path: (t[0] === '/' ? t.slice(1) : base + t).replace(/[^/]+\/\.\.\//g, '').toLowerCase(), type: r.getAttribute('Type') || '' };
    });
    const relOf = re => { const k = Object.keys(rels).find(i => re.test(rels[i].type)); return k && files[rels[k].path]; };
    const ssFile = relOf(/sharedStrings$/), stFile = relOf(/styles$/);
    const shared = ssFile ? els(xml(ssFile), 'si').map(textOf) : [];
    const dateStyle = [];
    if (stFile) {
      const st = xml(stFile), codes = {};
      els(st, 'numFmt').forEach(n => { codes[n.getAttribute('numFmtId')] = n.getAttribute('formatCode'); });
      const xfs = els(st, 'cellXfs')[0];
      if (xfs) Array.prototype.forEach.call(xfs.children, (x, i) => { const id = +x.getAttribute('numFmtId') || 0; dateStyle[i] = isDateFormat(id, codes[id]); });
    }
    const pr = els(wb, 'workbookPr')[0];
    const is1904 = !!pr && /^(1|true)$/.test(pr.getAttribute('date1904') || '');
    const sheets = [];
    els(wb, 'sheet').forEach(s => {
      const rid = Array.prototype.find.call(s.attributes, a => a.localName === 'id' && a.name !== 'sheetId');
      const rel = rid && rels[rid.value];
      if (!rel || !files[rel.path] || !/worksheet$/.test(rel.type)) return;
      if (/hidden/i.test(s.getAttribute('state') || '')) return;
      sheets.push({ name: s.getAttribute('name'), rows: readSheet(xml(files[rel.path]), shared, dateStyle, is1904) });
    });
    if (!sheets.length) throw bad('엑셀 파일에 읽을 수 있는 시트가 없습니다.');
    return { sheets: sheets };
  }

  function readSheet(doc, shared, dateStyle, is1904) {
    const rows = []; let next = 0;
    els(doc, 'row').forEach(r => {
      const at = r.getAttribute('r') ? +r.getAttribute('r') - 1 : next; next = at + 1;
      let col = 0; const out = [];
      Array.prototype.forEach.call(r.children, c => {
        if (c.localName !== 'c') return;
        const ref = c.getAttribute('r'); if (ref) col = colIndex(ref);
        const i = col++; if (i >= MAX_COL) return;
        const t = c.getAttribute('t') || 'n', vn = kid(c, 'v'), raw = vn ? vn.textContent : null;
        let v = null;
        if (t === 'inlineStr') { const is = kid(c, 'is'); v = is ? textOf(is) : null; }
        else if (raw == null || raw === '') v = null;
        else if (t === 's') v = shared[+raw];
        else if (t === 'str' || t === 'e') v = raw;
        else if (t === 'b') v = raw === '1' ? 'TRUE' : 'FALSE';
        else if (t === 'd') v = { date: raw.slice(0, 10) };
        else { const n = Number(raw); v = !isFinite(n) ? raw : dateStyle[+c.getAttribute('s') || 0] && n >= 1 && n < 2958466 ? { date: HM.serialToDate(n, is1904) } : HM.round(n); }
        if (typeof v === 'string') v = unguard(v);
        if (v != null && v !== '') out[i] = v;
      });
      if (out.length) {
        if (at >= MAX_ROW) throw bad('줄이 너무 많습니다. ' + MAX_ROW.toLocaleString() + '줄까지 올릴 수 있습니다.');
        rows[at] = out;
      }
    });
    return rows;
  }

  /* ================= 쓰기 =================
     table = {name, columns:[{title, w, type, req}], rows:[[...]], lists:{열번호:[..]}, plain} */
  const FORMULA = /^[=+\-@\t\r]/;                       // 엑셀이 수식으로 실행할 수 있는 글자는 막는다
  const guard = s => FORMULA.test(s) && isNaN(Number(s)) ? "'" + s : s;
  function unguard(s) { return typeof s === 'string' && s[0] === "'" && FORMULA.test(s.slice(1)) ? s.slice(1) : s; }

  HM.writeCsv = function (table) {
    const q = v => {
      if (v == null) return '';
      const s = typeof v === 'number' ? String(v) : guard(String(v));
      return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
    };
    const lines = [table.columns.map(c => q(c.title))].concat(table.rows.map(r => r.map(q))).map(r => r.join(','));
    const body = new TextEncoder().encode(lines.join('\r\n') + '\r\n');
    const out = new Uint8Array(body.length + 3);
    out.set([0xEF, 0xBB, 0xBF]); out.set(body, 3);       // UTF-8 BOM: 엑셀에서 한글이 깨지지 않게 한다
    return out;
  };

  const esc = s => String(s).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFE\uFFFF]/g, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const colName = i => { let s = ''; for (i++; i > 0; i = Math.floor((i - 1) / 26)) s = String.fromCharCode(65 + (i - 1) % 26) + s; return s; };
  const HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
  const NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main';
  const REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
  const ST = { head: 1, req: 2, date: 3, num: 4, wrap: 5 };

  HM.writeXlsx = function (tables) {
    const strings = [], index = new Map();
    const str = s => { s = String(s); if (!index.has(s)) { index.set(s, strings.length); strings.push(s); } return index.get(s); };
    const cell = (v, r, c, type, style) => {
      const ref = colName(c) + r;
      if (v == null || v === '') return '';
      if (typeof v === 'number') return '<c r="' + ref + '" s="' + (style || ST.num) + '"><v>' + v + '</v></c>';
      if (type === 'date' && HM.isDate(v)) return '<c r="' + ref + '" s="' + ST.date + '"><v>' + HM.dateToSerial(v) + '</v></c>';
      return '<c r="' + ref + '" t="s"' + (style ? ' s="' + style + '"' : '') + '><v>' + str(v) + '</v></c>';
    };
    const files = {}, enc = s => new TextEncoder().encode(HEAD + s);
    tables.forEach((t, i) => {
      const last = colName(t.columns.length - 1);
      const cols = t.columns.map((c, k) => '<col min="' + (k + 1) + '" max="' + (k + 1) + '" width="' + (c.w || 12) + '" customWidth="1"' + (c.type === 'date' ? ' style="' + ST.date + '"' : '') + '/>').join('');
      const head = '<row r="1" ht="24" customHeight="1">' + t.columns.map((c, k) => cell(c.title, 1, k, 'text', c.req ? ST.req : ST.head)).join('') + '</row>';
      const body = t.rows.map((r, k) => '<row r="' + (k + 2) + '">' + r.map((v, c) => cell(v, k + 2, c, t.columns[c].type, t.plain ? ST.wrap : 0)).join('') + '</row>').join('');
      const lists = Object.keys(t.lists || {});
      const dv = lists.length ? '<dataValidations count="' + lists.length + '">' + lists.map(k => {
        const ref = colName(+k) + '2:' + colName(+k) + '2000';
        return '<dataValidation type="list" allowBlank="1" showErrorMessage="1" errorTitle="고를 수 있는 값" error="목록에서 골라 주세요" sqref="' + ref + '"><formula1>"' + esc(t.lists[k].join(',')) + '"</formula1></dataValidation>';
      }).join('') + '</dataValidations>' : '';
      files['xl/worksheets/sheet' + (i + 1) + '.xml'] = enc('<worksheet xmlns="' + NS + '"><sheetViews><sheetView workbookViewId="0"' + (i ? '' : ' tabSelected="1"') + '><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="18"/><cols>' + cols + '</cols><sheetData>' + head + body + '</sheetData>' +
        (t.plain || !t.rows.length ? '' : '<autoFilter ref="A1:' + last + (t.rows.length + 1) + '"/>') + dv + '<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.3" footer="0.3"/><pageSetup paperSize="9" orientation="landscape"/></worksheet>');
    });
    const font = (x) => '<font>' + x + '<sz val="11"/><name val="맑은 고딕"/><family val="3"/><charset val="129"/></font>';
    const fill = c => '<fill><patternFill patternType="solid"><fgColor rgb="FF' + c + '"/><bgColor indexed="64"/></patternFill></fill>';
    const xf = (n, f, l, al) => '<xf numFmtId="' + n + '" fontId="' + f + '" fillId="' + l + '" borderId="0" xfId="0"' + (n ? ' applyNumberFormat="1"' : '') + (f ? ' applyFont="1"' : '') + (l ? ' applyFill="1"' : '') + (al ? ' applyAlignment="1">' + al + '</xf>' : '/>');
    const mid = '<alignment vertical="center"/>';
    files['xl/styles.xml'] = enc('<styleSheet xmlns="' + NS + '"><numFmts count="2"><numFmt numFmtId="164" formatCode="yyyy\\-mm\\-dd"/><numFmt numFmtId="165" formatCode="#,##0.###;\\-#,##0.###"/></numFmts><fonts count="2">' + font('') + '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="맑은 고딕"/><family val="3"/><charset val="129"/></font></fonts><fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>' + fill('16324F') + fill('1D5C9E') + '</fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="6">' +
      xf(0, 0, 0) + xf(0, 1, 2, mid) + xf(0, 1, 3, mid) + xf(164, 0, 0) + xf(3, 0, 0) + xf(0, 0, 0, '<alignment vertical="top" wrapText="1"/>') + '</cellXfs><cellStyles count="1"><cellStyle name="표준" xfId="0" builtinId="0"/></cellStyles></styleSheet>');
    files['xl/sharedStrings.xml'] = enc('<sst xmlns="' + NS + '" uniqueCount="' + strings.length + '">' + strings.map(s => '<si><t xml:space="preserve">' + esc(s) + '</t></si>').join('') + '</sst>');
    files['xl/workbook.xml'] = enc('<workbook xmlns="' + NS + '" xmlns:r="' + REL + '"><sheets>' + tables.map((t, i) => '<sheet name="' + esc(t.name) + '" sheetId="' + (i + 1) + '" r:id="rId' + (i + 1) + '"/>').join('') + '</sheets></workbook>');
    const RP = 'http://schemas.openxmlformats.org/package/2006/relationships';
    files['xl/_rels/workbook.xml.rels'] = enc('<Relationships xmlns="' + RP + '">' + tables.map((t, i) => '<Relationship Id="rId' + (i + 1) + '" Type="' + REL + '/worksheet" Target="worksheets/sheet' + (i + 1) + '.xml"/>').join('') +
      '<Relationship Id="rId' + (tables.length + 1) + '" Type="' + REL + '/styles" Target="styles.xml"/><Relationship Id="rId' + (tables.length + 2) + '" Type="' + REL + '/sharedStrings" Target="sharedStrings.xml"/></Relationships>');
    files['_rels/.rels'] = enc('<Relationships xmlns="' + RP + '"><Relationship Id="rId1" Type="' + REL + '/officeDocument" Target="xl/workbook.xml"/></Relationships>');
    const CT = 'application/vnd.openxmlformats-officedocument.spreadsheetml.';
    const ct = enc('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="' + CT + 'sheet.main+xml"/>' +
      tables.map((t, i) => '<Override PartName="/xl/worksheets/sheet' + (i + 1) + '.xml" ContentType="' + CT + 'worksheet+xml"/>').join('') +
      '<Override PartName="/xl/styles.xml" ContentType="' + CT + 'styles+xml"/><Override PartName="/xl/sharedStrings.xml" ContentType="' + CT + 'sharedStrings+xml"/></Types>');
    return root.fflate.zipSync(Object.assign({ '[Content_Types].xml': ct, '_rels/.rels': files['_rels/.rels'] }, files), { level: 6 });
  };
})(window);
