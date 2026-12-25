/* 데이터 구조, 자동 저장, 되돌리기, 백업/복원, 예시 데이터 */
(function (root) {
  'use strict';
  const HM = root.HM;
  const KEY = 'hospital-supplies.v1', UNDO = 'hospital-supplies.undo', BROKEN = 'hospital-supplies.broken';
  const APP = 'hospital-supplies', VERSION = 1;

  /* 알림 기준 기본값. 관리자 모드에서 바꾼다. 비밀번호는 여기 두지 않고 admin.js가 따로 저장한다 */
  const SETTINGS = { warnExpiryDays: 30, warnSterileDays: 3, warnPeriodDays: 14, warnReplaceDays: 14, defaultCycleDays: 180 };

  HM.empty = () => ({
    app: APP, version: VERSION, sample: false, savedAt: null, backupAt: null,
    settings: Object.assign({}, SETTINGS),
    categories: [],     // 관리자가 만든 분류 {kind, name}. 품목이 없는 분류도 남기려고 따로 둔다
    items: [],          // 재고 품목 {id, kind, category, name, unit, manage, lots:[{qty, expiry}], used, cssd, sterileDays, safety, receivedAt, periodDays, perCase, location, note}
    logs: [],           // 입출고 이력 {id, at, type, itemId, itemName, unit, qty, after, cases, by, memo}
    parts: [],          // 장비 소모품 {id, equipment, name, location, defaultCycle, note}
    replacements: []    // 교체 이력 {id, partId, date, by, memo}
  });

  /* ---------- 저장소나 백업에서 온 데이터를 검사해 바른 모양으로 만든다 ---------- */
  const str = (v, max) => v == null ? '' : String(v).trim().slice(0, max || 200);
  const num = (v, min) => { const n = Number(v); return v == null || v === '' || !isFinite(n) ? null : Math.max(min == null ? 0 : min, HM.round(n)); };
  const date = v => HM.isDate(v) ? v : null;
  const list = v => Array.isArray(v) ? v.filter(x => x && typeof x === 'object') : [];
  HM.normalize = function (raw) {
    if (!raw || typeof raw !== 'object' || raw.app !== APP) throw new Error('이 프로그램의 백업 파일이 아닙니다.');
    if (raw.version > VERSION) throw new Error('더 새 버전의 프로그램에서 만든 파일입니다. 프로그램을 새 파일로 바꾼 뒤 다시 해 주세요.');
    if (!Array.isArray(raw.items) || !Array.isArray(raw.parts) || !Array.isArray(raw.logs) || !Array.isArray(raw.replacements)) throw new Error('백업 파일 내용이 빠져 있거나 손상되었습니다.');
    const s = HM.empty(), ids = new Set();
    const id = (v, p) => { let k = str(v, 60); if (!k || ids.has(k)) k = HM.uid(p); ids.add(k); return k; };
    s.sample = raw.sample === true; s.savedAt = str(raw.savedAt, 20) || null; s.backupAt = str(raw.backupAt, 20) || null;
    Object.keys(SETTINGS).forEach(k => { const n = num((raw.settings || {})[k]); if (n != null) s.settings[k] = Math.round(n); });
    if (!s.settings.defaultCycleDays) s.settings.defaultCycleDays = SETTINGS.defaultCycleDays;
    list(raw.categories).forEach(c => { const kind = c.kind === 'supply' ? 'supply' : 'medical', name = str(c.name, 60); if (name && !s.categories.some(x => x.kind === kind && x.name === name)) s.categories.push({ kind: kind, name: name }); });
    list(raw.items).forEach(i => {
      if (!str(i.name)) return;
      const sterile = i.manage === 'sterile';
      s.items.push({
        id: id(i.id, 'i'), kind: i.kind === 'supply' ? 'supply' : 'medical', category: str(i.category, 60) || '기타', name: str(i.name), unit: str(i.unit, 20) || '개',
        manage: sterile ? 'sterile' : 'consume',
        lots: list(i.lots).reduce((a, l) => { const q = num(l.qty); return q ? HM.addLot(a, q, date(l.expiry)) : a; }, []),
        used: sterile ? num(i.used) || 0 : 0, cssd: sterile ? num(i.cssd) || 0 : 0, sterileDays: sterile ? num(i.sterileDays) : null,
        safety: num(i.safety) || 0, receivedAt: date(i.receivedAt), periodDays: num(i.periodDays) || null, perCase: num(i.perCase) || null,
        location: str(i.location, 100), note: str(i.note, 500)
      });
    });
    list(raw.logs).forEach(l => {
      if (!HM.LOG[l.type] || !HM.isDate(str(l.at).slice(0, 10))) return;
      s.logs.push({ id: id(l.id, 'l'), at: str(l.at, 16), type: l.type, itemId: str(l.itemId, 60), itemName: str(l.itemName), unit: str(l.unit, 20), qty: num(l.qty, -1e12) || 0, after: num(l.after), cases: num(l.cases), by: str(l.by, 40), memo: str(l.memo, 300) });
    });
    list(raw.parts).forEach(p => {
      if (!str(p.name) || !str(p.equipment)) return;
      s.parts.push({ id: id(p.id, 'p'), equipment: str(p.equipment), name: str(p.name), location: str(p.location, 100), defaultCycle: num(p.defaultCycle) || s.settings.defaultCycleDays, note: str(p.note, 500) });
    });
    const has = new Set(s.parts.map(p => p.id));
    list(raw.replacements).forEach(r => {
      if (has.has(str(r.partId, 60)) && date(r.date)) s.replacements.push({ id: id(r.id, 'r'), partId: str(r.partId, 60), date: r.date, by: str(r.by, 40), memo: str(r.memo, 300) });
    });
    return s;
  };

  /* ---------- 자동 저장 ---------- */
  HM.state = null;
  HM.saveError = null;
  function write(key, text) { root.localStorage.setItem(key, text); }
  function save() {
    HM.state.savedAt = HM.nowStamp();
    try { write(KEY, JSON.stringify(HM.state)); HM.saveError = null; }
    catch (e) {
      try { root.localStorage.removeItem(UNDO); write(KEY, JSON.stringify(HM.state)); HM.saveError = null; }   // 자리가 모자라면 되돌리기용 사본부터 비운다
      catch (e2) { HM.saveError = '이 PC에 저장하지 못했습니다. [엑셀과 백업]에서 백업 파일을 꼭 내려받아 주세요.'; }
    }
  }
  HM.load = function () {
    let text = null;
    try { text = root.localStorage.getItem(KEY); }
    catch (e) { HM.state = HM.sample(); HM.saveError = '이 브라우저는 저장이 막혀 있습니다. 창을 닫으면 기록이 사라집니다.'; return; }
    if (text == null) { HM.state = HM.sample(); save(); return; }
    try { HM.state = HM.normalize(JSON.parse(text)); HM.saveError = null; }
    catch (e) {
      try { write(BROKEN, text); } catch (e2) { /* 자리가 없으면 원본을 그대로 둔다 */ }
      HM.state = HM.empty();
      HM.saveError = '저장된 자료가 손상되어 열지 못했습니다. 백업 파일이 있으면 [엑셀과 백업]에서 복원해 주세요.';
    }
  };

  /* 모든 변경은 commit을 거친다. 중간에 오류가 나면 바꾸기 전으로 돌아간다. */
  HM.commit = function (change, keepUndo) {
    const before = JSON.stringify(HM.state);
    try { change(HM.state); }
    catch (e) { HM.state = JSON.parse(before); throw e; }
    if (keepUndo) { try { write(UNDO, JSON.stringify({ at: HM.nowStamp(), label: keepUndo, state: before })); } catch (e) { /* 되돌리기 없이 진행 */ } }
    save();
    return function undo() { HM.state = JSON.parse(before); save(); };
  };
  HM.lastUndo = function () {
    try { const u = JSON.parse(root.localStorage.getItem(UNDO)); return u && u.state ? u : null; } catch (e) { return null; }
  };
  HM.applyUndo = function () {
    const u = HM.lastUndo(); if (!u) throw new Error('되돌릴 내용이 없습니다.');
    HM.state = HM.normalize(JSON.parse(u.state)); save();
    try { root.localStorage.removeItem(UNDO); } catch (e) { /* 무시 */ }
  };
  HM.isMainKey = k => k === KEY || k === null;
  HM.usage = function () {
    try { let n = 0; for (let i = 0; i < root.localStorage.length; i++) { const k = root.localStorage.key(i); n += k.length + root.localStorage.getItem(k).length; } return n / (5 * 1024 * 1024); } catch (e) { return 0; }
  };

  HM.log = function (s, item, l, by) {
    s.logs.push({ id: HM.uid('l'), at: l.at || HM.nowStamp(), type: l.type, itemId: item.id, itemName: item.name, unit: item.unit, qty: l.qty, after: l.after == null ? null : l.after, cases: l.cases || null, by: by || '', memo: l.memo || '' });
  };

  /* ---------- JSON 백업 ---------- */
  HM.backupText = function () { return JSON.stringify(HM.state, null, 1); };
  HM.parseBackup = function (text) {
    let raw; try { raw = JSON.parse(text.replace(/^\uFEFF/, '')); } catch (e) { throw new Error('백업 파일(.json)이 아니거나 내용이 손상되었습니다.'); }
    return HM.normalize(raw);
  };

  /* ---------- 처음 열었을 때 보여 줄 예시 ---------- */
  HM.sample = function () {
    const t = HM.today(), d = n => HM.addDays(t, n), s = HM.empty();
    s.sample = true;
    const add = (kind, category, name, unit, lots, safety, more) => s.items.push(Object.assign({
      id: 'i' + (s.items.length + 1), kind: kind, category: category, name: name, unit: unit, manage: 'consume', lots: lots.map(l => ({ qty: l[0], expiry: l[1] == null ? null : d(l[1]) })),
      used: 0, cssd: 0, sterileDays: null, safety: safety, receivedAt: null, periodDays: null, perCase: null, location: '', note: ''
    }, more));
    add('medical', '주사와 처치', '일회용 주사기 5cc', '개', [[1240, 520]], 500, { receivedAt: d(-20), periodDays: 120, perCase: 1, location: '중앙 창고' });
    add('medical', '보호구', '니트릴 장갑 M', '박스', [[8, 700]], 10, { receivedAt: d(-30), location: '중앙 창고' });
    add('medical', '검사 소모품', '심전도 전극', '개', [[600, 240]], 300, { receivedAt: d(-12), perCase: 10, location: '검사실' });
    add('medical', '응급물품', '기관내관 7.0mm', '개', [[2, 18], [4, 390]], 4, { receivedAt: d(-60), location: '응급카트' });
    add('medical', '소독물품', '드레싱 세트', '세트', [[2, 12], [3, 20]], 2, { manage: 'sterile', cssd: 3, sterileDays: 30, location: '처치실' });
    add('supply', '사무용품', 'A4 복사용지', '박스', [[12]], 5, { receivedAt: d(-25), periodDays: 90, location: '원무과' });
    add('supply', '사무용품', '라벨 용지', '롤', [[6]], 4, { receivedAt: d(-43), periodDays: 90, location: '원무과' });
    add('supply', '위생용품', '손소독제 리필 500ml', '개', [[14, 300]], 10, { receivedAt: d(-10), periodDays: 60, location: '중앙 창고' });
    const by = n => s.items.find(i => i.name === n);
    HM.log(s, by('니트릴 장갑 M'), { at: d(-30) + ' 10:20', type: 'in', qty: 20, after: 24 });
    [28, 24, 20, 16, 12, 8, 4, 1].forEach((n, i) => HM.log(s, by('니트릴 장갑 M'), { at: d(-n) + ' 17:30', type: 'use', qty: -2, after: 22 - i * 2 }));
    HM.log(s, by('심전도 전극'), { at: d(-12) + ' 11:00', type: 'in', qty: 700, after: 960 });
    [4, 5, 3, 5, 4, 6, 4, 5].reduce((left, n, i) => { HM.log(s, by('심전도 전극'), { at: d(i - 8) + ' 17:40', type: 'case', cases: n, qty: -n * 10, after: left - n * 10, memo: n + '건, 1건에 10개' }); return left - n * 10; }, 960);
    HM.log(s, by('A4 복사용지'), { at: d(-25) + ' 14:05', type: 'in', qty: 10, after: 16 });
    HM.log(s, by('드레싱 세트'), { type: 'use', qty: -3, after: 5 });
    HM.log(s, by('드레싱 세트'), { type: 'send', qty: 3, after: 5 });
    s.parts.push({ id: 'p1', equipment: '세극등 현미경', name: '할로겐 램프', location: '1진료실', defaultCycle: 200, note: '' });
    s.parts.push({ id: 'p2', equipment: '산소포화도 측정기', name: '산소포화도 센서', location: '처치실', defaultCycle: 365, note: '' });
    s.replacements.push({ id: 'r1', partId: 'p1', date: d(-355), by: '담당자 1', memo: '' });
    s.replacements.push({ id: 'r2', partId: 'p1', date: d(-175), by: '담당자 2', memo: '' });
    s.replacements.push({ id: 'r3', partId: 'p2', date: d(-324), by: '담당자 1', memo: '' });
    return s;
  };
})(window);
