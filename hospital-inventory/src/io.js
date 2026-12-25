/* 엑셀 양식, 올린 파일 검사, 내려받을 표 만들기 */
(function (root) {
  'use strict';
  const HM = root.HM;

  /* ---------- 칸 정의. alias는 병원에서 흔히 쓰는 다른 제목 ---------- */
  const F = (key, title, w, more) => Object.assign({ key: key, title: title, w: w, alias: [], help: '', ex: ['', ''] }, more);
  const ITEM = [
    F('kind', '구분', 11, { alias: ['종류', '품목구분', '대분류'], help: '의료용품 또는 비품. 비우면 의료용품으로 넣습니다', ex: ['의료용품', '의료용품'] }),
    F('category', '분류', 13, { alias: ['카테고리', '중분류', '품목분류', '분류명'], help: '응급물품, 소독물품, 보호구처럼 자유롭게 적습니다', ex: ['응급물품', '소독물품'] }),
    F('name', '품목명', 28, { req: true, alias: ['품명', '물품명', '제품명', '품목', '물품', '자재명', '상품명', '명칭', '재료명', '품목이름', '물품이름', '의료용품명', '비품명'], help: '이 이름으로 이미 등록된 품목인지 찾습니다. 크기가 다르면 이름에 함께 적어 주세요', ex: ['기관내관 7.0mm', '드레싱 세트'] }),
    F('spec', '규격', 12, { importOnly: true, alias: ['사양', '사이즈', '크기', '용량', '모델', '모델명', '품목규격'], help: '있으면 품목명 뒤에 붙입니다' }),
    F('unit', '단위', 8, { alias: ['단위명', '포장단위', '규격단위'], help: '개, 박스, 세트처럼 적습니다. 비우면 개로 넣습니다', ex: ['개', '세트'] }),
    F('qty', '현재재고', 11, { req: true, type: 'num', alias: ['재고', '재고량', '재고수량', '현재고', '현재수량', '현재재고량', '현재고량', '수량', '잔량', '보유수량', '보유량', '남은수량', '실재고'], help: '지금 보관 중인 수량. 소독물품은 소독실에 가 있는 것을 빼고 적습니다', ex: [2, 5] }),
    F('safety', '안전재고', 11, { type: 'num', alias: ['적정재고', '최소재고', '안전재고량', '최소수량', '최소보유량', '기준재고', '적정수량', '안전수량'], help: '이 수량 이하가 되면 청구 필요로 표시합니다', ex: [4, 2] }),
    F('expiry', '유효기간', 13, { type: 'date', alias: ['유효기한', '유통기한', '사용기한', '유효일', '유효일자', '유효날짜', '만료일', '만료일자', '유효기간만료일', '유효기간일자', 'exp', 'expdate', 'expiry'], help: '포장에 적힌 날짜. 같은 품목이라도 유효기간이 다르면 줄을 나눠 적습니다', ex: ['2027-03-15', '2027-01-20'] }),
    F('receivedAt', '입고일', 13, { type: 'date', alias: ['입고일자', '입고날짜', '최근입고일', '구입일', '구매일', '입고'], help: '가장 최근에 들어온 날짜', ex: ['2026-11-02', ''] }),
    F('periodDays', '사용기간(일)', 13, { type: 'num', alias: ['사용기간', '사용일수', '소모기간', '사용주기', '사용기간일수'], help: '한 번 들어오면 며칠 쓰는지. 입고일에 더해 청구 예정일을 구합니다', ex: ['', ''] }),
    F('perCase', '1건당 소모량', 13, { type: 'num', alias: ['1건당소모량', '건당소모량', '건당사용량', '1회사용량', '1회소모량', '1건당사용량'], help: '처방이나 검사 1건에 쓰는 수량', ex: ['', ''] }),
    F('manage', '관리방법', 16, { alias: ['관리구분', '재사용여부', '재사용'], help: '소모품 또는 소독 후 재사용. 비우면 소모품으로 넣습니다', ex: ['소모품', '소독 후 재사용'] }),
    F('sterileDays', '소독 유효일수', 14, { type: 'num', alias: ['소독유효기간', '멸균유효기간', '멸균유효일수', '소독유효일'], help: '소독한 날부터 며칠 동안 쓸 수 있는지. 소독물품만 적습니다', ex: ['', 30] }),
    F('used', '사용 후 대기', 13, { type: 'num', alias: ['사용대기', '소독대기', '사용후'], help: '사용했지만 아직 소독으로 내리지 않은 수량. 소독물품만 적습니다', ex: ['', 0] }),
    F('cssd', '소독 중', 10, { type: 'num', alias: ['소독', '소독중수량', '멸균중', '소독실', '소독내림'], help: '소독으로 내려 보낸 수량. 소독물품만 적습니다', ex: ['', 3] }),
    F('location', '보관 위치', 14, { alias: ['위치', '보관장소', '보관처', '장소', '보관', '비치장소', '비치위치'], help: '응급카트, 처치실처럼 적습니다', ex: ['응급카트', '처치실'] }),
    F('note', '비고', 22, { alias: ['메모', '참고', '참고사항', '특이사항'], help: '', ex: ['', ''] })
  ];
  const PART = [
    F('equipment', '장비명', 22, { req: true, alias: ['장비', '기기명', '의료기기', '의료기기명', '기기', '장비이름', '기계명'], help: '소모품이 들어가는 의료기기 이름', ex: ['세극등 현미경', '세극등 현미경'] }),
    F('name', '소모품명', 22, { req: true, alias: ['소모품', '부품명', '부품', '교체품목', '교체부품', '교체소모품', '품목명', '품명'], help: '램프, 센서, 필터처럼 갈아 끼우는 물품', ex: ['할로겐 램프', '할로겐 램프'] }),
    F('date', '교체일', 13, { req: true, type: 'date', alias: ['교체일자', '교체날짜', '최근교체일', '교환일', '교환일자', '날짜', '일자'], help: '교체한 날짜. 여러 번 교체했으면 한 번에 한 줄씩 적습니다', ex: ['2026-01-04', '2026-07-03'] }),
    F('defaultCycle', '기본 권장 주기(일)', 18, { type: 'num', alias: ['권장주기', '기본주기', '교체주기', '권장교체주기', '기본권장주기', '주기'], help: '며칠마다 바꾸는 것이 좋은지. 비우면 180일로 넣습니다', ex: [180, 180] }),
    F('location', '설치 위치', 14, { alias: ['위치', '설치장소', '장소', '설치'], help: '1진료실, 검사실처럼 적습니다', ex: ['1진료실', '1진료실'] }),
    F('by', '담당자', 12, { alias: ['교체자', '작업자', '담당'], help: '', ex: ['', ''] }),
    F('memo', '비고', 22, { alias: ['메모', '참고', '특이사항'], help: '', ex: ['', ''] })
  ];
  HM.FIELDS = { item: ITEM, part: PART };
  HM.IMPORT_NAME = { item: '재고 품목', part: '장비 소모품 교체 이력' };

  /* ---------- 제목 줄 찾기와 칸 맞추기 ---------- */
  const norm = v => typeof v === 'string' || typeof v === 'number' ? HM.key(v).replace(/[*()[\]{}·_\-/:.]/g, '') : '';
  const normBase = v => typeof v === 'string' ? norm(v.normalize('NFKC').replace(/\(.*?\)|\[.*?\]/g, '')) : norm(v);
  function matchHeader(row, fields) {
    const map = {}, taken = new Set();
    [norm, normBase].forEach(fn => fields.forEach(f => {
      if (map[f.key] != null) return;
      const names = [f.title].concat(f.alias).map(norm);
      for (const nm of names) {
        for (let c = 0; c < row.length; c++) {
          if (!taken.has(c) && row[c] != null && fn(row[c]) === nm) { map[f.key] = c; taken.add(c); return; }
        }
      }
    }));
    return map;
  }
  const isBlank = r => !r || !r.some(v => v != null && String(v.date || v).trim() !== '');
  HM.detect = function (rows, kind) {
    const fields = HM.FIELDS[kind], req = fields.filter(f => f.req);
    let best = null, first = -1;
    for (let r = 0; r < Math.min(rows.length, 40); r++) {
      if (isBlank(rows[r])) continue;
      if (first < 0) first = r;
      const map = matchHeader(rows[r], fields), n = Object.keys(map).length, q = req.filter(f => map[f.key] != null).length;
      const score = q * 10 + n;
      if (n >= 2 && (!best || score > best.score)) best = { header: r, map: map, score: score, complete: q === req.length };
    }
    return best || { header: Math.max(first, 0), map: {}, score: 0, complete: false };
  };
  /* 파일 전체에서 가장 알맞은 시트와 종류(재고/교체 이력)를 고른다 */
  HM.guess = function (book) {
    let best = null;
    book.sheets.forEach((s, i) => ['part', 'item'].forEach(kind => {
      const d = HM.detect(s.rows, kind), score = (d.complete ? 1000 : 0) + (kind === 'part' && d.complete ? 5 : 0) + d.score;
      if (!best || score > best.score) best = { sheet: i, kind: d.score ? kind : 'item', score: score, det: d };
    }));
    return best;
  };

  /* ---------- 한 줄 읽기 ---------- */
  const text = v => v == null ? '' : typeof v === 'object' ? v.date : String(v).replace(/\s+/g, ' ').trim();
  function readRow(row, map, fields) {
    const out = { val: {}, has: {}, err: [], warn: [] };
    fields.forEach(f => {
      const c = map[f.key]; if (c == null) return;
      const raw = row[c]; if (raw == null || text(raw) === '') return;
      if (f.type === 'date') {
        const d = HM.parseDate(raw, f.key === 'expiry');
        if (d.error) out.err.push(f.title + ' ' + d.error); else if (d.date) { out.val[f.key] = d.date; out.has[f.key] = true; if (d.note) out.warn.push(f.title + ': ' + d.note); }
      } else if (f.type === 'num') {
        const q = HM.parseQty(raw);
        if (q.error) out.err.push(f.title + ' ' + q.error);
        else if (q.n != null) {
          if (q.n < 0) out.err.push(f.title + '에 0보다 작은 숫자가 있습니다');
          else { out.val[f.key] = q.n; out.has[f.key] = true; if (f.key === 'qty' && q.unit) out.qtyUnit = q.unit; }
        }
      } else { const limit = f.key === 'note' || f.key === 'memo' ? 300 : 100, t = text(raw); out.val[f.key] = t.slice(0, limit); out.has[f.key] = true; if (t.length > limit) out.warn.push(f.title + ' 칸의 글이 길어 ' + limit + '자까지만 넣습니다'); }
    });
    const v = out.val;
    if (v.name && v.spec && HM.key(v.name).indexOf(HM.key(v.spec)) < 0) v.name = v.name + ' ' + v.spec;
    return out;
  }

  /* ---------- 재고 파일 검사 -> 등록 계획 ---------- */
  function planItems(rows, header, map, state, today) {
    const lines = [], groups = new Map();
    for (let i = header + 1; i < rows.length; i++) {
      if (isBlank(rows[i])) continue;
      const r = readRow(rows[i], map, ITEM), ln = { row: i + 1, name: r.val.name || '', status: '', msgs: [], r: r, old: null };
      lines.push(ln);
      if (!r.has.name) r.err.unshift('품목명이 비어 있습니다');
      if (!r.has.qty && !r.err.some(e => e.indexOf('현재재고') === 0)) r.err.push('현재재고가 비어 있습니다');
      if (r.has.name) { const k = HM.key(r.val.name); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(ln); }
    }
    const byKey = new Map(state.items.map(i => [HM.key(i.name), i])), changes = [];
    groups.forEach((g, k) => {
      const old = byKey.get(k) || null, seen = new Map();
      const pick = f => { const l = g.find(x => x.r.has[f]); return l ? l.r.val[f] : undefined; };
      const head = g[0].r;
      const manageText = pick('manage'), kindText = pick('kind');
      let manage = old ? old.manage : 'consume';
      if (manageText != null) manage = /소독|멸균|재사용/.test(manageText) && !/불가|안\s*함|일회용/.test(manageText) || /^(예|o|y|yes|true)$/i.test(manageText) ? 'sterile' : 'consume';
      else if (!old && (pick('sterileDays') || pick('cssd') || pick('used'))) { manage = 'sterile'; head.warn.push('소독 칸에 값이 있어 소독 후 재사용 물품으로 넣습니다'); }
      let kind = old ? old.kind : 'medical';
      if (kindText != null) {
        if (/비품|사무|일반/.test(kindText)) kind = 'supply';
        else { kind = 'medical'; if (!/의료|의약/.test(kindText)) head.warn.push('구분 "' + kindText + '"을 의료용품으로 넣습니다'); }
      }
      if (manage === 'sterile') g.forEach(l => ['qty', 'used', 'cssd'].forEach(f => { if (l.r.has[f] && !Number.isInteger(l.r.val[f])) l.r.err.push('소독물품 수량은 소수로 적을 수 없습니다'); }));
      /* 중복 줄: 이름과 유효기간이 모두 같은 줄 */
      g.forEach(l => {
        if (l.r.err.length) return;
        const e = l.r.val.expiry || '', prev = seen.get(e);
        if (!prev) { seen.set(e, l); return; }
        if (prev.r.val.qty === l.r.val.qty) { l.dup = true; l.msgs.push(prev.row + '행과 똑같은 줄이라 한 번만 넣습니다'); }
        else l.r.err.push(prev.row + '행과 품목명·유효기간이 같은데 수량이 다릅니다. 한 줄로 합쳐 주세요');
      });
      const wrong = g.filter(l => l.r.err.length);
      g.forEach(l => { l.old = old; l.msgs = l.r.err.concat(l.msgs, l.r.warn); if (l.r.err.length) l.status = 'error'; });
      if (wrong.length) {
        g.forEach(l => { if (l.status !== 'error') { l.status = 'error'; l.msgs.unshift('같은 품목의 ' + wrong.map(w => w.row).join(', ') + '행에 오류가 있어 함께 뺐습니다'); } });
        return;
      }
      const good = g.filter(l => !l.dup);
      let lots = good.reduce((a, l) => l.r.val.qty ? HM.addLot(a, l.r.val.qty, l.r.val.expiry) : a, []);
      const total = HM.sumLots(lots);
      if (old && old.lots.some(l => l.expiry) && !good.some(l => l.r.has.expiry)) {   // 파일에 유효기간이 없으면 기존 유효기간을 지킨다
        const now = HM.sumLots(old.lots);
        if (total <= now) lots = HM.takeLots(old.lots, HM.round(now - total));
        else lots = HM.addLot(old.lots, HM.round(total - now), null);
        head.warn.push(total > now ? '늘어난 ' + HM.fmt(total - now) + '은 유효기간 없이 넣습니다' : '유효기간은 기존 값을 그대로 둡니다');
        g[0].msgs = g[0].msgs.concat(head.warn.slice(-1));
      }
      const keep = (f, blank) => { const v = pick(f); return v !== undefined ? v : old ? old[f] : blank; };
      const unitCell = pick('unit'), qtyUnit = (good.find(l => l.r.qtyUnit) || { r: {} }).r.qtyUnit;
      const next = {
        id: old ? old.id : HM.uid('i'), kind: kind, category: keep('category', '') || (old ? old.category : manage === 'sterile' ? '소독물품' : '기타'), name: old ? old.name : pick('name'),
        unit: unitCell || (old ? old.unit : qtyUnit || '개'), manage: manage, lots: lots,
        used: manage === 'sterile' ? keep('used', 0) || 0 : 0, cssd: manage === 'sterile' ? keep('cssd', 0) || 0 : 0,
        sterileDays: manage === 'sterile' ? keep('sterileDays', null) : null, safety: keep('safety', 0) || 0,
        receivedAt: keep('receivedAt', null), periodDays: keep('periodDays', null) || null, perCase: keep('perCase', null) || null, location: keep('location', ''), note: keep('note', '')
      };
      const same = old && JSON.stringify(next) === JSON.stringify(Object.assign({}, next, old));
      g.forEach(l => { l.status = !old ? 'new' : same ? 'same' : 'update'; });
      g[0].diff = { from: old ? HM.sumLots(old.lots) : null, to: HM.sumLots(lots), unit: next.unit };
      if (!same) changes.push({ kind: old ? 'update' : 'new', next: next, old: old });
    });
    lines.forEach(l => { if (!l.status) { l.status = 'error'; l.msgs = l.r.err.concat(l.r.warn); } });
    return { kind: 'item', lines: lines, changes: changes };
  }

  /* ---------- 교체 이력 파일 검사 ---------- */
  function planParts(rows, header, map, state, today) {
    const lines = [], changes = [], seen = new Map(), fresh = new Map();
    const pk = (e, n) => HM.key(e) + '|' + HM.key(n);
    const parts = new Map(state.parts.map(p => [pk(p.equipment, p.name), p]));
    const have = new Set(state.replacements.map(r => r.partId + '|' + r.date));
    for (let i = header + 1; i < rows.length; i++) {
      if (isBlank(rows[i])) continue;
      const r = readRow(rows[i], map, PART), v = r.val;
      const ln = { row: i + 1, name: [v.equipment, v.name].filter(Boolean).join(', '), status: '', msgs: [], r: r };
      lines.push(ln);
      if (!r.has.equipment) r.err.push('장비명이 비어 있습니다');
      if (!r.has.name) r.err.push('소모품명이 비어 있습니다');
      if (!r.has.date && !r.err.some(e => e.indexOf('교체일') === 0)) r.err.push('교체일이 비어 있습니다');
      if (v.date && v.date > today) r.err.push('교체일이 오늘보다 뒤입니다');
      if (r.has.defaultCycle && v.defaultCycle < 1) r.err.push('기본 권장 주기는 1일 이상이어야 합니다');
      ln.msgs = r.err.concat(r.warn);
      if (r.err.length) { ln.status = 'error'; continue; }
      const k = pk(v.equipment, v.name), old = parts.get(k), dk = k + '|' + v.date;
      if (seen.has(dk)) { ln.status = 'same'; ln.msgs.push(seen.get(dk) + '행과 같은 기록이라 한 번만 넣습니다'); continue; }
      seen.set(dk, ln.row);
      if (!old && !fresh.has(k)) {
        fresh.set(k, { id: HM.uid('p'), equipment: v.equipment, name: v.name, location: v.location || '', defaultCycle: Math.round(v.defaultCycle || state.settings.defaultCycleDays), note: '' });
        if (!v.defaultCycle) ln.msgs.push('기본 권장 주기를 ' + state.settings.defaultCycleDays + '일로 넣습니다');
      }
      const part = old || fresh.get(k);
      const patch = {};
      if (old && v.defaultCycle && Math.round(v.defaultCycle) !== old.defaultCycle) patch.defaultCycle = Math.round(v.defaultCycle);
      if (old && v.location && v.location !== old.location) patch.location = v.location;
      const known = have.has(part.id + '|' + v.date);
      ln.status = !known ? 'new' : Object.keys(patch).length ? 'update' : 'same';
      if (known && ln.status === 'same') ln.msgs.push('이미 있는 기록입니다');
      if (ln.status !== 'same') changes.push({ kind: known ? 'update' : 'new', part: part, patch: patch, rep: known ? null : { id: HM.uid('r'), partId: part.id, date: v.date, by: v.by || '', memo: v.memo || '' } });
    }
    return { kind: 'part', lines: lines, changes: changes };
  }

  HM.plan = function (kind, rows, header, map, state) {
    const p = (kind === 'part' ? planParts : planItems)(rows, header, map, state, HM.today());
    p.count = { new: 0, update: 0, same: 0, error: 0 };
    p.lines.forEach(l => { p.count[l.status]++; });
    return p;
  };

  /* 등록하기. skipOld면 이미 있는 품목은 건드리지 않는다 */
  HM.applyPlan = function (s, plan, skipOld, fileName) {
    let n = 0;
    const memo = '파일 ' + String(fileName).slice(0, 80);
    plan.changes.forEach(c => {
      if (c.kind === 'update' && skipOld) return;
      n++;
      if (plan.kind === 'item') {
        const i = s.items.findIndex(x => x.id === c.next.id), to = HM.sumLots(c.next.lots), from = i >= 0 ? HM.sumLots(s.items[i].lots) : 0;
        if (i >= 0) s.items[i] = c.next; else s.items.push(c.next);
        if (to !== from) HM.log(s, c.next, { type: 'import', qty: HM.round(to - from), after: to, memo: memo });
      } else {
        let p = s.parts.find(x => x.id === c.part.id);
        if (!p) { p = c.part; s.parts.push(p); }
        Object.assign(p, c.patch);
        if (c.rep) s.replacements.push(c.rep);
      }
    });
    return n;
  };

  /* ---------- 내려받을 표 ---------- */
  const col = (title, w, type) => ({ title: title, w: w, type: type || 'text' });
  const cols = fields => fields.filter(f => !f.importOnly).map(f => ({ title: f.title, w: f.w, type: f.type || 'text', req: f.req }));
  const LISTS = { 0: ['의료용품', '비품'], 10: ['소모품', '소독 후 재사용'] };

  HM.tables = {
    stock: function (s, today) {
      const rows = [], used = HM.consumption(s.logs, today);
      s.items.forEach(i => {
        const v = HM.itemView(i, today, s.settings, used), lots = i.lots.length ? i.lots : [{ qty: 0, expiry: null }], st = i.manage === 'sterile';
        lots.forEach((l, k) => rows.push([HM.KIND[i.kind], i.category, i.name, i.unit, l.qty, i.safety, l.expiry, i.receivedAt, i.periodDays, i.perCase, HM.MANAGE[i.manage], i.sterileDays,
          st && !k ? i.used : null, st && !k ? i.cssd : null, i.location, i.note, v.flags.map(f => f.label).join(', ') || '정상', v.due || null, v.casesLeft, v.perDay == null ? null : HM.round(v.perDay), v.daysLeft]));
      });
      return { name: '재고 품목', columns: cols(ITEM).concat([col('상태', 18), col('청구 예정일', 13, 'date'), col('남은 건수', 11), col('하루 평균 사용량', 16), col('예상 사용 가능 일수', 18)]), rows: rows, lists: LISTS };
    },
    claim: function (s, today) {
      const rows = HM.claims(s, today).map(v => {
        const i = v.src, f = v.flags.find(x => x.key === 'claim');
        return [HM.KIND[i.kind], i.category, i.name, i.unit, v.usable, v.sterile ? v.total : null, i.safety, v.lack, f.text, v.due || null, v.expiry, i.location, i.note];
      });
      return { name: '청구 목록', columns: [col('구분', 11), col('분류', 13), col('품목명', 28), col('단위', 8), col('쓸 수 있는 재고', 15), col('전체 수량(소독물품)', 18), col('안전재고', 11), col('부족 수량', 11), col('청구 이유', 20), col('청구 예정일', 13, 'date'), col('유효기간', 13, 'date'), col('보관 위치', 14), col('비고', 22)], rows: rows };
    },
    part: function (s, today) {
      const view = {}; s.parts.forEach(p => { view[p.id] = HM.partView(p, s.replacements, today, s.settings); });
      const rows = s.replacements.map(r => ({ r: r, p: s.parts.find(p => p.id === r.partId) })).filter(x => x.p)
        .sort((a, b) => a.p.equipment.localeCompare(b.p.equipment, 'ko') || a.p.name.localeCompare(b.p.name, 'ko') || (a.r.date < b.r.date ? -1 : 1))
        .map(x => [x.p.equipment, x.p.name, x.r.date, x.p.defaultCycle, x.p.location, x.r.by, x.r.memo, view[x.p.id].byAvg ? view[x.p.id].cycle : null, view[x.p.id].next, view[x.p.id].hist.length]);
      return { name: '장비 소모품 교체 이력', columns: cols(PART).concat([col('평균 교체 주기(일)', 18), col('다음 예상 교체일', 17, 'date'), col('교체 횟수', 11)]), rows: rows };
    },
    log: function (s) {
      const rows = HM.sortedLogs(s).map(l => [l.at.slice(0, 10), l.at.slice(11), HM.LOG[l.type], l.itemName, l.cases, l.qty, l.unit, l.after, l.by, l.memo]);
      return { name: '입고와 소모 기록', columns: [col('날짜', 13, 'date'), col('시각', 9), col('내용', 14), col('품목명', 28), col('건수', 9), col('수량', 10), col('단위', 8), col('남은 재고', 11), col('담당자', 12), col('비고', 30)], rows: rows };
    }
  };
  HM.claims = (s, today) => s.items.map(i => HM.itemView(i, today, s.settings)).filter(v => v.flags.some(f => f.key === 'claim')).sort(HM.urgency);
  HM.sortedLogs = s => s.logs.map((l, i) => [l, i]).sort((a, b) => a[0].at < b[0].at ? 1 : a[0].at > b[0].at ? -1 : b[1] - a[1]).map(x => x[0]);

  HM.template = function (kind) {
    const f = HM.FIELDS[kind].filter(x => !x.importOnly);
    const guide = f.map(x => [x.title, x.req ? '꼭 적기' : '', x.help, x.ex[0], x.ex[1]]);
    return [
      { name: HM.IMPORT_NAME[kind], columns: cols(f), rows: [], lists: kind === 'item' ? LISTS : null },
      { name: '작성 안내', plain: true, columns: [col('칸 이름', 20), col('꼭 적기', 10), col('설명', 64), col('예시 1', 18), col('예시 2', 18)], rows: guide }
    ];
  };
})(window);
