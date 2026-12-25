/* 관리자 모드의 규칙: 비밀번호 확인, 품목·분류·장비 고치기. 화면과 무관한 부분만 둔다. */
(function (root) {
  'use strict';
  const HM = root.HM;
  const KEY = 'hospital-supplies.auth', FIRST = '1234', ROUNDS = 10000, TRIES = 5, WAIT = 60;

  /* ---------- SHA-256. 인터넷 없이 파일로 열어도 늘 쓸 수 있게 직접 계산한다 ---------- */
  const K = [], H = [];
  for (let n = 2; K.length < 64; n++) {
    let prime = true;
    for (let i = 2; i * i <= n; i++) if (n % i === 0) { prime = false; break; }
    if (!prime) continue;
    const frac = x => (x - Math.floor(x)) * 4294967296 | 0;
    if (H.length < 8) H.push(frac(Math.pow(n, 1 / 2)));
    K.push(frac(Math.pow(n, 1 / 3)));
  }
  HM.sha256 = function (bytes) {
    const len = bytes.length, size = (len + 9 + 63) >> 6 << 6, m = new Uint8Array(size), dv = new DataView(m.buffer), h = H.slice(), w = new Int32Array(64);
    m.set(bytes); m[len] = 0x80; dv.setUint32(size - 4, len * 8); dv.setUint32(size - 8, Math.floor(len / 536870912));
    const rot = (x, n) => x >>> n | x << 32 - n;
    for (let o = 0; o < size; o += 64) {
      for (let i = 0; i < 16; i++) w[i] = dv.getInt32(o + i * 4);
      for (let i = 16; i < 64; i++) { const a = w[i - 15], b = w[i - 2]; w[i] = w[i - 16] + (rot(a, 7) ^ rot(a, 18) ^ a >>> 3) + w[i - 7] + (rot(b, 17) ^ rot(b, 19) ^ b >>> 10) | 0; }
      let [a, b, c, d, e, f, g, j] = h;
      for (let i = 0; i < 64; i++) {
        const t = j + (rot(e, 6) ^ rot(e, 11) ^ rot(e, 25)) + (e & f ^ ~e & g) + K[i] + w[i] | 0, u = (rot(a, 2) ^ rot(a, 13) ^ rot(a, 22)) + (a & b ^ a & c ^ b & c) | 0;
        j = g; g = f; f = e; e = d + t | 0; d = c; c = b; b = a; a = t + u | 0;
      }
      [a, b, c, d, e, f, g, j].forEach((x, i) => { h[i] = h[i] + x | 0; });
    }
    const out = new Uint8Array(32), ov = new DataView(out.buffer);
    h.forEach((x, i) => ov.setInt32(i * 4, x));
    return out;
  };
  const hex = b => Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
  const clean = pw => String(pw == null ? '' : pw).normalize('NFC');
  function scramble(pw, salt, rounds) {
    const tail = new TextEncoder().encode(salt + '|' + clean(pw));
    let h = HM.sha256(tail);
    for (let i = 0; i < rounds; i++) { const b = new Uint8Array(32 + tail.length); b.set(h); b.set(tail, 32); h = HM.sha256(b); }
    return hex(h);
  }

  /* ---------- 비밀번호. 글자 그대로 저장하지 않고, 백업 파일에도 넣지 않는다 ---------- */
  let memory = {};                                                         // 저장이 막힌 브라우저에서는 창이 열려 있는 동안만 기억한다
  function read() {
    try { const r = JSON.parse(root.localStorage.getItem(KEY)); return r && typeof r === 'object' ? r : memory; } catch (e) { return memory; }
  }
  function write(r) { memory = r; try { root.localStorage.setItem(KEY, JSON.stringify(r)); return true; } catch (e) { return false; } }
  HM.auth = {
    isFirst: () => !read().hash,
    /* 여러 번 틀려 잠겼을 때 남은 초 */
    /* (PC 시계를 뒤로 돌려 남은 시간이 1분보다 길어지면 잠금으로 보지 않는다) */
    wait: function () { const left = Math.ceil(((read().until || 0) - Date.now()) / 1000); return left > 0 && left <= WAIT ? left : 0; },
    check: function (pw) {
      const w = HM.auth.wait(), r = read();
      if (w) throw new Error('여러 번 틀려서 잠겼습니다. ' + w + '초 뒤에 다시 해 주세요');
      if (clean(pw) === '') throw new Error('비밀번호를 적어 주세요');
      const ok = r.hash ? scramble(pw, r.salt, r.rounds) === r.hash : clean(pw) === FIRST;
      if (ok) { if (r.fails || r.until) write(Object.assign({}, r, { fails: 0, until: 0 })); return true; }
      const fails = (r.fails || 0) + 1, lock = fails >= TRIES;
      write(Object.assign({}, r, { fails: lock ? 0 : fails, until: lock ? Date.now() + WAIT * 1000 : 0 }));
      throw new Error(lock ? TRIES + '번 틀려서 ' + WAIT + '초 동안 잠급니다' : '비밀번호가 맞지 않습니다. ' + (TRIES - fails) + '번 더 틀리면 1분 동안 잠깁니다');
    },
    /* 새 비밀번호로 쓸 수 있는지만 본다 */
    rule: function (next, again) {
      const p = clean(next);
      if (p.length < 4 || p.length > 30) throw new Error('새 비밀번호는 4자에서 30자 사이로 정해 주세요');
      if (p !== p.trim()) throw new Error('새 비밀번호의 앞뒤에는 빈칸을 넣을 수 없습니다');
      if (p === FIRST) throw new Error('처음 비밀번호와 다른 것으로 정해 주세요');
      if (p !== clean(again)) throw new Error('새 비밀번호 두 칸이 서로 다릅니다');
    },
    change: function (now, next, again) {
      HM.auth.rule(next, again); HM.auth.check(now);
      const salt = hex(root.crypto.getRandomValues(new Uint8Array(16)));
      if (!write({ salt: salt, rounds: ROUNDS, hash: scramble(next, salt, ROUNDS) })) throw new Error('이 브라우저는 저장이 막혀 있어 창을 닫으면 처음 비밀번호로 돌아갑니다');
    }
  };

  /* ---------- 품목 ---------- */
  const text = (v, max) => String(v == null ? '' : v).trim().replace(/\s+/g, ' ').slice(0, max);
  const need = (v, max, msg) => { const t = text(v, max); if (!t) throw new Error(msg); return t; };
  function days(v, label, min) {
    const n = HM.amount(v, label, true);
    if (n > 36500) throw new Error(label + ' 칸의 숫자가 너무 큽니다');
    if (min && n < min) throw new Error(label + ' 칸에 ' + min + ' 이상의 숫자를 적어 주세요');
    return n;
  }
  /* 품목을 새로 만들거나(old 없음) 고친다. 재고 수량은 재고 맞추기에서만 바꾼다 */
  HM.editItem = function (s, old, p, today) {
    const name = need(p.name, 200, '품목명을 적어 주세요'), sterile = p.manage === 'sterile';
    if (s.items.some(i => (!old || i.id !== old.id) && HM.key(i.name) === HM.key(name))) throw new Error('같은 이름의 품목이 이미 있습니다. 크기가 다르면 이름에 함께 적어 주세요');
    if (old && old.manage === 'sterile' && !sterile && old.used + old.cssd > 0) throw new Error('사용 후 대기나 소독 중인 것이 남아 있어 소모품으로 바꿀 수 없습니다. 재고 맞추기에서 먼저 정리해 주세요');
    if (sterile && old && old.lots.some(l => !Number.isInteger(l.qty))) throw new Error('재고에 소수가 있어 소독물품으로 바꿀 수 없습니다. 재고 맞추기에서 먼저 고쳐 주세요');
    const kind = p.kind === 'supply' ? 'supply' : 'medical', cat = text(p.category, 60) || (sterile ? '소독물품' : '기타'), known = findCat(s, kind, cat);
    const it = {
      id: old ? old.id : HM.uid('i'), kind: kind, category: known ? known.name : cat, name: name, unit: text(p.unit, 20) || '개', manage: sterile ? 'sterile' : 'consume',
      lots: old ? old.lots.map(l => ({ qty: l.qty, expiry: l.expiry })) : [], used: sterile && old ? old.used : 0, cssd: sterile && old ? old.cssd : 0,
      sterileDays: sterile ? days(p.sterileDays, '소독 유효일수') || null : null, safety: HM.amount(p.safety, '안전재고', sterile),
      receivedAt: old ? old.receivedAt : null, periodDays: days(p.periodDays, '사용기간') || null, perCase: HM.amount(p.perCase, '1건당 소모량', sterile) || null,
      location: text(p.location, 100), note: text(p.note, 500)
    };
    if (old) return { item: it, logs: [] };
    const n = HM.amount(p.qty, '지금 재고', sterile);
    if (p.receivedAt) { HM.pastDay(p.receivedAt, '입고일', today); it.receivedAt = p.receivedAt; }
    if (p.expiry && !HM.isDate(p.expiry)) throw new Error('유효기간을 다시 골라 주세요');
    if (n) it.lots = HM.addLot([], n, p.expiry || null);
    return { item: it, logs: n ? [{ type: 'in', qty: n, after: n, memo: '새 품목 등록' }] : [] };
  };
  HM.putItem = function (s, it) {
    const i = s.items.findIndex(x => x.id === it.id);
    if (i < 0) { s.items.push(it); return; }
    if (s.items[i].name !== it.name) s.logs.forEach(l => { if (l.itemId === it.id) l.itemName = it.name; });   // 이름을 고치면 지난 기록에도 새 이름으로 보인다
    s.items[i] = it;
  };
  HM.removeItem = function (s, id, by) {
    const i = s.items.findIndex(x => x.id === id); if (i < 0) throw new Error('품목을 찾을 수 없습니다');
    const it = s.items[i], n = HM.sumLots(it.lots);
    s.items.splice(i, 1); HM.log(s, it, { type: 'del', qty: -n, after: 0 }, by);
  };
  /* 실제로 센 수량에 맞춘다. p: {lots:[{qty, expiry}], used, cssd, memo} */
  HM.fixStock = function (old, p) {
    const sterile = old.manage === 'sterile', it = JSON.parse(JSON.stringify(old));
    it.lots = p.lots.reduce((a, l, i) => {
      if (l.expiry && !HM.isDate(l.expiry)) throw new Error((i + 1) + '번째 줄의 유효기간을 다시 골라 주세요');
      const n = HM.amount(l.qty, (i + 1) + '번째 줄의 수량', sterile);
      return n ? HM.addLot(a, n, l.expiry || null) : a;
    }, []);
    const notes = [text(p.memo, 200)];
    if (sterile) [['used', '사용 후 대기'], ['cssd', '소독 중']].forEach(([k, label]) => {
      it[k] = HM.amount(p[k], label, true);
      if (it[k] !== old[k]) notes.push(label + ' ' + HM.fmt(old[k]) + '에서 ' + HM.fmt(it[k]) + '(으)로');
    });
    const same = JSON.stringify([it.lots, it.used, it.cssd]) === JSON.stringify([HM.addLot(old.lots, 0, null), old.used, old.cssd]);
    if (same) throw new Error('바뀐 내용이 없습니다');
    const to = HM.sumLots(it.lots);
    return { item: it, logs: [{ type: 'fix', qty: HM.round(to - HM.sumLots(old.lots)), after: to, memo: notes.filter(Boolean).join(', ') }] };
  };

  /* ---------- 분류. 품목이 하나도 없는 분류도 남아 있도록 따로 적어 둔다 ---------- */
  const sameCat = (a, kind, name) => a.kind === kind && a.name === name;
  HM.categories = function (s) {
    const out = s.categories.map(c => ({ kind: c.kind, name: c.name, count: 0 }));
    s.items.forEach(i => { let c = out.find(x => sameCat(x, i.kind, i.category)); if (!c) { c = { kind: i.kind, name: i.category, count: 0 }; out.push(c); } c.count++; });
    return out.sort((a, b) => a.name.localeCompare(b.name, 'ko'));
  };
  const findCat = (s, kind, name) => HM.categories(s).find(c => c.kind === kind && HM.key(c.name) === HM.key(name));
  HM.addCategory = function (s, kind, name) {
    const n = need(name, 60, '분류 이름을 적어 주세요');
    if (findCat(s, kind, n)) throw new Error('이미 있는 분류입니다');
    s.categories.push({ kind: kind, name: n });
  };
  /* 이름을 바꾼다. 이미 있는 이름이면 그 분류와 합친다. 합쳤으면 true */
  HM.renameCategory = function (s, kind, from, to) {
    const n = need(to, 60, '분류 이름을 적어 주세요');
    if (n === from) throw new Error('바뀐 내용이 없습니다');
    const hit = findCat(s, kind, n), merge = !!hit && hit.name !== from, name = merge ? hit.name : n;
    s.items.forEach(i => { if (i.kind === kind && i.category === from) i.category = name; });
    s.categories = s.categories.filter(c => !sameCat(c, kind, from) && !sameCat(c, kind, name)).concat([{ kind: kind, name: name }]);
    return merge;
  };
  HM.removeCategory = function (s, kind, name) {
    const used = s.items.filter(i => i.kind === kind && i.category === name);
    if (used.length && name === '기타') throw new Error("'기타'에 품목이 남아 있어 지울 수 없습니다");
    used.forEach(i => { i.category = '기타'; });
    s.categories = s.categories.filter(c => !sameCat(c, kind, name));
    return used.length;
  };

  /* ---------- 장비와 소모품 ---------- */
  HM.editPart = function (s, old, p, today) {
    const equipment = need(p.equipment, 200, '장비명을 적어 주세요'), name = need(p.name, 200, '소모품명을 적어 주세요');
    if (s.parts.some(x => (!old || x.id !== old.id) && HM.key(x.equipment) === HM.key(equipment) && HM.key(x.name) === HM.key(name))) throw new Error('이 장비에 같은 이름의 소모품이 이미 있습니다');
    const near = s.parts.find(x => HM.key(x.equipment) === HM.key(equipment));   // 띄어쓰기만 다른 이름은 이미 있는 장비로 본다
    const part = { id: old ? old.id : HM.uid('p'), equipment: near && (!old || near.id !== old.id) ? near.equipment : equipment, name: name, location: text(p.location, 100), defaultCycle: days(p.defaultCycle, '기본 권장 주기', 1), note: text(p.note, 500) };
    if (!old && p.date) HM.pastDay(p.date, '최근 교체일', today);
    return { part: part, rep: !old && p.date ? { id: HM.uid('r'), partId: part.id, date: p.date, by: '', memo: '' } : null };
  };
  HM.putPart = function (s, r) {
    const i = s.parts.findIndex(x => x.id === r.part.id);
    if (i < 0) s.parts.push(r.part); else s.parts[i] = r.part;
    if (r.rep) s.replacements.push(r.rep);
  };
  HM.removeParts = function (s, ids) {
    s.parts = s.parts.filter(p => ids.indexOf(p.id) < 0); s.replacements = s.replacements.filter(r => ids.indexOf(r.partId) < 0);
  };
  HM.renameEquipment = function (s, from, to) {
    const n = need(to, 200, '장비명을 적어 주세요'), mine = s.parts.filter(p => p.equipment === from), others = s.parts.filter(p => p.equipment !== from && HM.key(p.equipment) === HM.key(n));
    if (n === from) throw new Error('바뀐 내용이 없습니다');
    const clash = mine.find(p => others.some(o => HM.key(o.name) === HM.key(p.name)));
    if (clash) throw new Error(n + '에 이미 ' + clash.name + '이(가) 있어 합칠 수 없습니다');
    mine.forEach(p => { p.equipment = others.length ? others[0].equipment : n; });
    return others.length > 0;
  };
  HM.editReplace = function (s, id, p, today) {
    const old = s.replacements.find(r => r.id === id); if (!old) throw new Error('교체 기록을 찾을 수 없습니다');
    HM.checkReplace(s.replacements.filter(r => r.partId === old.partId && r.id !== id), p.date, today);
    return { id: id, partId: old.partId, date: p.date, by: text(p.by, 40), memo: text(p.memo, 300) };
  };

  /* ---------- 알림 기준과 초기화 ---------- */
  HM.SETTING_NAMES = { warnExpiryDays: '유효기간 알림', warnSterileDays: '소독 유효기간 알림', warnPeriodDays: '청구 예정일 알림', warnReplaceDays: '교체일 알림', defaultCycleDays: '새 소모품의 기본 권장 주기' };
  HM.editSettings = function (p) {
    const out = {};
    Object.keys(HM.SETTING_NAMES).forEach(k => { if (String(p[k]).trim() === '') throw new Error(HM.SETTING_NAMES[k] + ' 칸을 채워 주세요'); out[k] = days(p[k], HM.SETTING_NAMES[k], k === 'defaultCycleDays' ? 1 : 0); });
    return out;
  };
  HM.clearData = function (s) { s.items = []; s.logs = []; s.parts = []; s.replacements = []; s.categories = []; s.sample = false; s.backupAt = null; };
})(window);
