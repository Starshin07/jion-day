/* 날짜, 수량, 상태 계산. 화면과 무관한 순수 계산만 둔다. */
(function (root) {
  'use strict';
  const HM = root.HM = root.HM || {};
  const DAY = 86400000;
  const pad = n => String(n).padStart(2, '0');

  /* ---------- 날짜: 항상 'YYYY-MM-DD' 글자로 다룬다 ---------- */
  HM.today = function () {
    const d = new Date();
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  };
  HM.nowStamp = function () {
    const d = new Date();
    return HM.today() + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
  };
  HM.isDate = function (s) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
    if (!m) return false;
    const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
    return +m[1] >= 1900 && d.getUTCMonth() === +m[2] - 1 && d.getUTCDate() === +m[3];
  };
  const toDay = s => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10)) / DAY;
  const fromDay = n => new Date(n * DAY).toISOString().slice(0, 10);
  HM.addDays = (s, n) => fromDay(toDay(s) + n);
  HM.diffDays = (from, to) => toDay(to) - toDay(from);
  HM.serialToDate = (n, is1904) => fromDay(Math.floor(n) + (is1904 ? 1462 : 0) - 25569);
  HM.dateToSerial = s => toDay(s) + 25569;
  HM.leftText = function (days) {
    if (days == null) return '';
    return days > 0 ? 'D-' + days : days === 0 ? '오늘' : (-days) + '일 지남';
  };
  HM.weekday = s => '일월화수목금토'[new Date(toDay(s) * DAY).getUTCDay()];

  const ymd = (y, m, d) => y + '-' + pad(m) + '-' + pad(d);

  /* 엑셀에서 온 날짜 칸을 읽는다. {date, note} 또는 {error} */
  HM.parseDate = function (v, monthOk) {
    if (v == null || v === '') return { date: null };
    if (typeof v === 'object' && v.date) return HM.isDate(v.date) ? { date: v.date } : { error: '날짜를 읽을 수 없습니다' };
    if (typeof v === 'number') {
      if (Number.isInteger(v) && v >= 19000101 && v <= 29991231) return HM.parseDate(String(v), monthOk);
      if (v >= 20000 && v < 110000) return { date: HM.serialToDate(v) };
      return { error: '"' + v + '"은 날짜가 아닙니다' };
    }
    const raw = String(v).trim();
    const s = raw.normalize('NFKC').replace(/\s*\(?[월화수목금토일](요일)?\)?$/, m => /\(|요일/.test(m) ? '' : m)
      .replace(/[T\s]+(오전|오후)?\s*\d{1,2}:\d{2}.*$/, '').trim();
    if (s === '' || /^(-|없음|무|해당\s*없음|n\/?a)$/i.test(s)) return { date: null };
    const S = '\\s*[-./년]\\s*', M = '\\s*[-./월]\\s*';
    let m, y, note;
    if ((m = /^(\d{4})(\d{2})(\d{2})$/.exec(s)) || (m = new RegExp('^(\\d{4})' + S + '(\\d{1,2})' + M + '(\\d{1,2})\\s*[일.]?$').exec(s))) {
      y = +m[1];
    } else if ((m = new RegExp('^(\\d{2})' + S + '(\\d{1,2})' + M + '(\\d{1,2})\\s*[일.]?$').exec(s))) {
      if (+m[1] < 20 || +m[1] > 59) return { error: '"' + raw + '"은 연도를 알 수 없습니다. 2027-03-15처럼 적어 주세요' };
      y = 2000 + +m[1]; note = '연도를 ' + y + '년으로 읽었습니다';
    } else if ((m = new RegExp('^(\\d{4})' + S + '(\\d{1,2})\\s*[월.]?$').exec(s)) && monthOk) {
      if (+m[2] < 1 || +m[2] > 12) return { error: '"' + raw + '"은 달력에 없는 날짜입니다' };
      const last = new Date(Date.UTC(+m[1], +m[2], 0)).getUTCDate();
      return { date: ymd(+m[1], +m[2], last), note: '날짜가 없어 그 달 마지막 날로 넣습니다' };
    } else {
      return { error: '"' + raw + '"은 날짜로 읽을 수 없습니다. 2027-03-15처럼 적어 주세요' };
    }
    const date = ymd(y, +m[2], +m[3]);
    return HM.isDate(date) ? { date: date, note: note } : { error: '"' + raw + '"은 달력에 없는 날짜입니다' };
  };

  /* 수량 칸을 읽는다. "1,240", "8박스"도 받는다. {n, unit} 또는 {error} */
  HM.parseQty = function (v) {
    if (v == null || v === '') return { n: null };
    if (typeof v === 'number') return isFinite(v) ? { n: HM.round(v) } : { error: '숫자가 아닙니다' };
    if (typeof v === 'object') return { error: '숫자 칸에 날짜가 들어 있습니다' };
    const raw = String(v).trim();
    const s = raw.normalize('NFKC').replace(/(\d),(?=\d{3})/g, '$1');
    if (s === '' || s === '-') return { n: null };
    const m = /^([+-]?\d+(?:\.\d+)?)\s*([^\d~\-+.,\s][^\d~]*)?$/.exec(s);
    if (!m) return { error: '"' + raw + '"은 숫자가 아닙니다' };
    return { n: HM.round(+m[1]), unit: m[2] ? m[2].trim() : '' };
  };
  HM.round = n => Math.round(n * 1000) / 1000;
  HM.fmt = n => n == null ? '' : HM.round(n).toLocaleString('ko-KR', { maximumFractionDigits: 3 });
  HM.key = s => String(s == null ? '' : s).normalize('NFKC').replace(/\s+/g, '').toLowerCase();
  HM.uid = p => p + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);

  /* ---------- 유효기간별 묶음(lots): [{qty, expiry}] ---------- */
  const byExpiry = (a, b) => (a.expiry || '9999') < (b.expiry || '9999') ? -1 : (a.expiry || '9999') > (b.expiry || '9999') ? 1 : 0;
  HM.sumLots = lots => HM.round(lots.reduce((t, l) => t + l.qty, 0));
  HM.isExpired = (lot, today) => !!lot.expiry && lot.expiry < today;   // 유효기간 당일까지는 사용 가능
  HM.addLot = function (lots, qty, expiry) {
    const out = lots.map(l => ({ qty: l.qty, expiry: l.expiry }));
    const hit = out.find(l => l.expiry === (expiry || null));
    if (hit) hit.qty = HM.round(hit.qty + qty); else out.push({ qty: qty, expiry: expiry || null });
    return out.filter(l => l.qty > 0).sort(byExpiry);
  };
  /* 유효기간이 가까운 것부터 꺼낸다. 지난 것은 꺼내지 않는다. */
  HM.takeLots = function (lots, qty, today) {
    let left = qty;
    const out = lots.map(l => ({ qty: l.qty, expiry: l.expiry })).sort(byExpiry);
    out.forEach(l => {
      if (left <= 0 || (today && HM.isExpired(l, today))) return;
      const n = Math.min(l.qty, left); l.qty = HM.round(l.qty - n); left = HM.round(left - n);
    });
    if (left > 0) throw new Error('재고보다 많이 꺼낼 수 없습니다');
    return out.filter(l => l.qty > 0);
  };

  /* ---------- 품목 하나의 현재 상태 ---------- */
  const RANK = { danger: 0, warn: 1, none: 2, ok: 3 };
  const top = flags => flags.slice().sort((a, b) => RANK[a.level] - RANK[b.level] || (a.days == null ? -1 : a.days) - (b.days == null ? -1 : b.days))[0];
  function finish(v) {
    const t = top(v.flags);
    v.level = t ? t.level : 'ok';
    v.label = t ? t.label : '정상';
    v.rank = RANK[v.level];
    v.isOk = !v.flags.length;
    return v;
  }

  /* 최근 30일 동안 품목마다 얼마나 썼는지: {품목 id: {sum, first}} */
  const WINDOW = 30;
  HM.consumption = function (logs, today) {
    const from = HM.addDays(today, 1 - WINDOW), out = {};
    logs.forEach(l => {
      if (l.type !== 'use' && l.type !== 'case') return;
      const d = l.at.slice(0, 10); if (d < from || d > today) return;
      const o = out[l.itemId] || (out[l.itemId] = { sum: 0, first: d });
      o.sum = HM.round(o.sum + Math.abs(l.qty)); if (d < o.first) o.first = d;
    });
    return out;
  };

  HM.itemView = function (it, today, set, used) {
    const sterile = it.manage === 'sterile';
    const shelf = HM.sumLots(it.lots);
    const expired = HM.sumLots(it.lots.filter(l => HM.isExpired(l, today)));
    const usable = HM.round(shelf - expired);
    const live = it.lots.filter(l => l.expiry && !HM.isExpired(l, today)).sort(byExpiry)[0];
    const oldest = it.lots.filter(l => l.expiry).sort(byExpiry)[0];
    const v = {
      type: 'item', id: it.id, src: it, name: it.name, group: it.category, sterile: sterile,
      shelf: shelf, usable: usable, expired: expired, used: sterile ? it.used : 0, cssd: sterile ? it.cssd : 0,
      total: sterile ? HM.round(shelf + it.used + it.cssd) : shelf,
      expiry: oldest ? oldest.expiry : null, flags: []
    };
    if (it.receivedAt && it.periodDays) v.due = HM.addDays(it.receivedAt, it.periodDays);
    const u = it.unit || '개';

    if (expired > 0) {
      v.flags.push({ key: 'expiry', level: 'danger', label: '유효기간 지남', days: HM.diffDays(today, oldest.expiry),
        text: '유효기간 지난 것 ' + HM.fmt(expired) + u });
    } else if (live) {
      const d = HM.diffDays(today, live.expiry);
      if (d <= (sterile ? set.warnSterileDays : set.warnExpiryDays)) {
        v.flags.push({ key: 'expiry', level: 'warn', label: '유효기간 임박', days: d, text: HM.fmt(live.qty) + u + ' 유효기간 ' + HM.leftText(d) });
      }
    }
    const have = sterile ? v.total : usable;
    if (have <= (it.safety || 0)) {
      v.flags.push({ key: 'claim', level: 'danger', label: '청구 필요', days: null, text: have === 0 ? '재고 없음' : '안전재고 이하' });
    } else if (v.due) {
      const d = HM.diffDays(today, v.due);
      if (d <= set.warnPeriodDays) v.flags.push({ key: 'claim', level: d < 0 ? 'danger' : 'warn', label: '청구 필요', days: d, text: '사용기간 ' + HM.leftText(d) });
    }
    if (sterile && have > (it.safety || 0) && usable <= (it.safety || 0)) {
      v.flags.push({ key: 'short', level: 'warn', label: '소독품 부족', days: null, text: '지금 쓸 수 있는 것 ' + HM.fmt(usable) + u });
    }
    if (it.perCase) v.casesLeft = HM.maxCases(it, usable);
    const c = !sterile && used && used[it.id];
    if (c && c.sum > 0) {                                                 // 하루 평균 사용량으로 며칠 더 쓸 수 있는지 어림한다
      v.basis = HM.diffDays(c.first, today) + 1;
      v.perDay = c.sum / v.basis; v.daysLeft = Math.floor(usable / v.perDay + 1e-9);
    }
    v.lack = Math.max(0, HM.round((it.safety || 0) - have));
    v.now = v.flags.some(f => f.key === 'claim' && f.days == null);     // 날짜와 상관없이 지금 청구할 것
    v.next = v.due || null;
    const ds = [v.expiry, v.next].filter(Boolean).map(x => HM.diffDays(today, x));
    v.days = v.now ? Math.min.apply(null, [0].concat(ds)) : ds.length ? Math.min.apply(null, ds) : null;
    return finish(v);
  };

  /* 교체 주기: 2회 이상이면 실제 간격의 평균, 1회 이하면 기본 권장 주기 */
  HM.cycleOf = function (dates, defaultCycle) {
    const d = dates.slice().sort(), n = d.length;
    const avg = n >= 2 ? Math.round(HM.diffDays(d[0], d[n - 1]) / (n - 1)) : 0;
    return avg >= 1 ? { days: avg, avg: true, count: n } : { days: defaultCycle, avg: false, count: n };
  };

  HM.partView = function (p, reps, today, set) {
    const hist = reps.filter(r => r.partId === p.id).sort((a, b) => a.date < b.date ? 1 : -1);
    const cy = HM.cycleOf(hist.map(r => r.date), p.defaultCycle || set.defaultCycleDays), cycle = cy.days;
    const v = { byAvg: cy.avg, count: cy.count, type: 'part', id: p.id, src: p, name: p.name, group: p.equipment, hist: hist, cycle: cycle, flags: [], expiry: null, next: null, days: null };
    if (!hist.length) {
      v.flags.push({ key: 'nohist', level: 'none', label: '기록 없음', days: null, text: '교체 기록 없음' });
      return finish(v);
    }
    v.next = HM.addDays(hist[0].date, cycle);
    v.days = HM.diffDays(today, v.next);
    if (v.days < 0) v.flags.push({ key: 'replace', level: 'danger', label: '교체일 지남', days: v.days, text: '교체일 ' + HM.leftText(v.days) });
    else if (v.days <= set.warnReplaceDays) v.flags.push({ key: 'replace', level: 'warn', label: '교체 임박', days: v.days, text: '교체 ' + HM.leftText(v.days) });
    return finish(v);
  };

  HM.urgency = (a, b) => a.rank - b.rank || (a.days == null ? 1e6 : a.days) - (b.days == null ? 1e6 : b.days) || a.name.localeCompare(b.name, 'ko');

  /* ---------- 소독물품: 사용 -> 소독으로 내림 -> 소독 완료 ---------- */
  function count(n, label) {
    n = n === '' || n == null ? 0 : Number(n);
    if (!Number.isInteger(n) || n < 0) throw new Error(label + ' 칸에 0 이상의 숫자를 적어 주세요');
    return n;
  }
  const clone = o => JSON.parse(JSON.stringify(o));
  function amount(n, label, whole) {
    n = n === '' || n == null ? 0 : Number(n);
    if (!isFinite(n) || n < 0) throw new Error(label + ' 칸에 0 이상의 숫자를 적어 주세요');
    if (whole && !Number.isInteger(n)) throw new Error(label + ' 칸에는 소수를 적을 수 없습니다');
    return HM.round(n);
  }
  function pastDay(d, label, today) {
    if (!HM.isDate(d)) throw new Error(label + ' 칸을 채워 주세요');
    if (d > today) throw new Error(label + ' 칸에 오늘보다 뒤 날짜가 있습니다');
    return d === today ? undefined : d;                                   // 지난 날짜의 기록은 시각 없이 날짜만 남긴다
  }
  HM.amount = amount; HM.pastDay = pastDay;
  const usableOf = (it, today) => HM.sumLots(it.lots.filter(l => !HM.isExpired(l, today)));

  /* ---------- 입고 ---------- */
  HM.receive = function (item, p, today) {
    const it = clone(item), n = amount(p.qty, '입고 수량', it.manage === 'sterile');
    if (!n) throw new Error('입고 수량을 적어 주세요');
    const at = pastDay(p.date, '입고일', today);
    if (p.expiry && !HM.isDate(p.expiry)) throw new Error('유효기간을 다시 골라 주세요');
    if (p.expiry && p.expiry < today) throw new Error('유효기간이 이미 지난 날짜입니다. 다시 확인해 주세요');
    const days = amount(p.periodDays, '사용기간', true);
    if (days > 36500) throw new Error('사용기간이 너무 깁니다');
    it.lots = HM.addLot(it.lots, n, p.expiry || null);
    if (!it.receivedAt || p.date > it.receivedAt) it.receivedAt = p.date;
    it.periodDays = days || null;
    return { item: it, logs: [{ at: at, type: 'in', qty: n, after: HM.sumLots(it.lots), memo: p.expiry ? '유효기간 ' + p.expiry : '' }] };
  };

  /* ---------- 처방·검사 건수: 재고 - 건수 x 1건당 소모량. 재고보다 많으면 막는다 ---------- */
  HM.maxCases = (it, usable) => Math.floor(usable / it.perCase + 1e-9);
  HM.useCases = function (item, p, today) {
    const it = clone(item), n = count(p.cases, '건수');
    if (!n) throw new Error('건수를 적어 주세요');
    if (!it.perCase) throw new Error('1건당 소모량이 없는 품목입니다');
    const at = pastDay(p.date, '날짜', today), max = HM.maxCases(it, usableOf(it, today));
    if (n > max) throw new Error('재고가 모자랍니다. ' + HM.fmt(max) + '건까지 적을 수 있습니다');
    const qty = HM.round(n * it.perCase);
    it.lots = HM.takeLots(it.lots, qty, today);
    if (it.manage === 'sterile') {                                        // 소독물품은 없어지지 않고 '사용 후 대기'로 간다
      if (!Number.isInteger(qty)) throw new Error('소독물품은 소수로 줄일 수 없습니다');
      it.used += qty;
    }
    return { item: it, logs: [{ at: at, type: 'case', qty: -qty, cases: n, after: HM.sumLots(it.lots), memo: HM.fmt(n) + '건, 1건에 ' + HM.fmt(it.perCase) + it.unit }] };
  };

  /* ---------- 사용과 폐기. 폐기는 유효기간이 지난 것부터 뺀다 ---------- */
  HM.consume = function (item, p, today) {
    const it = clone(item), u = it.unit, n = amount(p.used, '사용한 수량'), m = amount(p.discard, '폐기한 수량');
    if (n + m === 0) throw new Error('사용한 수량이나 폐기한 수량을 적어 주세요');
    const at = pastDay(p.date, '날짜', today), logs = [], usable = usableOf(it, today), shelf = HM.sumLots(it.lots);
    if (n > usable) throw new Error('지금 쓸 수 있는 것은 ' + HM.fmt(usable) + u + '입니다');
    if (HM.round(n + m) > shelf) throw new Error('폐기할 수 있는 것은 ' + HM.fmt(shelf - n) + u + '입니다');
    if (n) { it.lots = HM.takeLots(it.lots, n, today); logs.push({ at: at, type: 'use', qty: -n, after: HM.sumLots(it.lots) }); }
    if (m) { it.lots = HM.takeLots(it.lots, m); logs.push({ at: at, type: 'discard', qty: -m, after: HM.sumLots(it.lots), memo: p.reason || '' }); }
    return { item: it, logs: logs };
  };

  /* ---------- 장비 소모품 교체 ---------- */
  HM.checkReplace = function (hist, date, today) {
    pastDay(date, '교체일', today);
    if (hist.some(r => r.date === date)) throw new Error(date + '에 교체한 기록이 이미 있습니다');
  };

  HM.sterileUse = function (item, p, today) {
    const it = clone(item), u = it.unit;
    const n = count(p.used, '사용한 개수'), m = count(p.sent, '내린 개수');
    const usable = HM.sumLots(it.lots.filter(l => !HM.isExpired(l, today)));
    if (n + m === 0) throw new Error('사용한 개수나 내린 개수를 적어 주세요');
    if (n > usable) throw new Error('지금 쓸 수 있는 것은 ' + HM.fmt(usable) + u + '입니다');
    if (m > it.used + n) throw new Error('내릴 수 있는 것은 ' + HM.fmt(it.used + n) + u + '입니다');
    it.lots = HM.takeLots(it.lots, n, today);
    it.used = it.used + n - m; it.cssd += m;
    const after = HM.sumLots(it.lots), logs = [];
    if (n) logs.push({ type: 'use', qty: -n, after: after });
    if (m) logs.push({ type: 'send', qty: m, after: after });
    return { item: it, logs: logs };
  };
  HM.sterileDone = function (item, p, today) {
    const it = clone(item), k = count(p.qty, '소독 끝난 개수');
    if (!k) throw new Error('소독이 끝난 개수를 적어 주세요');
    if (k > it.cssd) throw new Error('소독 중인 것은 ' + HM.fmt(it.cssd) + it.unit + '입니다');
    if (!HM.isDate(p.date) || p.date > today) throw new Error('소독한 날은 오늘이거나 그 전이어야 합니다');
    if (!HM.isDate(p.expiry) || p.expiry < p.date) throw new Error('새 유효기간을 소독한 날 이후로 골라 주세요');
    it.cssd -= k; it.lots = HM.addLot(it.lots, k, p.expiry);
    return { item: it, logs: [{ type: 'done', qty: k, after: HM.sumLots(it.lots), memo: '새 유효기간 ' + p.expiry }] };
  };
  HM.sterileResend = function (item, today) {
    const it = clone(item), old = it.lots.filter(l => HM.isExpired(l, today)), n = HM.sumLots(old);
    if (!n) throw new Error('유효기간이 지난 것이 없습니다');
    it.lots = it.lots.filter(l => !HM.isExpired(l, today)); it.cssd += n;
    return { item: it, logs: [{ type: 'send', qty: n, after: HM.sumLots(it.lots), memo: '유효기간이 지나 다시 소독' }] };
  };

  HM.LOG = {
    'in': '입고', use: '사용', 'case': '처방 건수', send: '소독으로 내림', done: '소독 완료', discard: '폐기', 'import': '엑셀 반영', fix: '재고 맞춤', del: '품목 삭제'
  };
  HM.KIND = { medical: '의료용품', supply: '비품' };
  HM.MANAGE = { consume: '소모품', sterile: '소독 후 재사용' };
})(typeof window !== 'undefined' ? window : globalThis);
