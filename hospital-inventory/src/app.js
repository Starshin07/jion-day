/* 화면 그리기와 버튼 동작 */
(function (root) {
  'use strict';
  if (root.HM_OLD) return;
  const HM = root.HM, $ = id => document.getElementById(id);

  /* ---------- 안전한 HTML: 끼워 넣는 값은 모두 글자로만 처리한다 ---------- */
  class Safe { constructor(s) { this.s = s; } }
  const esc = v => String(v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const put = v => v == null || v === false || v === true ? '' : v instanceof Safe ? v.s : Array.isArray(v) ? v.map(put).join('') : esc(v);
  const html = (parts, ...vals) => new Safe(parts.reduce((a, p, i) => a + p + (i < vals.length ? put(vals[i]) : ''), ''));
  const show = (el, h) => { el.innerHTML = h.s; };

  const icon = n => html`<svg aria-hidden="true"><use href="#i-${n}"/></svg>`;
  const tag = (level, label) => html`<span class="tag ${level}">${icon(level)}${label}</span>`;
  const q = (n, u) => n == null ? '' : HM.fmt(n) + (u ? ' ' + u : '');

  const VIEWS = [['dash', '현황판'], ['stock', '재고'], ['sterile', '소독물품'], ['part', '장비 소모품'], ['log', '입고와 소모 기록'], ['claim', '청구 목록'], ['file', '엑셀과 백업'], ['admin', '관리']];
  const PAGE = 200;
  const fresh = () => ({ tab: 'all', cat: 'all', q: '', sort: null, limit: PAGE });
  const ui = { view: 'dash', dash: fresh(), stock: fresh(), admin: Object.assign(fresh(), { sec: 'item' }), sel: null, log: { type: 'all', limit: PAGE }, by: '', fileErr: '' };
  const IDLE = 10;                                           // 관리자 모드가 저절로 잠기기까지의 분
  let boss = false, seen = 0;
  let day = HM.today(), all = [], used = {}, imp = null, undoToast = null;

  /* ---------- 알림(Toast)과 확인 창(Confirm) ---------- */
  function toast(msg, opt) {
    opt = opt || {};
    const box = $('toasts'), t = document.createElement('div');
    t.className = 'toast' + (opt.bad ? ' bad' : '');
    show(t, html`${icon(opt.bad ? 'danger' : opt.warn ? 'warn' : 'ok')}<span>${msg}</span>${opt.undo ? html`<button type="button">되돌리기</button>` : ''}`);
    const close = () => { t.remove(); if (undoToast === t) undoToast = null; };
    if (opt.undo) {
      if (undoToast) undoToast.remove();                 // 되돌리기는 가장 최근 일만 할 수 있다
      undoToast = t;
      t.querySelector('button').onclick = () => { opt.undo(); box.textContent = ''; close(); render(); toast('되돌렸습니다'); };
    }
    box.appendChild(t);
    while (box.children.length > 3) box.firstChild.remove();
    setTimeout(close, opt.undo || opt.warn ? 10000 : opt.bad ? 7000 : 4000);
  }
  function confirmBox(o) {
    const d = $('ask');
    show(d, html`<div class="dh" id="askT">${o.title}</div><div class="db"><p>${o.body}</p>${o.more || ''}</div>
      <div class="df"><button class="btn" value="no">취소</button><button class="btn ${o.danger ? 'd' : 'p'}" value="yes">${o.ok}</button></div>`);
    d.setAttribute('aria-labelledby', 'askT');
    return new Promise(done => {
      d.returnValue = '';
      d.onclick = e => { const b = e.target.closest('button'); if (b) d.close(b.value); };
      d.onclose = () => { d.onclick = d.onclose = null; done(d.returnValue === 'yes'); };
      d.showModal(); d.querySelector('button').focus();
    });
  }
  function openDlg(title, body, foot, big) {
    const d = $('dlg');
    d.className = big === true ? 'big' : big || '';
    d.setAttribute('aria-labelledby', 'dlgT');
    show(d, html`<div class="dh" id="dlgT">${title}</div><div class="db">${body}</div><div class="df">${foot}</div>`);
    if (!d.open) d.showModal();
  }
  const closeDlg = () => { if ($('dlg').open) $('dlg').close(); };
  function change(msg, fn, opt) {
    const had = {}; all.forEach(v => { if (has(v, 'claim')) had[v.id] = true; });
    try {
      const undo = HM.commit(fn, opt && opt.keep); render();
      const now = opt && opt.watch ? all.filter(v => has(v, 'claim') && !had[v.id]).map(v => v.name) : [];
      if (now.length) toast('청구 필요로 바뀌었습니다: ' + now.slice(0, 3).join(', ') + (now.length > 3 ? ' 외 ' + (now.length - 3) + '건' : ''), { warn: true });
      toast(msg, { undo: opt && opt.noUndo ? null : undo }); if (HM.saveError) toast(HM.saveError, { bad: true }); return true;
    }
    catch (e) { toast(e.message, { bad: true }); render(); return false; }
  }

  /* ---------- 데이터 모으기 ---------- */
  function collect() {
    const s = HM.state;
    day = HM.today();
    used = HM.consumption(s.logs, day);
    all = s.items.map(i => HM.itemView(i, day, s.settings, used)).concat(s.parts.map(p => HM.partView(p, s.replacements, day, s.settings))).sort(HM.urgency);
  }
  const catOf = v => v.type === 'part' ? ['part', v.group] : [v.src.kind, v.group];
  const has = (v, k) => v.flags.some(f => f.key === k);
  function filtered(f, list) {
    const words = f.q.trim().split(/\s+/).filter(Boolean).map(HM.key);
    let out = list.filter(v => {
      if (f.tab === 'ok' ? !v.isOk : f.tab !== 'all' && !has(v, f.tab)) return false;
      if (f.cat !== 'all') { const c = catOf(v); if (f.cat !== c[0] && f.cat !== c[0] + '|' + c[1]) return false; }
      if (!words.length) return true;
      const t = HM.key([v.name, v.group, v.src.location, v.src.note].join(' '));
      return words.every(w => t.indexOf(w) >= 0);
    });
    if (f.sort) {
      const g = SORT[f.sort.key], d = f.sort.dir;
      out = out.slice().sort((a, b) => {
        const x = g(a), y = g(b);
        if (x == null || y == null) return x == null && y == null ? 0 : x == null ? 1 : -1;   // 빈칸은 늘 아래로
        return (typeof x === 'string' ? x.localeCompare(y, 'ko') : x - y) * d;
      });
    }
    return out;
  }
  const SORT = {
    level: v => v.rank, name: v => v.name, group: v => v.group, qty: v => v.type === 'part' ? null : v.shelf, safety: v => v.type === 'part' ? null : v.src.safety,
    expiry: v => v.expiry, next: v => v.next, days: v => v.days, received: v => v.src.receivedAt || null, period: v => v.src.periodDays, cases: v => v.casesLeft, left: v => v.daysLeft, loc: v => v.src.location || null
  };

  /* ---------- 공통 조각 ---------- */
  const empty = (title, text, btns) => html`<div class="empty"><h3>${title}</h3><p>${text}</p>${btns ? html`<div>${btns}</div>` : ''}</div>`;
  const firstRun = () => empty('등록된 품목이 없습니다', '쓰시던 엑셀 파일을 올리면 품목과 재고가 한꺼번에 등록됩니다. 처음이라면 양식을 먼저 받아 보세요.',
    html`<a class="btn p" href="#file">엑셀 올리기</a><button class="btn" data-act="aItem">품목 하나씩 추가</button><button class="btn" data-act="tpl" data-kind="item">재고 양식 내려받기</button><button class="btn" data-act="sampleOn">예시 다시 보기</button>`);
  const th = (f, key, label, num) => {
    const s = f.sort && f.sort.key === key;
    return html`<th class="${num ? 'num' : ''}" ${s ? html`aria-sort="${f.sort.dir > 0 ? 'ascending' : 'descending'}"` : ''}><button data-act="sort" data-key="${key}">${label}</button></th>`;
  };
  const td = (v, cls) => v == null || v === '' ? html`<td class="na ${cls || ''}">-</td>` : html`<td class="${cls || ''}">${v}</td>`;
  const stockText = v => v.type === 'part' ? null : v.sterile ? html`<b>${HM.fmt(v.usable)}</b> / ${q(v.total, v.src.unit)}` : has(v, 'claim') ? html`<b>${q(v.shelf, v.src.unit)}</b>` : q(v.shelf, v.src.unit);
  const expiryText = v => { const n = v.type === 'part' ? 0 : v.src.lots.filter(l => l.expiry).length; return v.expiry ? v.expiry + (n > 1 ? ' 외 ' + (n - 1) : '') : null; };

  function treeBox(f, list) {
    const n = {}, kids = { medical: new Map(), supply: new Map(), part: new Map() };
    list.forEach(v => { const c = catOf(v); n[c[0]] = (n[c[0]] || 0) + 1; kids[c[0]].set(c[1], (kids[c[0]].get(c[1]) || 0) + 1); });
    const li = (cat, label, cnt, p) => html`<li class="${p ? 'p' : ''}"><button data-act="cat" data-cat="${cat}" aria-pressed="${String(f.cat === cat)}">${label}<span class="n">${cnt}</span></button></li>`;
    return html`<nav class="box tree" aria-label="분류"><h2>분류</h2><ul>${li('all', '전체', list.length, true)}
      ${[['medical', '의료용품'], ['supply', '비품'], ['part', '장비 소모품']].map(([k, label]) => n[k] ? [li(k, label, n[k], true), Array.from(kids[k]).sort((a, b) => a[0].localeCompare(b[0], 'ko')).map(([c, m]) => li(k + '|' + c, c, m))] : '')}</ul></nav>`;
  }
  function tabsBar(f, list) {
    const cnt = k => list.filter(v => has(v, k)).length;
    const t = (k, label, n, color) => html`<button data-act="tab" data-tab="${k}" aria-pressed="${String(f.tab === k)}">${color ? html`<i class="dot" style="--c:${color}"></i>` : ''}${label}<em>${n}</em></button>`;
    const short = cnt('short'), none = cnt('nohist');
    return html`<div class="tabs" role="group" aria-label="상태별 보기">${t('all', '전체', list.length)}${t('claim', '청구 필요', cnt('claim'), 'var(--dang)')}${t('expiry', '유효기간', cnt('expiry'), '#D9822B')}${t('replace', '교체 임박', cnt('replace'), 'var(--warn)')}
      ${short || f.tab === 'short' ? t('short', '소독품 부족', short, 'var(--main)') : ''}${none || f.tab === 'nohist' ? t('nohist', '기록 없음', none, '#8D9DAD') : ''}${t('ok', '정상', list.filter(v => v.isOk).length, 'var(--ok)')}</div>`;
  }
  const more = (n, limit) => n > limit ? html`<button class="more" data-act="more">${HM.fmt(n - limit)}건 더 보기</button>` : '';
  const noHit = () => empty('찾는 품목이 없습니다', '검색어를 줄이거나 다른 분류를 눌러 보세요.', html`<button class="btn" data-act="clearF">검색과 분류 지우기</button>`);

  /* ---------- 현황판 ---------- */
  function alertBar() {
    const list = all.filter(v => v.level === 'danger' || v.level === 'warn');
    if (!list.length) return html`<div class="alert calm"><strong>${icon('ok')}지금 챙길 것이 없습니다</strong></div>`;
    const bad = list.some(v => v.level === 'danger'), text = v => v.name + ' ' + v.flags.filter(f => f.level !== 'none').map(f => f.text).join(', ');
    const go = (v, t) => html`<button class="go n" data-act="pick" data-id="${v.id}">${t}</button>`;
    /* 항목이 많으면 종류마다 한 줄씩 나눠, 새로 청구 필요가 된 품목이 다른 알림에 가려지지 않게 한다 */
    const line = ([key, label]) => { const l = list.filter(v => has(v, key)), n = 4; return l.length ? html`<div class="al"><b>${label} ${l.length}건</b>${l.slice(0, n).map(v => go(v, v.name + ' ' + v.flags.find(x => x.key === key).text))}${l.length > n ? html`<button class="link" data-act="tab" data-tab="${key}">외 ${l.length - n}건</button>` : ''}</div>` : ''; };
    const many = list.length > 4;
    return html`<div class="alert ${bad ? '' : 'warn'} ${many ? 'many' : ''}"><strong>${icon(bad ? 'danger' : 'warn')}확인할 항목 ${list.length}건</strong>
      ${many ? html`<div class="als">${[['claim', '청구 필요'], ['expiry', '유효기간'], ['replace', '교체'], ['short', '소독품 부족']].map(line)}</div>` : list.map(v => go(v, text(v)))}<a class="link" href="#claim">청구 목록 열기</a></div>`;
  }
  function dashTable() {
    const f = ui.dash, list = filtered(f, all);
    if (!list.length) return noHit();
    return html`<div class="scroll"><table><thead><tr>${th(f, 'level', '상태')}${th(f, 'name', '품목명')}${th(f, 'group', '분류')}${th(f, 'qty', '현재재고', 1)}${th(f, 'safety', '안전재고', 1)}${th(f, 'expiry', '유효기간')}${th(f, 'next', '청구·교체일')}${th(f, 'days', '남은 기간', 1)}</tr></thead><tbody>
      ${list.slice(0, f.limit).map(v => html`<tr data-act="pick" data-id="${v.id}" class="${ui.sel === v.id ? 'sel' : ''}"><td>${tag(v.level, v.label)}</td><td><button class="nm" ${ui.sel === v.id ? html`aria-current="true"` : ''}>${v.name}</button></td><td>${v.group}</td>
        ${td(stockText(v), 'num')}${td(v.type === 'part' ? null : q(v.src.safety, v.src.unit), 'num')}${td(expiryText(v))}${td(v.next)}${td(v.days == null ? null : v.isOk ? HM.leftText(v.days) : html`<b>${v.now && v.days === 0 ? '지금' : HM.leftText(v.days)}</b>`, 'num')}</tr>`)}
      </tbody></table></div>${more(list.length, f.limit)}<p class="hint">급한 순서로 보입니다. 제목을 누르면 순서를 바꿀 수 있습니다.</p>`;
  }
  const today = id => {
    const t = { use: 0, send: 0, done: 0 };
    HM.state.logs.forEach(l => { if (l.itemId === id && l.at.slice(0, 10) === day) { const k = l.type === 'case' ? 'use' : l.type; if (k in t) t[k] += Math.abs(l.qty); } });
    return t;
  };
  const sterileBtns = v => html`<button class="btn p" data-act="sUse" data-id="${v.id}">사용·내림 기록</button><button class="btn" data-act="sDone" data-id="${v.id}" ${v.cssd ? '' : new Safe('disabled')}>소독 완료</button>`;
  function sterileToday() {
    const list = all.filter(v => v.sterile);
    if (!list.length) return '';
    return html`<section class="box"><h2>오늘 소독물품 현황</h2><div class="scroll"><table><thead><tr><th>품목명</th><th class="num">전체</th><th class="num">오늘 사용</th><th class="num">오늘 소독으로 내림</th><th class="num">소독 중</th><th class="num">지금 쓸 수 있음</th><th></th></tr></thead><tbody>
      ${list.map(v => { const t = today(v.id); return html`<tr><td>${v.name}</td><td class="num">${q(v.total, v.src.unit)}</td><td class="num">${HM.fmt(t.use)}</td><td class="num">${HM.fmt(t.send)}</td><td class="num">${HM.fmt(v.cssd)}</td><td class="num"><b>${HM.fmt(v.usable)}</b></td><td class="num"><button class="btn" data-act="sUse" data-id="${v.id}">사용·내림 기록</button></td></tr>`; })}</tbody></table></div></section>`;
  }
  function flow(v) {
    const c = (k, label, n) => html`<div class="${k}"><span>${label}</span><b>${HM.fmt(n)}</b></div>`;
    return html`<div class="flow ${v.expired ? 'four' : ''}">${c('f-ready', '쓸 수 있음', v.usable)}${v.expired ? c('f-old', '기간 지남', v.expired) : ''}${c('f-used', '사용 후 대기', v.used)}${c('f-cssd', '소독 중', v.cssd)}</div>`;
  }
  function detail(v) {
    if (!v) return html`<div class="card"><p>표에서 품목을 누르면 자세한 내용이 여기에 나옵니다.</p></div>`;
    const s = v.src, u = s.unit;
    const head = html`<div><h3>${v.name}</h3><p>${[v.group, s.location].filter(Boolean).join(', ')}</p><div class="tagline">${v.flags.length ? v.flags.map(f => tag(f.level, f.label)) : tag('ok', '정상')}</div></div>`;
    const due = (label, date, lv) => date ? html`<div class="due ${lv}"><div><span>${label}</span><span class="n">${date} (${HM.weekday(date)})</span></div><b class="n">${HM.leftText(HM.diffDays(day, date))}</b></div>` : '';
    const lvl = k => { const f = v.flags.find(x => x.key === k); return f ? f.level : ''; };
    const dl = rows => html`<dl>${rows.filter(r => r[1] != null && r[1] !== '').map(r => html`<dt>${r[0]}</dt><dd>${r[1]}</dd>`)}</dl>`;
    if (v.type === 'part') {
      return html`<div class="card">${head}${due('다음 예상 교체일', v.next, lvl('replace'))}<div class="acts"><button class="btn p wide" data-act="rep" data-id="${v.id}">교체 기록</button></div>${boss ? AD.side(v) : ''}${dl([[v.byAvg ? '평균 교체 주기' : '', v.byAvg ? HM.fmt(v.cycle) + '일' : ''], ['기본 권장 주기', HM.fmt(s.defaultCycle) + '일'], ['계산 기준', !v.hist.length ? '' : v.byAvg ? '교체 ' + v.count + '회의 평균' : '교체 1회라 기본 주기로 계산'], ['비고', s.note]])}
        <div><h4>교체 이력</h4>${v.hist.length ? html`<table><thead><tr><th>교체일</th><th class="num">간격</th><th>담당</th></tr></thead><tbody>${v.hist.slice(0, 8).map((r, i) => html`<tr><td>${r.date}</td><td class="num">${v.hist[i + 1] ? HM.fmt(HM.diffDays(v.hist[i + 1].date, r.date)) + '일' : '첫 기록'}</td>${td(r.by)}</tr>`)}</tbody></table>` : html`<p>아직 교체 기록이 없습니다.</p>`}</div></div>`;
    }
    const logs = HM.sortedLogs(HM.state).filter(l => l.itemId === v.id).slice(0, 5);
    return html`<div class="card">${head}
      ${v.sterile ? html`<div><h4>지금 있는 곳 (전체 ${q(v.total, u)})</h4>${flow(v)}</div>` : ''}
      ${v.now ? html`<div class="due danger"><div><span>${v.lack ? '안전재고보다 ' + q(v.lack, u) + ' 적음' : '안전재고까지 내려옴'}</span><span>청구해 주세요</span></div><b>지금</b></div>` : ''}${v.sterile || lvl('expiry') ? due(v.sterile ? '가장 가까운 소독 유효기간' : '가장 가까운 유효기간', v.expiry, lvl('expiry')) : ''}${due('청구 예정일', v.due, v.now ? '' : lvl('claim'))}
      <div class="acts">${v.sterile ? sterileBtns(v) : [s.perCase ? html`<button class="btn p wide" data-act="case" data-id="${v.id}">처방 건수 입력</button>` : '', html`<button class="btn wide" data-act="take" data-id="${v.id}">사용·폐기 기록</button>`, v.expired ? html`<button class="btn wide" data-act="takeOld" data-id="${v.id}">기간 지난 ${q(v.expired, u)} 폐기하기</button>` : '']}<button class="btn wide" data-act="in" data-id="${v.id}">입고 기록</button>${v.sterile && v.expired ? html`<button class="btn" data-act="sAgain" data-id="${v.id}">기간 지난 ${q(v.expired, u)} 다시 소독으로 내리기</button>` : ''}</div>${boss ? AD.side(v) : ''}
      ${dl([[v.sterile ? '보관 중' : '현재재고', q(v.shelf, u)], ['안전재고', q(s.safety, u)], ['입고일', s.receivedAt], ['사용기간', s.periodDays && HM.fmt(s.periodDays) + '일'], ['1건당 소모량', s.perCase && q(s.perCase, u)], ['남은 처방·검사', v.casesLeft == null ? '' : HM.fmt(v.casesLeft) + '건분'], ['하루 평균 사용', v.perDay && HM.fmt(Math.round(v.perDay * 10) / 10) + ' ' + u], ['예상 사용 가능', v.daysLeft == null ? '' : '약 ' + HM.fmt(v.daysLeft) + '일'], ['소독 유효일수', s.sterileDays && HM.fmt(s.sterileDays) + '일'], ['비고', s.note]])}${v.daysLeft == null ? '' : html`<p class="foot">예상 사용 가능 일수는 ${v.basis === 1 ? '오늘 하루' : '최근 ' + v.basis + '일'} 기록으로 어림한 값입니다.${v.basis < 7 ? ' 기록이 일주일쯤 쌓이면 더 정확해집니다.' : ''}</p>`}
      ${s.lots.some(l => l.expiry) ? html`<div><h4>유효기간별 수량</h4><table><thead><tr><th>유효기간</th><th class="num">수량</th><th class="num">남은 기간</th></tr></thead><tbody>${s.lots.map(l => html`<tr>${td(l.expiry)}<td class="num">${q(l.qty, u)}</td>${l.expiry ? HM.isExpired(l, day) ? html`<td class="num"><span class="tag danger">${HM.leftText(HM.diffDays(day, l.expiry))}</span></td>` : td(HM.leftText(HM.diffDays(day, l.expiry)), 'num') : td(null, 'num')}</tr>`)}</tbody></table></div>` : ''}
      ${logs.length ? html`<div><h4>최근 기록</h4><table><tbody>${logs.map(l => html`<tr><td>${l.at.slice(5, 10)}</td><td>${HM.LOG[l.type]}</td><td class="num">${HM.fmt(l.qty)}</td></tr>`)}</tbody></table></div>` : ''}</div>`;
  }
  const sampleNote = () => HM.state.sample ? html`<div class="memo"><span>지금은 연습용 예시 자료가 들어 있습니다. 눌러 보며 익힌 뒤 지우고 시작하세요.</span><button class="btn" data-act="sampleNew">예시 처음으로 되돌리기</button><button class="btn" data-act="sampleOff">예시 지우고 시작하기</button></div>` : '';

  const V = {};
  V.dash = () => {
    if (!all.length) return html`<div class="box">${firstRun()}</div>`;
    const f = ui.dash;
    if (!all.some(v => v.id === ui.sel)) ui.sel = all[0].id;
    return html`${alertBar()}${sampleNote()}<div class="cols">${treeBox(f, all)}<div class="stack"><section class="box"><h2 class="sr">품목 현황</h2>${tabsBar(f, all)}
      <div class="tool"><input type="search" data-in="q" value="${f.q}" placeholder="품목, 장비, 위치로 찾기" aria-label="품목 찾기"><span class="sp"></span><a class="btn" href="#file">엑셀 올리기</a><button class="btn" data-act="in">입고 기록</button><button class="btn p" data-act="case">처방 건수 입력</button></div><div id="grid">${dashTable()}</div></section>${sterileToday()}</div>
      <aside class="box detail"><h2>선택한 품목</h2>${detail(all.find(v => v.id === ui.sel))}</aside></div>`;
  };

  /* ---------- 재고 ---------- */
  function stockTable() {
    const f = ui.stock, list = filtered(f, all.filter(v => v.type === 'item'));
    if (!list.length) return noHit();
    return html`<div class="scroll"><table><thead><tr>${th(f, 'level', '상태')}${th(f, 'group', '분류')}${th(f, 'name', '품목명')}${th(f, 'qty', '현재재고', 1)}${th(f, 'safety', '안전재고', 1)}${th(f, 'expiry', '유효기간')}${th(f, 'received', '입고일')}${th(f, 'period', '사용기간', 1)}${th(f, 'next', '청구 예정일')}${th(f, 'cases', '남은 건수', 1)}${th(f, 'left', '예상 일수', 1)}${th(f, 'loc', '보관 위치')}</tr></thead><tbody>
      ${list.slice(0, f.limit).map(v => { const s = v.src; return html`<tr data-act="open" data-id="${v.id}"><td>${tag(v.level, v.label)}</td><td>${v.group}</td><td><button class="nm">${v.name}</button></td>${td(stockText(v), 'num')}${td(q(s.safety, s.unit), 'num')}${td(expiryText(v))}${td(s.receivedAt)}${td(s.periodDays && HM.fmt(s.periodDays) + '일', 'num')}${td(v.due)}${td(v.casesLeft == null ? null : HM.fmt(v.casesLeft) + '건', 'num')}${td(v.daysLeft == null ? null : '약 ' + HM.fmt(v.daysLeft) + '일', 'num')}${td(s.location)}</tr>`; })}</tbody></table></div>${more(list.length, f.limit)}`;
  }
  V.stock = () => {
    const items = all.filter(v => v.type === 'item'), f = ui.stock;
    if (!items.length) return html`<div class="box">${firstRun()}</div>`;
    return html`<div class="cols two">${treeBox(f, items)}<section class="box"><div class="bar"><h2>재고 품목</h2><span class="sp"></span>${boss ? AD.btn('aItem', '품목 추가') : ''}<button class="btn" data-act="dl" data-what="stock" data-ext="xlsx">엑셀 내려받기</button><button class="btn" data-act="in">입고 기록</button><button class="btn p" data-act="case">처방 건수 입력</button></div>
      <div class="tool"><input type="search" data-in="q" value="${f.q}" placeholder="품목, 분류, 위치로 찾기" aria-label="품목 찾기"></div><div id="grid">${stockTable()}</div><p class="hint">소독물품의 현재재고는 '지금 쓸 수 있는 수량 / 전체 수량'입니다. 줄을 누르면 유효기간별 수량이 나옵니다.</p></section></div>`;
  };

  /* ---------- 소독물품 ---------- */
  V.sterile = () => {
    const list = all.filter(v => v.sterile).sort((a, b) => a.name.localeCompare(b.name, 'ko'));
    if (!list.length) return html`<div class="box">${empty('소독물품이 없습니다', "품목의 관리방법을 '소독 후 재사용'으로 정하면 여기에서 사용, 소독으로 내림, 소독 완료를 기록할 수 있습니다.", html`<a class="btn p" href="#file">엑셀 올리기</a>`)}</div>`;
    const logs = HM.sortedLogs(HM.state).filter(l => l.at.slice(0, 10) === day && ['use', 'case', 'send', 'done', 'in'].indexOf(l.type) >= 0 && list.some(v => v.id === l.itemId));
    return html`<section class="box"><div class="bar"><h2>소독물품이 지금 있는 곳</h2></div>${list.map(v => {
      const t = today(v.id), u = v.src.unit, f = v.flags.find(x => x.key === 'expiry');
      return html`<article class="set"><div><h3>${v.name}</h3><p>${v.src.location || v.group}</p><div class="tagline">${v.flags.map(x => tag(x.level, x.label))}</div></div>
        <div><p>전체 <b class="n" style="color:var(--ink)">${q(v.total, u)}</b></p>${flow(v)}</div>
        <div class="today n"><p>오늘 <b>${HM.fmt(t.use)}${u}</b> 사용, <b>${HM.fmt(t.send)}${u}</b> 소독으로 내림${t.done ? html`, <b>${HM.fmt(t.done)}${u}</b> 소독 완료` : ''}</p><p>가장 가까운 유효기간 ${v.expiry ? html`<b>${v.expiry}</b> ${HM.leftText(HM.diffDays(day, v.expiry))}` : '없음'}</p></div>
        <div class="acts">${sterileBtns(v)}${f && v.expired ? html`<button class="btn" data-act="sAgain" data-id="${v.id}">기간 지난 것 다시 소독</button>` : ''}</div></article>`;
    })}</section>
    <section class="box"><div class="bar"><h2>오늘 기록</h2></div>${logs.length ? logTable(logs) : empty('오늘 기록이 없습니다', '사용하거나 소독으로 내린 뒤 [사용·내림 기록]을 눌러 적어 주세요.')}</section>`;
  };

  /* ---------- 장비 소모품 ---------- */
  V.part = () => {
    const parts = all.filter(v => v.type === 'part');
    if (!parts.length) return html`<div class="box">${empty('등록된 장비 소모품이 없습니다', '장비 이름, 소모품 이름, 교체한 날짜를 엑셀에 적어 올리면 한꺼번에 등록됩니다.', html`<a class="btn p" href="#file">엑셀 올리기</a><button class="btn" data-act="aPart">장비·소모품 추가</button><button class="btn" data-act="tpl" data-kind="part">교체 이력 양식 내려받기</button>`)}</div>`;
    const reps = [].concat.apply([], parts.map(v => v.hist.map(r => ({ r: r, v: v })))).sort((a, b) => a.r.date < b.r.date ? 1 : -1);
    return html`<section class="box"><div class="bar"><h2>다음 교체 예정</h2><span class="sp"></span>${boss ? AD.btn('aPart', '장비·소모품 추가') : ''}<button class="btn p" data-act="rep">교체 기록</button></div><div class="scroll"><table><thead><tr><th>상태</th><th>장비명</th><th>소모품명</th><th>설치 위치</th><th>최근 교체일</th><th class="num">교체 주기</th><th>계산 기준</th><th>다음 예상 교체일</th><th class="num">남은 기간</th></tr></thead><tbody>
      ${parts.map(v => html`<tr data-act="open" data-id="${v.id}"><td>${tag(v.level, v.label)}</td><td>${v.group}</td><td><button class="nm">${v.name}</button></td>${td(v.src.location)}${td(v.hist.length ? v.hist[0].date : null)}<td class="num">${HM.fmt(v.cycle)}일</td>${td(!v.hist.length ? null : v.byAvg ? v.count + '회 교체 평균' : '기본 권장 주기')}${td(v.next)}${td(v.days == null ? null : v.isOk ? HM.leftText(v.days) : html`<b>${HM.leftText(v.days)}</b>`, 'num')}</tr>`)}</tbody></table></div></section>
      <section class="box"><div class="bar"><h2>교체 이력 ${reps.length}건</h2><span class="sp"></span><button class="btn" data-act="dl" data-what="part" data-ext="xlsx">엑셀 내려받기</button></div>${reps.length ? html`<div class="scroll"><table><thead><tr><th>교체일</th><th>장비명</th><th>소모품명</th><th>담당자</th><th>비고</th>${boss ? html`<th></th>` : ''}</tr></thead><tbody>${reps.slice(0, 500).map(x => html`<tr><td>${x.r.date}</td><td>${x.v.group}</td><td>${x.v.name}</td>${td(x.r.by)}${td(x.r.memo, 'wrap')}${boss ? AD.repBtns(x.r) : ''}</tr>`)}</tbody></table></div>` : empty('교체 기록이 없습니다', '엑셀로 지난 기록을 올릴 수 있습니다.')}</section>`;
  };

  /* ---------- 입고와 소모 기록 ---------- */
  function logTable(list) {
    return html`<div class="scroll"><table><thead><tr><th>날짜와 시각</th><th>내용</th><th>품목명</th><th class="num">수량</th><th class="num">남은 재고</th><th>담당자</th><th>비고</th></tr></thead><tbody>
      ${list.map(l => html`<tr><td>${l.at}</td><td>${HM.LOG[l.type]}</td><td>${l.itemName}</td><td class="num">${HM.fmt(l.qty)} ${l.unit}</td>${td(l.after == null ? null : HM.fmt(l.after), 'num')}${td(l.by)}${td(l.memo, 'wrap')}</tr>`)}</tbody></table></div>`;
  }
  V.log = () => {
    const logs = HM.sortedLogs(HM.state), f = ui.log, list = f.type === 'all' ? logs : logs.filter(l => l.type === f.type);
    if (!logs.length) return html`<div class="box">${empty('아직 기록이 없습니다', '사용, 소독, 입고를 기록하면 날짜순으로 여기에 쌓입니다.')}</div>`;
    return html`<section class="box"><div class="bar"><h2>입고와 소모 기록</h2><select data-in="logType" aria-label="내용 고르기"><option value="all">모든 내용</option>${Object.keys(HM.LOG).filter(k => logs.some(l => l.type === k)).map(k => html`<option value="${k}" ${f.type === k ? new Safe('selected') : ''}>${HM.LOG[k]}</option>`)}</select><span class="sp"></span><button class="btn" data-act="dl" data-what="log" data-ext="xlsx">엑셀 내려받기</button></div>${list.length ? logTable(list.slice(0, f.limit)) : empty('해당하는 기록이 없습니다', '다른 내용을 골라 보세요.')}${more(list.length, f.limit)}</section>`;
  };

  /* ---------- 청구 목록 ---------- */
  V.claim = () => {
    const list = HM.claims(HM.state, day);
    if (!list.length) return html`<div class="box">${empty('청구할 품목이 없습니다', '안전재고 이하로 내려가거나 사용기간이 끝나 가는 품목이 생기면 여기에 모입니다.')}</div>`;
    return html`<section class="box"><div class="bar"><h2>청구할 품목 ${list.length}건</h2><span class="sp"></span><button class="btn" data-act="dl" data-what="claim" data-ext="csv">CSV 내려받기</button><button class="btn p" data-act="dl" data-what="claim" data-ext="xlsx">엑셀 내려받기</button></div><div class="scroll"><table><thead><tr><th>상태</th><th>구분</th><th>분류</th><th>품목명</th><th class="num">쓸 수 있는 재고</th><th class="num">안전재고</th><th class="num">부족 수량</th><th>청구 이유</th><th>청구 예정일</th><th>보관 위치</th><th></th></tr></thead><tbody>
      ${list.map(v => { const s = v.src, f = v.flags.find(x => x.key === 'claim'); return html`<tr data-act="open" data-id="${v.id}"><td>${tag(f.level, f.label)}</td><td>${HM.KIND[s.kind]}</td><td>${v.group}</td><td><button class="nm">${v.name}</button></td><td class="num"><b>${q(v.usable, s.unit)}</b></td><td class="num">${q(s.safety, s.unit)}</td><td class="num">${q(v.lack, s.unit)}</td><td>${f.text}</td>${td(v.due)}${td(s.location)}<td class="num"><button class="btn" data-act="in" data-id="${v.id}">입고 기록</button></td></tr>`; })}</tbody></table></div></section>`;
  };

  /* ---------- 엑셀과 백업 ---------- */
  V.file = () => {
    const s = HM.state, u = HM.lastUndo();
    const row = (what, label, n) => html`<tr><td>${label}</td><td class="num">${HM.fmt(n)}건</td><td><div class="row"><button class="btn" data-act="dl" data-what="${what}" data-ext="xlsx" aria-label="${label} 엑셀로 내려받기">엑셀</button><button class="btn" data-act="dl" data-what="${what}" data-ext="csv" aria-label="${label} CSV로 내려받기">CSV</button></div></td></tr>`;
    return html`${sampleNote()}<div class="xl"><div class="stack">
      <section class="box"><div class="bar"><h2>엑셀 올리기</h2></div><div class="pad">
        <p>쓰시던 엑셀 파일을 그대로 올려도 됩니다. 제목 줄을 찾아 알맞은 칸에 맞추고, 등록하기 전에 무엇이 바뀌는지 먼저 보여 드립니다.${boss ? '' : ' 올리기와 복원은 관리자 비밀번호가 필요합니다.'}</p>
        <div class="drop" id="drop"><strong>엑셀 파일을 여기에 끌어다 놓으세요</strong><span>.xlsx 또는 .csv 파일</span><button class="btn p" data-act="choose">파일 고르기</button><input type="file" id="file" accept=".xlsx,.csv,.txt,.tsv,.xls" hidden></div>
        ${ui.fileErr ? html`<p class="err" role="alert">${ui.fileErr}</p>` : ''}
        <div><p class="lab">새로 적으신다면 양식을 받아 주세요</p><div class="row" style="margin-top:6px"><button class="btn" data-act="tpl" data-kind="item">재고 양식</button><button class="btn" data-act="tpl" data-kind="part">장비 교체 이력 양식</button></div></div></div></section></div>
      <div class="stack"><section class="box"><div class="bar"><h2>내려받기</h2></div><table><tbody>${row('stock', '현재 재고', s.items.length)}${row('claim', '청구 목록', HM.claims(s, day).length)}${row('part', '장비 소모품 교체 이력', s.replacements.length)}${row('log', '입고와 소모 기록', s.logs.length)}</tbody></table><p class="hint">현재 재고와 교체 이력은 내려받아 고친 뒤 그대로 다시 올릴 수 있습니다.</p></section>
      <section class="box"><div class="bar"><h2>백업과 복원</h2></div><div class="pad"><p>자료는 이 PC의 이 브라우저에만 저장됩니다. PC를 바꾸거나 인터넷 기록을 지우면 사라지니, 일주일에 한 번은 백업 파일을 받아 두세요.</p>
        <div class="row"><button class="btn p" data-act="backup">백업 파일 내려받기</button><button class="btn" data-act="restore">백업 파일로 복원하기</button><input type="file" id="json" accept=".json,application/json" hidden></div>
        ${u ? html`<div class="row"><button class="btn" data-act="undoBig">${u.label} 하기 전으로 되돌리기</button><span class="n">${u.at}에 바뀜</span></div>` : ''}<p class="n">저장 공간 ${Math.max(1, Math.round(HM.usage() * 100))}% 사용</p></div></section></div></div>`;
  };

  /* ---------- 전체 그리기 ---------- */
  function render() {
    collect();
    const s = HM.state, claims = all.filter(v => has(v, 'claim')).length, act = document.activeElement, keep = act && act.dataset && act.dataset.act ? [act.dataset.act, act.dataset.id || act.dataset.cat || act.dataset.tab || act.dataset.key] : null;
    const old = s.backupAt ? HM.diffDays(s.backupAt.slice(0, 10), day) : null;
    show($('app'), html`<header class="${boss ? 'on' : ''}"><b>병원 물품관리</b><nav aria-label="메뉴">${VIEWS.filter(v => boss || v[0] !== 'admin').map(([k, label]) => html`<a href="#${k}" ${ui.view === k ? html`aria-current="page"` : ''}>${label}${k === 'claim' && claims ? html`<span class="cnt n">${claims}</span>` : ''}</a>`)}</nav><div class="me n"><span>${day} (${HM.weekday(day)})</span>${boss ? html`<b class="chipb">관리자 모드</b><button data-act="bossOff">끝내기</button>` : html`<button data-act="bossOn">관리자 모드</button>`}</div></header>
      ${HM.saveError ? html`<div class="stop" role="alert">${HM.saveError}</div>` : ''}<main><h1 class="sr">${VIEWS.find(v => v[0] === ui.view)[1]}</h1>${V[ui.view]()}</main>
      <footer class="n"><span>${HM.saveError ? '저장 안 됨' : '이 PC에 자동 저장됨'}</span><span>마지막 저장 ${s.savedAt || '없음'}</span><span class="${!s.sample && (old == null || old > 7) ? 'bad' : ''}">${s.backupAt ? '마지막 백업 ' + s.backupAt.slice(0, 10) + (old > 7 ? ', ' + old + '일 지남' : '') : '아직 백업하지 않음'}</span><span>${boss ? '관리자 모드, ' + IDLE + '분 동안 쓰지 않으면 잠깁니다' : '일반 사용자 모드'}</span></footer>`);
    if (keep && document.activeElement === document.body) {
      const el = Array.prototype.find.call(document.querySelectorAll('[data-act="' + keep[0] + '"]'), e => (e.dataset.id || e.dataset.cat || e.dataset.tab || e.dataset.key) === keep[1]);
      if (el) (el.matches('tr') ? el.querySelector('button') || el : el).focus({ preventScroll: true });
    }
  }
  const drawGrid = () => { const g = $('grid'); if (g) show(g, ui.view === 'admin' ? AD.itemTable() : ui.view === 'stock' ? stockTable() : dashTable()); };
  const F = () => ui.view === 'admin' ? ui.admin : ui.view === 'stock' ? ui.stock : ui.dash;

  /* ---------- 내려받기 ---------- */
  function save(name, data, type) {
    const a = document.createElement('a'), url = URL.createObjectURL(new Blob([data], { type: type }));
    a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  const XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
  const DL = { stock: '현재재고', claim: '청구목록', part: '장비소모품_교체이력', log: '입고와소모기록' };
  function download(what, ext) {
    const t = HM.tables[what](HM.state, day);
    if (!t.rows.length) return toast('내려받을 내용이 없습니다', { bad: true });
    const name = DL[what] + '_' + day + '.' + ext;
    save(name, ext === 'csv' ? HM.writeCsv(t) : HM.writeXlsx([t]), ext === 'csv' ? 'text/csv;charset=utf-8' : XLSX);
    toast(name + ' 파일을 내려받았습니다');
  }

  /* ---------- 파일 올리기 ---------- */
  function takeFile(file) {
    ui.fileErr = '';
    const fail = m => { ui.fileErr = m; render(); toast('파일을 열지 못했습니다', { bad: true }); };
    file.arrayBuffer().then(buf => {
      const book = HM.readTable(file.name, new Uint8Array(buf)), g = HM.guess(book);
      if (!book.sheets.some(s => s.rows.some(r => r && r.length))) throw Object.assign(new Error('파일에 내용이 없습니다.'), { friendly: true });
      imp = { name: file.name, book: book, sheet: g.sheet, kind: g.kind, header: g.det.header, map: g.det.map, skipOld: false, wipe: false, open: !g.det.complete };
      if (HM.state.sample) { const p = planNow(); imp.wipe = p.count.update + p.count.same === 0; }   // 예시와 겹치지 않는 새 파일이면 예시를 지우고 올리는 것을 기본으로
      drawImport();
    }).catch(e => fail(e.friendly ? e.message : '파일을 읽지 못했습니다. 엑셀에서 열어 다시 저장한 뒤 올려 주세요.'));
  }
  const blank = () => Object.assign(HM.empty(), { settings: HM.state.settings });
  const planNow = () => HM.plan(imp.kind, imp.book.sheets[imp.sheet].rows, imp.header, imp.map, imp.wipe ? blank() : HM.state);
  const ST = { new: ['ok', '새로 등록'], update: ['warn', '내용 바뀜'], same: ['none', '그대로'], error: ['danger', '오류'] };
  function drawImport() {
    const fields = HM.FIELDS[imp.kind], rows = imp.book.sheets[imp.sheet].rows, head = rows[imp.header] || [], miss = fields.filter(f => f.req && imp.map[f.key] == null);
    const width = rows.reduce((m, r) => r ? Math.max(m, r.length) : m, 0), names = [];
    for (let c = 0; c < width; c++) { const h = head[c]; names.push(h == null ? (c + 1) + '번째 칸' : String(h.date || h)); }
    const p = imp.plan = miss.length ? null : planNow();
    const go = p ? p.changes.filter(c => !(imp.skipOld && c.kind === 'update')).length : 0;
    const order = { error: 0, new: 1, update: 1, same: 2 };
    const list = p ? p.lines.slice().sort((a, b) => order[a.status] - order[b.status] || a.row - b.row) : [];
    const opt = (v, label, on) => html`<option value="${v}" ${on ? new Safe('selected') : ''}>${label}</option>`;
    const keepTop = $('dlg').querySelector('.db') ? $('dlg').querySelector('.db').scrollTop : 0;
    openDlg('올리기 전에 확인해 주세요', html`
      <div class="row"><b>${imp.name}</b><span class="sp"></span><label>종류 <select data-in="iKind">${opt('item', '재고 품목', imp.kind === 'item')}${opt('part', '장비 소모품 교체 이력', imp.kind === 'part')}</select></label>
        ${imp.book.sheets.length > 1 ? html`<label>시트 <select data-in="iSheet">${imp.book.sheets.map((s, i) => opt(i, s.name, i === imp.sheet))}</select></label>` : ''}</div>
      ${miss.length ? html`<p class="err" role="alert">${miss.map(f => f.title).join(', ')} 칸을 찾지 못했습니다. 아래에서 파일의 어느 칸인지 골라 주세요.</p>` : ''}
      <details ${imp.open || miss.length ? new Safe('open') : ''}><summary>칸 맞추기 (${Object.keys(imp.map).length}개 맞춤)</summary><div class="maps">
        <div class="field"><label for="iHead">제목 줄</label><select id="iHead" data-in="iHead">${rows.slice(0, 40).map((r, i) => r && r.length ? opt(i, (i + 1) + '행: ' + r.filter(x => x != null).slice(0, 3).map(x => x.date || x).join(', ').slice(0, 24), i === imp.header) : '')}</select></div>
        ${fields.map(f => html`<div class="field"><label for="m-${f.key}">${f.title}${f.req ? ' (꼭 필요)' : ''}</label><select id="m-${f.key}" data-in="iMap" data-key="${f.key}">${opt('', '없음', imp.map[f.key] == null)}${names.map((n, c) => opt(c, n, imp.map[f.key] === c))}</select></div>`)}</div></details>
      ${p ? html`<div class="chips n">${[['new', '새로 등록'], ['update', '내용 바뀜'], ['same', '그대로'], ['error', '오류로 뺌']].map(([k, l]) => html`<span class="chip"><i class="dot" style="--c:${{ new: 'var(--ok)', update: 'var(--warn)', same: '#8D9DAD', error: 'var(--dang)' }[k]}"></i>${l}<b>${p.count[k]}</b>줄</span>`)}</div>
        ${HM.state.sample ? html`<label class="check"><input type="checkbox" data-in="iWipe" ${imp.wipe ? new Safe('checked') : ''}><span>예시 자료를 모두 지우고 이 파일만 넣기</span></label>` : ''}
        ${p.count.update ? html`<label class="check"><input type="checkbox" data-in="iSkip" ${imp.skipOld ? new Safe('checked') : ''}><span>이미 등록된 것은 바꾸지 않고 새 것만 넣기</span></label>` : ''}
        ${p.lines.length ? html`<div class="prev"><table><thead><tr><th class="num">행</th><th>결과</th><th>${imp.kind === 'part' ? '장비와 소모품' : '품목명'}</th><th class="${imp.kind === 'part' ? '' : 'num'}">${imp.kind === 'part' ? '교체일' : '현재재고'}</th>${imp.kind === 'item' ? html`<th>유효기간</th>` : ''}<th>알림</th></tr></thead><tbody>${list.slice(0, 300).map(l => html`<tr><td class="num">${l.row}</td><td>${tag(ST[l.status][0], ST[l.status][1])}</td>${td(l.name)}${imp.kind === 'part' ? td(l.r.val.date) : [td(l.diff && l.diff.from != null && l.diff.from !== l.diff.to ? html`${HM.fmt(l.diff.from)} → <b>${q(l.diff.to, l.diff.unit)}</b>` : l.r.has.qty ? HM.fmt(l.r.val.qty) : null, 'num'), td(l.r.val.expiry)]}${td(l.msgs.join('. '), 'wrap')}</tr>`)}</tbody></table></div>${list.length > 300 ? html`<p>${HM.fmt(list.length)}줄 가운데 300줄만 보여 줍니다. 등록은 모두 됩니다.</p>` : ''}` : html`<p class="err">제목 줄 아래에 내용이 없습니다. 품목을 적은 뒤 다시 올려 주세요.</p>`}` : ''}`,
      html`<button class="btn" data-act="closeDlg">취소</button><button class="btn p" data-act="doImport" ${go ? '' : new Safe('disabled')}>${go ? HM.fmt(go) + '건 등록하기' : '등록할 내용이 없습니다'}</button>`, true);
    $('dlg').querySelector('.db').scrollTop = keepTop;
  }

  /* ---------- 기록 창 (입고, 처방 건수, 사용·폐기, 소독, 교체) ----------
     form.run()은 지금 적힌 값으로 계산한 결과를 돌려주거나, 까닭을 담은 오류를 낸다 */
  const view = id => all.find(v => v.id === id);
  const val = id => $(id).value;
  const iv = it => HM.itemView(it, day, HM.state.settings, used);
  const live = id => { const it = HM.state.items.find(i => i.id === id); if (!it) throw new Error('품목을 골라 주세요'); return it; };
  const stepper = (id, label, v, max, help, any) => html`<div class="field"><label for="${id}">${label}</label><div class="step"><button type="button" data-act="step" data-for="${id}" data-d="-1" aria-label="${label} 하나 줄이기">−</button><input type="number" id="${id}" data-in="form" inputmode="${any ? 'decimal' : 'numeric'}" min="0" ${max == null ? '' : html`max="${max}"`} step="${any ? 'any' : '1'}" value="${v}"><button type="button" data-act="step" data-for="${id}" data-d="1" aria-label="${label} 하나 늘리기">+</button></div><small id="${id}-h">${help}</small></div>`;
  const dateField = (id, label, v, help, max) => html`<div class="field"><label for="${id}">${label}</label><input type="date" id="${id}" data-in="form" ${max ? html`max="${max}"` : ''} value="${v || ''}">${help == null ? '' : html`<small id="${id}-h">${help}</small>`}</div>`;
  const textField = (id, label, v, max) => html`<div class="field"><label for="${id}">${label}</label><input type="text" id="${id}" maxlength="${max}" value="${v || ''}" autocomplete="off"></div>`;
  const pwField = (id, label, help, enter) => html`<div class="field"><label for="${id}">${label}</label><input type="password" id="${id}" maxlength="60" autocomplete="off" ${enter ? html`data-enter="${enter}"` : ''}>${help ? html`<small>${help}</small>` : ''}</div>`;
  const arrow = (label, a, b) => a === b ? '' : html`<br>${label} ${a || '없음'} → <b>${b || '없음'}</b>`;
  /* 기록하기 전과 후에 달라지는 것만 보여 준다 */
  function diff(before, after) {
    const a = iv(before), b = iv(after), u = before.unit, n = (l, x, y) => arrow(l, q(x, u), q(y, u));
    return html`기록하면 이렇게 바뀝니다${a.sterile ? [n('지금 쓸 수 있음', a.usable, b.usable), n('사용 후 대기', a.used, b.used), n('소독 중', a.cssd, b.cssd)] : n('현재재고', a.shelf, b.shelf)}${a.casesLeft == null ? '' : arrow('남은 건수', HM.fmt(a.casesLeft) + '건', HM.fmt(b.casesLeft) + '건')}${arrow('청구 예정일', a.due, b.due)}${arrow('상태', a.label, b.label)}`;
  }
  let form = null;
  function openForm(f, title, body, focus, big) {
    form = f;
    openDlg(title, html`${body}${f.noBy ? '' : textField('sBy', '담당자 (안 적어도 됩니다)', ui.by, 40)}<p class="after n" id="sAfter"></p><p class="err" id="sErr" role="alert" hidden></p>`,
      html`<button class="btn" data-act="closeDlg">취소</button><button class="btn ${f.danger ? 'd' : 'p'}" data-act="saveForm">${f.ok || '기록하기'}</button>`, big);
    preview(); const el = $(focus); if (el) { el.focus(); if (el.select) el.select(); }
  }
  function preview() {
    $('sErr').hidden = true;
    try { show($('sAfter'), html`${form.run().show}`); } catch (x) { $('sAfter').textContent = x.message; }
  }
  function fail(msg) { const e = $('sErr'); e.textContent = msg; e.hidden = false; e.scrollIntoView({ block: 'nearest' }); }
  function saveForm() {
    let r; const by = form.noBy ? ui.by : val('sBy').trim();
    if (form.admin && !boss) return fail('관리자 모드가 끝났습니다. 다시 들어가 주세요');
    try { r = form.run(); } catch (x) { return fail(x.message); }
    ui.by = by; closeDlg();
    change(r.msg, s => {
      (r.items || []).forEach(x => { const i = s.items.findIndex(y => y.id === x.item.id); if (i < 0) throw new Error('품목을 찾을 수 없습니다'); s.items[i] = x.item; x.logs.forEach(l => HM.log(s, x.item, l, by)); });
      if (r.rep) s.replacements.push(Object.assign({ id: HM.uid('r'), by: by }, r.rep));
      if (r.apply) r.apply(s, by);
    }, { watch: true, keep: r.keep });
  }

  /* 입고. id가 없으면 품목부터 고른다 */
  function openIn(id) {
    const items = HM.state.items;
    if (!items.length) return toast('등록된 품목이 없습니다. 엑셀을 올리거나 관리자 모드에서 추가해 주세요', { bad: true });
    const f = { id: id || null, auto: true,
      fill() {
        const it = HM.state.items.find(i => i.id === f.id), st = it && it.manage === 'sterile';
        $('fPeriod').value = it && it.periodDays || ''; f.auto = true;
        $('fExp').value = st && it.sterileDays && HM.isDate(val('fDate')) ? HM.addDays(val('fDate'), it.sterileDays) : '';
        $('fQty-h').textContent = it ? '지금 재고 ' + q(HM.sumLots(it.lots), it.unit) : '품목을 먼저 골라 주세요';
      },
      on(el) {
        if (el.id === 'fItem') { const k = HM.key(el.value), it = HM.state.items.find(i => HM.key(i.name) === k), next = it ? it.id : null; if (next !== f.id) { f.id = next; f.fill(); } }
        if (el.id === 'fExp') f.auto = false;
        if (el.id === 'fDate' && f.auto && f.id) { const it = live(f.id); if (it.manage === 'sterile' && it.sterileDays && HM.isDate(el.value)) $('fExp').value = HM.addDays(el.value, it.sterileDays); }
      },
      run() {
        const it = live(f.id), exp = val('fExp'), r = HM.receive(it, { qty: val('fQty'), date: val('fDate'), expiry: exp, periodDays: val('fPeriod') }, HM.today());
        const dated = !exp && it.lots.some(l => l.expiry);
        return { items: [r], msg: it.name + ' ' + q(r.logs[0].qty, it.unit) + ' 입고를 기록했습니다', show: html`${diff(it, r.item)}${dated ? html`<br>유효기간을 비워 두면 이번에 들어온 것은 유효기간 알림이 뜨지 않습니다.` : ''}` };
      } };
    const v = id && view(id);
    openForm(f, v ? v.name + ' 입고 기록' : '입고 기록', html`${v ? '' : html`<div class="field"><label for="fItem">품목</label><input type="text" id="fItem" data-in="form" list="fItems" autocomplete="off" placeholder="이름을 몇 글자 적고 목록에서 고르세요"><datalist id="fItems">${items.map(i => html`<option value="${i.name}"></option>`)}</datalist><small>목록에 없는 새 품목은 관리자 모드에서 먼저 추가해 주세요</small></div>`}
      <div class="pair">${stepper('fQty', '입고 수량', '', null, '', true)}${dateField('fDate', '입고일', day, '오늘이거나 그 전 날짜', day)}${dateField('fExp', '유효기간', '', '포장에 적힌 날짜. 없으면 비워 두세요')}<div class="field"><label for="fPeriod">사용기간(일)</label><input type="number" id="fPeriod" data-in="form" min="0" step="1" inputmode="numeric"><small>입고일에 더해 청구 예정일을 구합니다</small></div></div>`, v ? 'fQty' : 'fItem');
    f.fill(); preview();
  }

  /* 처방·검사 건수. 여러 품목을 한 번에 적고, 적는 동안 남는 재고를 바로 보여 준다 */
  function openCase(id) {
    const list = all.filter(v => v.casesLeft != null).sort((a, b) => (b.id === id) - (a.id === id) || a.name.localeCompare(b.name, 'ko'));
    if (!list.length) return openDlg('처방 건수 입력', empty('건수로 줄어드는 품목이 없습니다', "관리자 모드에서 품목의 '1건당 소모량'을 적으면, 건수만 적어도 재고가 자동으로 줄어듭니다."), html`<button class="btn" data-act="closeDlg">닫기</button>`);
    const rowOf = el => document.querySelector('#fRows tr[data-row="' + el.dataset.id + '"]');
    const f = {
      on(el) {
        if (el.id === 'fFind') { const k = HM.key(el.value); document.querySelectorAll('#fRows tr').forEach(r => { r.hidden = HM.key(r.dataset.name).indexOf(k) < 0; }); return; }
        if (!el.dataset.id) return;
        const it = live(el.dataset.id), v = iv(it), n = el.value === '' ? 0 : Number(el.value), row = rowOf(el), left = HM.round(v.usable - n * it.perCase), good = Number.isInteger(n) && n >= 0;
        row.classList.toggle('over', !good || left < 0);
        show(row.querySelector('.r-left'), !good ? html`<b>0 이상의 숫자</b>` : left < 0 ? html`<b>${q(-left, it.unit)} 모자람</b>` : html`<b>${q(left, it.unit)}</b>`);
        show(row.querySelector('.r-case'), !good || left < 0 ? html`${HM.fmt(v.casesLeft)}건까지` : html`${HM.fmt(HM.maxCases(it, left))}건`);
      },
      run() {
        const items = [], total = [];
        document.querySelectorAll('#fRows input').forEach(el => {
          if (el.value === '' && !el.validity.badInput) return;
          if (Number(el.value) === 0 && el.value !== '') return;
          const it = live(el.dataset.id);
          try { items.push(HM.useCases(it, { cases: el.value, date: val('fDate') }, HM.today())); } catch (x) { throw new Error(it.name + ': ' + x.message); }
          total.push(it);
        });
        if (!items.length) throw new Error('건수를 적으면 남는 재고가 바로 계산됩니다');
        const now = items.filter((r, i) => iv(r.item).flags.some(x => x.key === 'claim') && !iv(total[i]).flags.some(x => x.key === 'claim')).map(r => r.item.name);
        return { items: items, msg: items.length === 1 ? total[0].name + ' ' + HM.fmt(items[0].logs[0].cases) + '건을 기록했습니다' : items.length + '개 품목의 건수를 기록했습니다',
          show: items.length === 1 ? diff(total[0], items[0].item) : html`${items.length}개 품목의 재고가 줄어듭니다${now.length ? html`<br>청구 필요로 바뀌는 품목: <b>${now.join(', ')}</b>` : ''}` };
      } };
    openForm(f, '처방·검사 건수 입력', html`<div class="pair">${dateField('fDate', '날짜', day, null, day)}${list.length > 8 ? html`<div class="field"><label for="fFind">품목 찾기</label><input type="search" id="fFind" data-in="form" autocomplete="off"></div>` : ''}</div>
      <div class="prev"><table id="fRows"><thead><tr><th>품목명</th><th class="num">1건당 소모량</th><th class="num">지금 재고</th><th class="num">건수</th><th class="num">기록 후 재고</th><th class="num">그 뒤 남은 건수</th></tr></thead><tbody>${list.map(v => html`<tr data-row="${v.id}" data-name="${v.name}"><td>${v.name}</td><td class="num">${q(v.src.perCase, v.src.unit)}</td><td class="num">${q(v.usable, v.src.unit)}</td><td class="num"><input type="number" class="cases" data-in="form" data-id="${v.id}" min="0" max="${v.casesLeft}" step="1" inputmode="numeric" aria-label="${v.name} 건수"></td><td class="num r-left">${q(v.usable, v.src.unit)}</td><td class="num r-case">${HM.fmt(v.casesLeft)}건</td></tr>`)}</tbody></table></div>`, null, true);
    const first = $('dlg').querySelector('.cases'); if (first) first.focus();
  }

  /* 사용과 폐기 (소모품) */
  function openTake(id, old) {
    const v = view(id); if (!v) return;
    const u = v.src.unit;
    const f = { on(el) { if (el.id === 'fOut') $('fWhy').disabled = !(Number(el.value) > 0); },
      run() {
        const it = live(id), r = HM.consume(it, { used: val('fUse'), discard: val('fOut'), reason: val('fWhy'), date: val('fDate') }, HM.today());
        return { items: [r], msg: it.name + ' ' + r.logs.map(l => q(Math.abs(l.qty), u) + ' ' + HM.LOG[l.type]).join(', ') + ' 기록을 남겼습니다', show: diff(it, r.item) };
      } };
    openForm(f, v.name + ' 사용·폐기 기록', html`<div class="pair">${stepper('fUse', '사용한 수량', 0, v.usable, '지금 쓸 수 있는 것 ' + q(v.usable, u), true)}${stepper('fOut', '폐기한 수량', old ? v.expired : 0, v.shelf, v.expired ? '유효기간 지난 것 ' + q(v.expired, u) + '부터 뺍니다' : '유효기간이 가까운 것부터 뺍니다', true)}
      <div class="field"><label for="fWhy">폐기한 이유</label><select id="fWhy" data-in="form">${['유효기간 지남', '파손이나 오염', '분실', '기타'].map((x, i) => html`<option ${i === (v.expired ? 0 : 1) ? new Safe('selected') : ''}>${x}</option>`)}</select></div>${dateField('fDate', '날짜', day, null, day)}</div>`, old ? 'fOut' : 'fUse');
    f.on($('fOut'));
  }

  /* 장비 소모품 교체 */
  function openReplace(id) {
    const parts = HM.state.parts;
    if (!parts.length) return toast('등록된 장비 소모품이 없습니다. 엑셀을 올리거나 관리자 모드에서 추가해 주세요', { bad: true });
    const groups = new Map(); parts.forEach(p => { if (!groups.has(p.equipment)) groups.set(p.equipment, []); groups.get(p.equipment).push(p); });
    const basis = v => v.cycle + '일 (' + (v.byAvg ? v.count + '회 교체 평균' : '기본 권장 주기') + ')';
    const f = { on() {}, run() {
      const s = HM.state, p = s.parts.find(x => x.id === val('fPart')); if (!p) throw new Error('교체한 소모품을 골라 주세요');
      const a = HM.partView(p, s.replacements, day, s.settings), date = val('fDate'); HM.checkReplace(a.hist, date, HM.today());
      const b = HM.partView(p, s.replacements.concat([{ partId: p.id, date: date }]), day, s.settings), prev = a.hist.find(r => r.date < date);
      return { rep: { partId: p.id, date: date, memo: val('fMemo').trim() }, msg: p.name + ' 교체를 기록했습니다. 다음 예상 교체일은 ' + b.next + '입니다',
        show: html`기록하면 이렇게 바뀝니다${prev ? html`<br>직전 교체일 ${prev.date}, 이번에 <b>${HM.fmt(HM.diffDays(prev.date, date))}일</b> 사용` : ''}${arrow('교체 주기', basis(a), basis(b))}${arrow('다음 예상 교체일', a.next, b.next)}<br>남은 기간 <b>${HM.leftText(b.days)}</b>` };
    } };
    openForm(f, '장비 소모품 교체 기록', html`<div class="field"><label for="fPart">교체한 소모품</label><select id="fPart" data-in="form"><option value="">골라 주세요</option>${Array.from(groups).map(([g, l]) => html`<optgroup label="${g}">${l.map(p => html`<option value="${p.id}" ${p.id === id ? new Safe('selected') : ''}>${g}, ${p.name}</option>`)}</optgroup>`)}</select></div>${dateField('fDate', '교체일', day, '오늘이거나 그 전 날짜', day)}${textField('fMemo', '비고 (안 적어도 됩니다)', '', 300)}`, id ? 'fDate' : 'fPart');
  }

  /* 소독물품 */
  function openUse(id) {
    const v = view(id); if (!v) return;
    const u = v.src.unit; let linked = true;
    openForm({
      on(el) { if (el.id === 'sSent') linked = false; if (el.id === 'sUsed' && linked) $('sSent').value = view(id).used + (parseInt(el.value, 10) || 0); },   // 보통 사용한 만큼 내리므로 같이 채운다
      run() { const it = live(id), r = HM.sterileUse(it, { used: val('sUsed'), sent: val('sSent') }, HM.today()); return { items: [r], msg: it.name + ' 사용·내림을 기록했습니다', show: diff(it, r.item) }; }
    }, v.name + ' 사용·내림 기록', html`<div>${flow(v)}</div><div class="pair">${stepper('sUsed', '오늘 사용한 개수', 0, v.usable, '지금 쓸 수 있는 것 ' + q(v.usable, u))}${stepper('sSent', '소독으로 내린 개수', v.used, v.used + v.usable, '사용 후 대기 중인 것 ' + q(v.used, u))}</div>`, 'sUsed');
  }
  function openDone(id) {
    const v = view(id); if (!v || !v.cssd) return;
    const sd = v.src.sterileDays; let auto = true;
    openForm({
      on(el) { if (el.id === 'sExp') auto = false; if (el.id === 'sDate' && auto && sd && HM.isDate(el.value)) $('sExp').value = HM.addDays(el.value, sd); },
      run() { const it = live(id), r = HM.sterileDone(it, { qty: val('sQty'), date: val('sDate'), expiry: val('sExp') }, HM.today()); return { items: [r], msg: it.name + ' 소독 완료를 기록했습니다', show: diff(it, r.item) }; }
    }, v.name + ' 소독 완료', html`<div>${flow(v)}</div>${stepper('sQty', '소독이 끝난 개수', v.cssd, v.cssd, '소독 중인 것 ' + q(v.cssd, v.src.unit))}<div class="pair">${dateField('sDate', '소독한 날', day, null, day)}${dateField('sExp', '새 유효기간', sd ? HM.addDays(day, sd) : '', sd ? '소독한 날부터 ' + sd + '일로 계산했습니다' : '포장에 적은 날짜를 골라 주세요')}</div>`, 'sQty');
  }

  const AD = HM.adminUI({ html, Safe, show, td, q, empty, more, noHit, textField, dateField, pwField, arrow, diff, iv, val, ui, openDlg, closeDlg, openForm, preview, fail, confirmBox, change, toast, render: () => render(), form: () => form, day: () => day });
  V.admin = () => boss ? AD.view() : AD.locked();

  /* ---------- 버튼 동작 ---------- */
  const A = {
    bossOn: () => login(() => { location.hash = '#admin'; }), login: doLogin, bossOff: () => lock('관리자 모드를 끝냈습니다'),
    pick: d => { ui.sel = d.id; render(); },
    open: d => { const v = view(d.id); if (v) openDlg('자세히 보기', detail(v), html`<button class="btn" data-act="closeDlg">닫기</button>`); },
    cat: d => { F().cat = d.cat; F().limit = PAGE; render(); },
    tab: d => { F().tab = d.tab; F().limit = PAGE; render(); },
    sort: d => { const f = F(), s = f.sort; f.sort = !s || s.key !== d.key ? { key: d.key, dir: 1 } : s.dir > 0 ? { key: d.key, dir: -1 } : null; render(); },
    more: () => { (ui.view === 'log' ? ui.log : F()).limit += 500; render(); },
    clearF: () => { Object.assign(F(), fresh()); render(); },
    closeDlg: closeDlg,
    dl: d => download(d.what, d.ext),
    tpl: d => { const n = (d.kind === 'item' ? '재고_양식' : '장비교체이력_양식') + '.xlsx'; save(n, HM.writeXlsx(HM.template(d.kind)), XLSX); toast(n + ' 파일을 내려받았습니다'); },
    choose: () => $('file').click(),
    restore: () => $('json').click(),
    backup: () => {
      try { HM.commit(s => { s.backupAt = HM.nowStamp(); }); } catch (e) { /* 저장이 막혀도 파일은 내보낸다 */ }
      const n = '병원물품관리_백업_' + HM.nowStamp().replace(' ', '_').replace(':', '') + '.json';
      save(n, HM.backupText(), 'application/json'); render(); toast(n + ' 파일을 내려받았습니다');
    },
    undoBig: () => { const u = HM.lastUndo(); if (!u) return; confirmBox({ title: '되돌릴까요?', body: u.at + '에 한 [' + u.label + '] 하기 전으로 돌아갑니다. 그 뒤에 적은 기록도 함께 사라집니다.', ok: '되돌리기', danger: true }).then(y => { if (!y) return; try { HM.applyUndo(); render(); toast('되돌렸습니다'); } catch (e) { toast(e.message, { bad: true }); } }); },
    sampleOff: () => confirmBox({ title: '예시를 지울까요?', body: '연습용 품목, 교체 이력, 기록이 모두 지워지고 빈 화면에서 시작합니다. 직접 올린 품목이 있으면 그것도 함께 지워집니다.', ok: '예시 지우기', danger: true }).then(y => { if (y) change('예시를 지웠습니다', HM.clearData, { keep: '예시 지우기' }); }),
    sampleOn: () => change('예시를 넣었습니다', () => { if (HM.state.items.length || HM.state.parts.length) throw new Error('이미 등록된 품목이 있습니다'); const st = HM.state.settings; HM.state = Object.assign(HM.sample(), { settings: st }); }),
    doImport: () => {
      const p = imp.plan, name = imp.name, skip = imp.skipOld, wipe = imp.wipe; let n = 0;
      closeDlg();
      const ok = change('', s => { if (wipe) HM.clearData(s); n = HM.applyPlan(s, p, skip, name); }, { keep: '엑셀 올리기', noUndo: true, quiet: true });
      if (ok) { ui.dash = fresh(); ui.stock = fresh(); location.hash = p.kind === 'part' ? '#part' : '#stock'; }
      $('toasts').textContent = '';
      if (ok) toast(HM.fmt(n) + '건을 등록했습니다' + (p.count.error ? '. 오류 ' + p.count.error + '줄은 뺐습니다' : ''));
    },
    sUse: d => openUse(d.id), sDone: d => openDone(d.id), saveForm: saveForm,
    'in': d => openIn(d.id), 'case': d => openCase(d.id), take: d => openTake(d.id), takeOld: d => openTake(d.id, true), rep: d => openReplace(d.id),
    sampleNew: () => confirmBox({ title: '예시를 처음으로 되돌릴까요?', body: '연습하면서 적은 내용을 지우고, 오늘 날짜에 맞춘 처음 예시로 바꿉니다.', ok: '되돌리기', danger: true }).then(y => { if (y) change('예시를 처음으로 되돌렸습니다', () => { const st = HM.state.settings; HM.state = Object.assign(HM.sample(), { settings: st }); }); }),
    sAgain: d => { const v = view(d.id); if (!v) return; confirmBox({ title: '다시 소독으로 내릴까요?', body: v.name + ' 가운데 유효기간이 지난 것(' + q(v.expired, v.src.unit) + ')을 소독 중으로 옮깁니다.', ok: '소독으로 내리기' }).then(y => { if (!y) return; closeDlg(); change('다시 소독으로 내렸습니다', s => { const i = s.items.findIndex(x => x.id === d.id), r = HM.sterileResend(s.items[i], HM.today()); s.items[i] = r.item; r.logs.forEach(l => HM.log(s, r.item, l, ui.by)); }); }); },
    step: d => { const el = $(d['for']); el.value = Math.min(el.max === '' ? Infinity : Number(el.max), Math.max(0, HM.round((Number(el.value) || 0) + Number(d.d)))); onForm(el); }
  };
  /* ---------- 관리자 모드 잠금 ----------
     비밀번호를 맞히면 이 창에서만 열리고, 새로 고치거나 오래 쓰지 않으면 다시 잠긴다 */
  let after = null;
  function login(next) {
    if (boss) return next && next();
    after = next || null;
    openDlg('관리자 비밀번호', html`${pwField('pw', '비밀번호', null, 'login')}<p class="err" id="sErr" role="alert" hidden></p><details><summary>비밀번호를 잊었다면</summary><p>[엑셀과 백업]에서 백업 파일을 받은 뒤, 다른 브라우저(크롬을 쓰셨다면 엣지)로 이 프로그램을 여세요. 거기에서는 처음 비밀번호로 들어가 백업을 복원할 수 있습니다.</p></details>`, html`<button class="btn" data-act="closeDlg">취소</button><button class="btn p" data-act="login">들어가기</button>`);
    $('pw').focus();
  }
  function doLogin() {
    try { HM.auth.check(val('pw')); } catch (x) { fail(x.message); $('pw').select(); return; }
    const next = after; after = null; boss = true; seen = Date.now(); closeDlg(); render(); if (next) next();
  }
  function lock(msg) {
    boss = false; after = null; imp = null;
    if ($('dlg').open && (!form || form.admin || !$('sAfter'))) closeDlg();
    if ($('ask').open) $('ask').close('no');
    if (ui.view === 'admin') location.hash = '#dash';
    render(); toast(msg);
  }
  const GATED = new Set(['choose', 'restore', 'undoBig', 'sampleOff', 'sampleNew', 'doImport'].concat(Object.keys(AD.actions)));
  Object.assign(A, AD.actions);
  const act = (b) => { const k = b.dataset.act, d = Object.assign({}, b.dataset); if (!A[k]) return; const go = () => { try { A[k](d, b); } catch (e) { toast(e.message, { bad: true }); } }; if (GATED.has(k)) login(go); else go(); };
  ['pointerdown', 'keydown', 'wheel'].forEach(n => document.addEventListener(n, () => { seen = Date.now(); }, { passive: true, capture: true }));
  setInterval(() => { if (boss && Date.now() - seen > IDLE * 60000) lock(IDLE + '분 동안 쓰지 않아 관리자 모드를 잠갔습니다'); }, 10000);

  const onForm = el => { form.on(el); preview(); };
  const reguess = () => { const d = HM.detect(imp.book.sheets[imp.sheet].rows, imp.kind); imp.header = d.header; imp.map = d.map; };
  const I = {
    q: el => { F().q = el.value; F().limit = PAGE; drawGrid(); },
    logType: el => { ui.log = { type: el.value, limit: PAGE }; render(); },
    form: onForm,
    iKind: el => { imp.kind = el.value; reguess(); drawImport(); },
    iSheet: el => { imp.sheet = +el.value; reguess(); drawImport(); },
    iHead: el => { imp.header = +el.value; imp.open = true; const r = imp.book.sheets[imp.sheet].rows, d = HM.detect([r[imp.header]], imp.kind); imp.map = d.map; drawImport(); },
    iMap: el => { const k = el.dataset.key; imp.open = true; if (el.value === '') delete imp.map[k]; else { Object.keys(imp.map).forEach(x => { if (imp.map[x] === +el.value) delete imp.map[x]; }); imp.map[k] = +el.value; } drawImport(); $('m-' + k).focus(); },
    iSkip: el => { imp.skipOld = el.checked; drawImport(); },
    iWipe: el => { imp.wipe = el.checked; drawImport(); }
  };
  document.addEventListener('click', e => { const b = e.target.closest('[data-act]'); if (b && !b.disabled) act(b); });
  document.addEventListener('input', e => { const k = e.target.dataset.in; if ((k === 'q' || k === 'form') && I[k]) I[k](e.target); });
  document.addEventListener('change', e => {
    const t = e.target, k = t.dataset.in;
    if (k && k !== 'q' && k !== 'form' && I[k]) return I[k](t);
    if (t.id === 'file' && t.files[0]) { const f = t.files[0]; t.value = ''; login(() => takeFile(f)); }
    if (t.id === 'json' && t.files[0]) { const f = t.files[0]; t.value = ''; login(() => restore(f)); }
  });
  $('dlg').addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.dataset.enter && !e.isComposing) { e.preventDefault(); A[e.target.dataset.enter](); } else if (e.key === 'Enter' && e.target.matches('.step input,.cases,#sBy,#fPeriod,#fMemo') && !e.isComposing) { e.preventDefault(); saveForm(); } });
  function restore(file) {
    file.arrayBuffer().then(b => {
      const s = HM.parseBackup(HM.decodeText(new Uint8Array(b)));
      return confirmBox({ title: '백업 파일로 복원할까요?', body: '지금 자료를 모두 지우고 아래 내용으로 바꿉니다.', ok: '복원하기', danger: true,
        more: html`<dl><dt>파일</dt><dd>${file.name}</dd><dt>백업한 때</dt><dd>${s.backupAt || s.savedAt || '알 수 없음'}</dd><dt>재고 품목</dt><dd>${s.items.length}건</dd><dt>교체 이력</dt><dd>${s.replacements.length}건</dd><dt>입고와 소모 기록</dt><dd>${s.logs.length}건</dd></dl>` })
        .then(y => { if (y) change('백업 파일로 복원했습니다', () => { HM.state = s; }, { keep: '백업 복원' }); });
    }).catch(e => { ui.fileErr = ''; toast(e.message, { bad: true }); });
  }
  /* 파일 끌어다 놓기. 다른 곳에 떨어뜨려도 화면이 파일로 바뀌지 않게 막는다 */
  ['dragover', 'drop'].forEach(n => document.addEventListener(n, e => {
    e.preventDefault(); const z = $('drop'); if (!z) return;
    const on = !!(e.target.closest && e.target.closest('#drop')); z.classList.toggle('over', n === 'dragover' && on);
    if (n === 'drop' && on && e.dataTransfer.files[0]) { const f = e.dataTransfer.files[0]; login(() => takeFile(f)); }
  }));
  document.addEventListener('dragleave', () => { const z = $('drop'); if (z) z.classList.remove('over'); });

  function route() { const k = location.hash.slice(1); ui.view = VIEWS.some(v => v[0] === k) ? k : 'dash'; ui.fileErr = ''; render(); root.scrollTo(0, 0); }
  root.addEventListener('hashchange', route);
  root.addEventListener('storage', e => { if (HM.isMainKey(e.key) && e.newValue) { HM.load(); if (!$('dlg').open) render(); } });   // 창을 두 개 열었을 때 서로 맞춘다
  setInterval(() => { if (HM.today() !== day && !$('dlg').open) render(); }, 30000);                                                 // 자정이 지나면 날짜를 새로 계산한다
  HM.load(); route();
})(window);
