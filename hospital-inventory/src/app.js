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
  const later = (name, step, cls) => html`<button class="btn later ${cls || ''}" aria-disabled="true" data-act="later" data-name="${name}" data-step="${step}">${name}<span>준비 중</span></button>`;

  const VIEWS = [['dash', '현황판'], ['stock', '재고'], ['sterile', '소독물품'], ['part', '장비 소모품'], ['log', '입고와 소모 기록'], ['claim', '청구 목록'], ['file', '엑셀과 백업']];
  const PAGE = 200;
  const fresh = () => ({ tab: 'all', cat: 'all', q: '', sort: null, limit: PAGE });
  const ui = { view: 'dash', dash: fresh(), stock: fresh(), sel: null, log: { type: 'all', limit: PAGE }, by: '', fileErr: '' };
  let day = HM.today(), all = [], imp = null, undoToast = null;

  /* ---------- 알림(Toast)과 확인 창(Confirm) ---------- */
  function toast(msg, opt) {
    opt = opt || {};
    const box = $('toasts'), t = document.createElement('div');
    t.className = 'toast' + (opt.bad ? ' bad' : '');
    show(t, html`${icon(opt.bad ? 'danger' : 'ok')}<span>${msg}</span>${opt.undo ? html`<button type="button">되돌리기</button>` : ''}`);
    const close = () => { t.remove(); if (undoToast === t) undoToast = null; };
    if (opt.undo) {
      if (undoToast) undoToast.remove();                 // 되돌리기는 가장 최근 일만 할 수 있다
      undoToast = t;
      t.querySelector('button').onclick = () => { opt.undo(); close(); render(); toast('되돌렸습니다'); };
    }
    box.appendChild(t);
    while (box.children.length > 3) box.firstChild.remove();
    setTimeout(close, opt.undo ? 10000 : opt.bad ? 7000 : 4000);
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
    d.className = big ? 'big' : '';
    d.setAttribute('aria-labelledby', 'dlgT');
    show(d, html`<div class="dh" id="dlgT">${title}</div><div class="db">${body}</div><div class="df">${foot}</div>`);
    if (!d.open) d.showModal();
  }
  const closeDlg = () => { if ($('dlg').open) $('dlg').close(); };
  function change(msg, fn, opt) {
    try { const undo = HM.commit(fn, opt && opt.keep); render(); toast(msg, { undo: opt && opt.noUndo ? null : undo }); if (HM.saveError) toast(HM.saveError, { bad: true }); return true; }
    catch (e) { toast(e.message, { bad: true }); render(); return false; }
  }

  /* ---------- 데이터 모으기 ---------- */
  function collect() {
    const s = HM.state;
    day = HM.today();
    all = s.items.map(i => HM.itemView(i, day, s.settings)).concat(s.parts.map(p => HM.partView(p, s.replacements, day, s.settings))).sort(HM.urgency);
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
    expiry: v => v.expiry, next: v => v.next, days: v => v.days, received: v => v.src.receivedAt || null, period: v => v.src.periodDays, per: v => v.src.perCase, loc: v => v.src.location || null
  };

  /* ---------- 공통 조각 ---------- */
  const empty = (title, text, btns) => html`<div class="empty"><h3>${title}</h3><p>${text}</p>${btns ? html`<div>${btns}</div>` : ''}</div>`;
  const firstRun = () => empty('등록된 품목이 없습니다', '쓰시던 엑셀 파일을 올리면 품목과 재고가 한꺼번에 등록됩니다. 처음이라면 양식을 먼저 받아 보세요.',
    html`<a class="btn p" href="#file">엑셀 올리기</a><button class="btn" data-act="tpl" data-kind="item">재고 양식 내려받기</button><button class="btn" data-act="sampleOn">예시 다시 보기</button>`);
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
    return html`<div class="alert ${bad ? '' : 'warn'}"><strong>${icon(bad ? 'danger' : 'warn')}확인할 항목 ${list.length}건</strong>
      ${list.slice(0, 4).map(v => html`<button class="go n" data-act="pick" data-id="${v.id}">${text(v)}</button>`)}${list.length > 4 ? html`<span>외 ${list.length - 4}건</span>` : ''}<a class="link" href="#claim">청구 목록 열기</a></div>`;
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
    HM.state.logs.forEach(l => { if (l.itemId === id && l.at.slice(0, 10) === day && l.type in t) t[l.type] += Math.abs(l.qty); });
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
      return html`<div class="card">${head}${due('다음 예상 교체일', v.next, lvl('replace'))}${dl([['기본 권장 주기', HM.fmt(v.cycle) + '일'], ['계산 기준', v.hist.length ? '최근 교체일 + 기본 권장 주기' : ''], ['비고', s.note]])}
        <div><h4>교체 이력</h4>${v.hist.length ? html`<table><thead><tr><th>교체일</th><th>담당</th></tr></thead><tbody>${v.hist.slice(0, 8).map(r => html`<tr><td>${r.date}</td>${td(r.by)}</tr>`)}</tbody></table>` : html`<p>아직 교체 기록이 없습니다.</p>`}</div><div class="acts">${later('교체 기록', 2, 'wide')}</div></div>`;
    }
    const logs = HM.sortedLogs(HM.state).filter(l => l.itemId === v.id).slice(0, 5);
    return html`<div class="card">${head}
      ${v.sterile ? html`<div><h4>지금 있는 곳 (전체 ${q(v.total, u)})</h4>${flow(v)}</div>` : ''}
      ${v.now ? html`<div class="due danger"><div><span>${v.lack ? '안전재고보다 ' + q(v.lack, u) + ' 적음' : '안전재고까지 내려옴'}</span><span>청구해 주세요</span></div><b>지금</b></div>` : ''}${v.sterile || lvl('expiry') ? due(v.sterile ? '가장 가까운 소독 유효기간' : '가장 가까운 유효기간', v.expiry, lvl('expiry')) : ''}${due('청구 예정일', v.due, v.now ? '' : lvl('claim'))}
      ${dl([[v.sterile ? '보관 중' : '현재재고', q(v.shelf, u)], ['안전재고', q(s.safety, u)], ['입고일', s.receivedAt], ['사용기간', s.periodDays && HM.fmt(s.periodDays) + '일'], ['1건당 소모량', s.perCase && q(s.perCase, u)], ['소독 유효일수', s.sterileDays && HM.fmt(s.sterileDays) + '일'], ['비고', s.note]])}
      ${s.lots.some(l => l.expiry) ? html`<div><h4>유효기간별 수량</h4><table><thead><tr><th>유효기간</th><th class="num">수량</th><th class="num">남은 기간</th></tr></thead><tbody>${s.lots.map(l => html`<tr>${td(l.expiry)}<td class="num">${q(l.qty, u)}</td>${l.expiry ? HM.isExpired(l, day) ? html`<td class="num"><span class="tag danger">${HM.leftText(HM.diffDays(day, l.expiry))}</span></td>` : td(HM.leftText(HM.diffDays(day, l.expiry)), 'num') : td(null, 'num')}</tr>`)}</tbody></table></div>` : ''}
      ${logs.length ? html`<div><h4>최근 기록</h4><table><tbody>${logs.map(l => html`<tr><td>${l.at.slice(5, 10)}</td><td>${HM.LOG[l.type]}</td><td class="num">${HM.fmt(l.qty)}</td></tr>`)}</tbody></table></div>` : ''}
      <div class="acts">${v.sterile ? sterileBtns(v) : [later('입고 기록', 2, 'wide'), s.perCase ? later('처방 건수 입력', 2, 'wide') : '']}${v.sterile && v.expired ? html`<button class="btn" data-act="sAgain" data-id="${v.id}">기간 지난 ${q(v.expired, u)} 다시 소독으로 내리기</button>` : ''}</div></div>`;
  }
  const sampleNote = () => HM.state.sample ? html`<div class="memo"><span>지금은 연습용 예시 자료가 들어 있습니다. 눌러 보며 익힌 뒤 지우고 시작하세요.</span><button class="btn" data-act="sampleOff">예시 지우고 시작하기</button></div>` : '';

  const V = {};
  V.dash = () => {
    if (!all.length) return html`<div class="box">${firstRun()}</div>`;
    const f = ui.dash;
    if (!all.some(v => v.id === ui.sel)) ui.sel = all[0].id;
    return html`${alertBar()}${sampleNote()}<div class="cols">${treeBox(f, all)}<div class="stack"><section class="box"><h2 class="sr">품목 현황</h2>${tabsBar(f, all)}
      <div class="tool"><input type="search" data-in="q" value="${f.q}" placeholder="품목, 장비, 위치로 찾기" aria-label="품목 찾기"><span class="sp"></span><a class="btn" href="#file">엑셀 올리기</a>${later('입고 기록', 2)}${later('처방 건수 입력', 2)}</div><div id="grid">${dashTable()}</div></section>${sterileToday()}</div>
      <aside class="box detail"><h2>선택한 품목</h2>${detail(all.find(v => v.id === ui.sel))}</aside></div>`;
  };

  /* ---------- 재고 ---------- */
  function stockTable() {
    const f = ui.stock, list = filtered(f, all.filter(v => v.type === 'item'));
    if (!list.length) return noHit();
    return html`<div class="scroll"><table><thead><tr>${th(f, 'level', '상태')}${th(f, 'group', '분류')}${th(f, 'name', '품목명')}${th(f, 'qty', '현재재고', 1)}${th(f, 'safety', '안전재고', 1)}${th(f, 'expiry', '유효기간')}${th(f, 'received', '입고일')}${th(f, 'period', '사용기간', 1)}${th(f, 'next', '청구 예정일')}${th(f, 'per', '1건당 소모', 1)}${th(f, 'loc', '보관 위치')}</tr></thead><tbody>
      ${list.slice(0, f.limit).map(v => { const s = v.src; return html`<tr data-act="open" data-id="${v.id}"><td>${tag(v.level, v.label)}</td><td>${v.group}</td><td><button class="nm">${v.name}</button></td>${td(stockText(v), 'num')}${td(q(s.safety, s.unit), 'num')}${td(expiryText(v))}${td(s.receivedAt)}${td(s.periodDays && HM.fmt(s.periodDays) + '일', 'num')}${td(v.due)}${td(s.perCase && q(s.perCase, s.unit), 'num')}${td(s.location)}</tr>`; })}</tbody></table></div>${more(list.length, f.limit)}`;
  }
  V.stock = () => {
    const items = all.filter(v => v.type === 'item'), f = ui.stock;
    if (!items.length) return html`<div class="box">${firstRun()}</div>`;
    return html`<div class="cols two">${treeBox(f, items)}<section class="box"><div class="bar"><h2>재고 품목</h2><span class="sp"></span><button class="btn" data-act="dl" data-what="stock" data-ext="xlsx">엑셀 내려받기</button>${later('입고 기록', 2)}</div>
      <div class="tool"><input type="search" data-in="q" value="${f.q}" placeholder="품목, 분류, 위치로 찾기" aria-label="품목 찾기"></div><div id="grid">${stockTable()}</div><p class="hint">소독물품의 현재재고는 '지금 쓸 수 있는 수량 / 전체 수량'입니다. 줄을 누르면 유효기간별 수량이 나옵니다.</p></section></div>`;
  };

  /* ---------- 소독물품 ---------- */
  V.sterile = () => {
    const list = all.filter(v => v.sterile).sort((a, b) => a.name.localeCompare(b.name, 'ko'));
    if (!list.length) return html`<div class="box">${empty('소독물품이 없습니다', "엑셀 양식의 '관리방법' 칸에 '소독 후 재사용'이라고 적어 올리면 여기에서 사용, 소독으로 내림, 소독 완료를 기록할 수 있습니다.", html`<a class="btn p" href="#file">엑셀 올리기</a>`)}</div>`;
    const logs = HM.sortedLogs(HM.state).filter(l => l.at.slice(0, 10) === day && ['use', 'send', 'done'].indexOf(l.type) >= 0 && list.some(v => v.id === l.itemId));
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
    if (!parts.length) return html`<div class="box">${empty('등록된 장비 소모품이 없습니다', '장비 이름, 소모품 이름, 교체한 날짜를 엑셀에 적어 올리면 한꺼번에 등록됩니다.', html`<a class="btn p" href="#file">엑셀 올리기</a><button class="btn" data-act="tpl" data-kind="part">교체 이력 양식 내려받기</button>`)}</div>`;
    const reps = [].concat.apply([], parts.map(v => v.hist.map(r => ({ r: r, v: v })))).sort((a, b) => a.r.date < b.r.date ? 1 : -1);
    return html`<section class="box"><div class="bar"><h2>다음 교체 예정</h2><span class="sp"></span>${later('교체 기록', 2)}</div><div class="scroll"><table><thead><tr><th>상태</th><th>장비명</th><th>소모품명</th><th>설치 위치</th><th>최근 교체일</th><th class="num">기본 권장 주기</th><th>다음 예상 교체일</th><th class="num">남은 기간</th></tr></thead><tbody>
      ${parts.map(v => html`<tr data-act="open" data-id="${v.id}"><td>${tag(v.level, v.label)}</td><td>${v.group}</td><td><button class="nm">${v.name}</button></td>${td(v.src.location)}${td(v.hist.length ? v.hist[0].date : null)}<td class="num">${HM.fmt(v.cycle)}일</td>${td(v.next)}${td(v.days == null ? null : HM.leftText(v.days), 'num')}</tr>`)}</tbody></table></div></section>
      <section class="box"><div class="bar"><h2>교체 이력 ${reps.length}건</h2><span class="sp"></span><button class="btn" data-act="dl" data-what="part" data-ext="xlsx">엑셀 내려받기</button></div>${reps.length ? html`<div class="scroll"><table><thead><tr><th>교체일</th><th>장비명</th><th>소모품명</th><th>담당자</th><th>비고</th></tr></thead><tbody>${reps.slice(0, 500).map(x => html`<tr><td>${x.r.date}</td><td>${x.v.group}</td><td>${x.v.name}</td>${td(x.r.by)}${td(x.r.memo, 'wrap')}</tr>`)}</tbody></table></div>` : empty('교체 기록이 없습니다', '엑셀로 지난 기록을 올릴 수 있습니다.')}</section>`;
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
    return html`<section class="box"><div class="bar"><h2>청구할 품목 ${list.length}건</h2><span class="sp"></span><button class="btn" data-act="dl" data-what="claim" data-ext="csv">CSV 내려받기</button><button class="btn p" data-act="dl" data-what="claim" data-ext="xlsx">엑셀 내려받기</button></div><div class="scroll"><table><thead><tr><th>상태</th><th>구분</th><th>분류</th><th>품목명</th><th class="num">쓸 수 있는 재고</th><th class="num">안전재고</th><th class="num">부족 수량</th><th>청구 이유</th><th>청구 예정일</th><th>보관 위치</th></tr></thead><tbody>
      ${list.map(v => { const s = v.src, f = v.flags.find(x => x.key === 'claim'); return html`<tr data-act="open" data-id="${v.id}"><td>${tag(f.level, f.label)}</td><td>${HM.KIND[s.kind]}</td><td>${v.group}</td><td><button class="nm">${v.name}</button></td><td class="num"><b>${q(v.usable, s.unit)}</b></td><td class="num">${q(s.safety, s.unit)}</td><td class="num">${q(v.lack, s.unit)}</td><td>${f.text}</td>${td(v.due)}${td(s.location)}</tr>`; })}</tbody></table></div></section>`;
  };

  /* ---------- 엑셀과 백업 ---------- */
  V.file = () => {
    const s = HM.state, u = HM.lastUndo();
    const row = (what, label, n) => html`<tr><td>${label}</td><td class="num">${HM.fmt(n)}건</td><td><div class="row"><button class="btn" data-act="dl" data-what="${what}" data-ext="xlsx" aria-label="${label} 엑셀로 내려받기">엑셀</button><button class="btn" data-act="dl" data-what="${what}" data-ext="csv" aria-label="${label} CSV로 내려받기">CSV</button></div></td></tr>`;
    return html`${sampleNote()}<div class="xl"><div class="stack">
      <section class="box"><div class="bar"><h2>엑셀 올리기</h2></div><div class="pad">
        <p>쓰시던 엑셀 파일을 그대로 올려도 됩니다. 제목 줄을 찾아 알맞은 칸에 맞추고, 등록하기 전에 무엇이 바뀌는지 먼저 보여 드립니다.</p>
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
    show($('app'), html`<header><b>병원 물품관리</b><nav aria-label="메뉴">${VIEWS.map(([k, label]) => html`<a href="#${k}" ${ui.view === k ? html`aria-current="page"` : ''}>${label}${k === 'claim' && claims ? html`<span class="cnt n">${claims}</span>` : ''}</a>`)}</nav><div class="me n"><span>${day} (${HM.weekday(day)})</span><button data-act="later" data-name="관리자 모드" data-step="3">관리자 모드</button></div></header>
      ${HM.saveError ? html`<div class="stop" role="alert">${HM.saveError}</div>` : ''}<main><h1 class="sr">${VIEWS.find(v => v[0] === ui.view)[1]}</h1>${V[ui.view]()}</main>
      <footer class="n"><span>${HM.saveError ? '저장 안 됨' : '이 PC에 자동 저장됨'}</span><span>마지막 저장 ${s.savedAt || '없음'}</span><span class="${!s.sample && (old == null || old > 7) ? 'bad' : ''}">${s.backupAt ? '마지막 백업 ' + s.backupAt.slice(0, 10) + (old > 7 ? ', ' + old + '일 지남' : '') : '아직 백업하지 않음'}</span><span>일반 사용자 모드</span></footer>`);
    if (keep && document.activeElement === document.body) {
      const el = Array.prototype.find.call(document.querySelectorAll('[data-act="' + keep[0] + '"]'), e => (e.dataset.id || e.dataset.cat || e.dataset.tab || e.dataset.key) === keep[1]);
      if (el) (el.matches('tr') ? el.querySelector('button') || el : el).focus({ preventScroll: true });
    }
  }
  const drawGrid = () => { const g = $('grid'); if (g) show(g, ui.view === 'stock' ? stockTable() : dashTable()); };
  const F = () => ui.view === 'stock' ? ui.stock : ui.dash;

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

  /* ---------- 소독 기록 창 ---------- */
  const view = id => all.find(v => v.id === id);
  const stepper = (id, label, val, max, help) => html`<div class="field"><label for="${id}">${label}</label><div class="step"><button type="button" data-act="step" data-for="${id}" data-d="-1" aria-label="${label} 하나 줄이기">−</button><input type="number" id="${id}" data-in="sterile" inputmode="numeric" min="0" max="${max}" step="1" value="${val}"><button type="button" data-act="step" data-for="${id}" data-d="1" aria-label="${label} 하나 늘리기">+</button></div><small>${help}</small></div>`;
  const byField = () => html`<div class="field"><label for="sBy">담당자 (안 적어도 됩니다)</label><input type="text" id="sBy" maxlength="40" value="${ui.by}" autocomplete="off"></div>`;
  let form = null;
  function openUse(id) {
    const v = view(id); if (!v) return;
    form = { kind: 'use', id: id, linked: true };
    const u = v.src.unit;
    openDlg(v.name + ' 사용·내림 기록', html`<div>${flow(v)}</div><div class="pair">${stepper('sUsed', '오늘 사용한 개수', 0, v.usable, '지금 쓸 수 있는 것 ' + q(v.usable, u))}${stepper('sSent', '소독으로 내린 개수', v.used, v.used + v.usable, '사용 후 대기 중인 것 ' + q(v.used, u))}</div>${byField()}<p class="after n" id="sAfter"></p><p class="err" id="sErr" role="alert" hidden></p>`,
      html`<button class="btn" data-act="closeDlg">취소</button><button class="btn p" data-act="saveSterile">기록하기</button>`);
    preview(); $('sUsed').select();
  }
  function openDone(id) {
    const v = view(id); if (!v || !v.cssd) return;
    form = { kind: 'done', id: id, auto: true };
    const sd = v.src.sterileDays;
    openDlg(v.name + ' 소독 완료', html`<div>${flow(v)}</div>${stepper('sQty', '소독이 끝난 개수', v.cssd, v.cssd, '소독 중인 것 ' + q(v.cssd, v.src.unit))}
      <div class="pair"><div class="field"><label for="sDate">소독한 날</label><input type="date" id="sDate" data-in="sterile" max="${day}" value="${day}"></div><div class="field"><label for="sExp">새 유효기간</label><input type="date" id="sExp" data-in="sterile" value="${sd ? HM.addDays(day, sd) : ''}"><small>${sd ? '소독한 날부터 ' + sd + '일로 계산했습니다' : '포장에 적은 날짜를 골라 주세요'}</small></div></div>${byField()}<p class="after n" id="sAfter"></p><p class="err" id="sErr" role="alert" hidden></p>`,
      html`<button class="btn" data-act="closeDlg">취소</button><button class="btn p" data-act="saveSterile">기록하기</button>`);
    preview(); $('sQty').select();
  }
  const run = it => form.kind === 'use' ? HM.sterileUse(it, { used: $('sUsed').value, sent: $('sSent').value }, HM.today()) : HM.sterileDone(it, { qty: $('sQty').value, date: $('sDate').value, expiry: $('sExp').value }, HM.today());
  function preview() {
    const v = view(form.id), e = $('sErr'), u = v.src.unit; e.hidden = true;
    try {
      const n = HM.itemView(run(v.src).item, day, HM.state.settings), part = (l, a, b) => a === b ? '' : html`<br>${l} ${HM.fmt(a)} → <b>${q(b, u)}</b>`;
      show($('sAfter'), html`기록하면 이렇게 바뀝니다${part('지금 쓸 수 있음', v.usable, n.usable)}${part('사용 후 대기', v.used, n.used)}${part('소독 중', v.cssd, n.cssd)}`);
    } catch (x) { $('sAfter').textContent = x.message; }
  }
  function saveSterile() {
    const it = HM.state.items.find(i => i.id === form.id), by = $('sBy').value.trim();
    let res; try { if (!it) throw new Error('품목을 찾을 수 없습니다'); res = run(it); } catch (x) { const e = $('sErr'); e.textContent = x.message; e.hidden = false; return; }
    ui.by = by; closeDlg();
    change(it.name + (form.kind === 'use' ? ' 사용·내림을 기록했습니다' : ' 소독 완료를 기록했습니다'), s => {
      s.items[s.items.findIndex(i => i.id === it.id)] = res.item; res.logs.forEach(l => HM.log(s, res.item, l, by));
    });
  }

  /* ---------- 버튼 동작 ---------- */
  const A = {
    later: d => toast('[' + d.name + '] 기능은 Step ' + d.step + '에서 열립니다'),
    pick: d => { ui.sel = d.id; render(); },
    open: d => { const v = view(d.id); if (v) openDlg('자세히 보기', detail(v), html`<button class="btn" data-act="closeDlg">닫기</button>`); },
    cat: d => { F().cat = d.cat; F().limit = PAGE; render(); },
    tab: d => { F().tab = d.tab; F().limit = PAGE; render(); },
    sort: d => { const f = F(), s = f.sort; f.sort = !s || s.key !== d.key ? { key: d.key, dir: 1 } : s.dir > 0 ? { key: d.key, dir: -1 } : null; render(); },
    more: () => { (ui.view === 'log' ? ui.log : F()).limit += 500; render(); },
    clearF: () => { ui[ui.view] = fresh(); render(); },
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
    sampleOff: () => confirmBox({ title: '예시를 지울까요?', body: '연습용 품목, 교체 이력, 기록이 모두 지워지고 빈 화면에서 시작합니다. 직접 올린 품목이 있으면 그것도 함께 지워집니다.', ok: '예시 지우기', danger: true }).then(y => { if (y) change('예시를 지웠습니다', s => { s.items = []; s.logs = []; s.parts = []; s.replacements = []; s.sample = false; }, { keep: '예시 지우기' }); }),
    sampleOn: () => change('예시를 넣었습니다', () => { if (HM.state.items.length || HM.state.parts.length) throw new Error('이미 등록된 품목이 있습니다'); const st = HM.state.settings; HM.state = Object.assign(HM.sample(), { settings: st }); }),
    doImport: () => {
      const p = imp.plan, name = imp.name, skip = imp.skipOld, wipe = imp.wipe; let n = 0;
      closeDlg();
      const ok = change('', s => { if (wipe) { s.items = []; s.logs = []; s.parts = []; s.replacements = []; s.sample = false; } n = HM.applyPlan(s, p, skip, name); }, { keep: '엑셀 올리기', noUndo: true, quiet: true });
      if (ok) { ui.dash = fresh(); ui.stock = fresh(); location.hash = p.kind === 'part' ? '#part' : '#stock'; }
      $('toasts').textContent = '';
      if (ok) toast(HM.fmt(n) + '건을 등록했습니다' + (p.count.error ? '. 오류 ' + p.count.error + '줄은 뺐습니다' : ''));
    },
    sUse: d => openUse(d.id), sDone: d => openDone(d.id), saveSterile: saveSterile,
    sAgain: d => { const v = view(d.id); if (!v) return; confirmBox({ title: '다시 소독으로 내릴까요?', body: v.name + ' 가운데 유효기간이 지난 것(' + q(v.expired, v.src.unit) + ')을 소독 중으로 옮깁니다.', ok: '소독으로 내리기' }).then(y => { if (!y) return; closeDlg(); change('다시 소독으로 내렸습니다', s => { const i = s.items.findIndex(x => x.id === d.id), r = HM.sterileResend(s.items[i], HM.today()); s.items[i] = r.item; r.logs.forEach(l => HM.log(s, r.item, l, ui.by)); }); }); },
    step: d => { const el = $(d['for']); el.value = Math.min(Number(el.max), Math.max(0, (parseInt(el.value, 10) || 0) + Number(d.d))); onSterile(el); }
  };
  function onSterile(el) {
    if (form.kind === 'use') {
      if (el.id === 'sSent') form.linked = false;
      if (el.id === 'sUsed' && form.linked) $('sSent').value = view(form.id).used + (parseInt(el.value, 10) || 0);   // 보통 사용한 만큼 내리므로 같이 채운다
    } else {
      const v = view(form.id);
      if (el.id === 'sExp') form.auto = false;
      if (el.id === 'sDate' && form.auto && v.src.sterileDays && HM.isDate(el.value)) $('sExp').value = HM.addDays(el.value, v.src.sterileDays);
    }
    preview();
  }
  const reguess = () => { const d = HM.detect(imp.book.sheets[imp.sheet].rows, imp.kind); imp.header = d.header; imp.map = d.map; };
  const I = {
    q: el => { F().q = el.value; F().limit = PAGE; drawGrid(); },
    logType: el => { ui.log = { type: el.value, limit: PAGE }; render(); },
    sterile: onSterile,
    iKind: el => { imp.kind = el.value; reguess(); drawImport(); },
    iSheet: el => { imp.sheet = +el.value; reguess(); drawImport(); },
    iHead: el => { imp.header = +el.value; imp.open = true; const r = imp.book.sheets[imp.sheet].rows, d = HM.detect([r[imp.header]], imp.kind); imp.map = d.map; drawImport(); },
    iMap: el => { const k = el.dataset.key; imp.open = true; if (el.value === '') delete imp.map[k]; else { Object.keys(imp.map).forEach(x => { if (imp.map[x] === +el.value) delete imp.map[x]; }); imp.map[k] = +el.value; } drawImport(); $('m-' + k).focus(); },
    iSkip: el => { imp.skipOld = el.checked; drawImport(); },
    iWipe: el => { imp.wipe = el.checked; drawImport(); }
  };
  document.addEventListener('click', e => { const b = e.target.closest('[data-act]'); if (b && !b.disabled && A[b.dataset.act]) A[b.dataset.act](b.dataset, b); });
  document.addEventListener('input', e => { const k = e.target.dataset.in; if ((k === 'q' || k === 'sterile') && I[k]) I[k](e.target); });
  document.addEventListener('change', e => {
    const t = e.target, k = t.dataset.in;
    if (k && k !== 'q' && k !== 'sterile' && I[k]) return I[k](t);
    if (t.id === 'file' && t.files[0]) { takeFile(t.files[0]); t.value = ''; }
    if (t.id === 'json' && t.files[0]) { restore(t.files[0]); t.value = ''; }
  });
  $('dlg').addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.matches('.step input,#sBy') && !e.isComposing) { e.preventDefault(); saveSterile(); } });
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
    if (n === 'drop' && on && e.dataTransfer.files[0]) takeFile(e.dataTransfer.files[0]);
  }));
  document.addEventListener('dragleave', () => { const z = $('drop'); if (z) z.classList.remove('over'); });

  function route() { const k = location.hash.slice(1); ui.view = VIEWS.some(v => v[0] === k) ? k : 'dash'; ui.fileErr = ''; render(); root.scrollTo(0, 0); }
  root.addEventListener('hashchange', route);
  root.addEventListener('storage', e => { if (HM.isMainKey(e.key) && e.newValue) { HM.load(); if (!$('dlg').open) render(); } });   // 창을 두 개 열었을 때 서로 맞춘다
  setInterval(() => { if (HM.today() !== day && !$('dlg').open) render(); }, 30000);                                                 // 자정이 지나면 날짜를 새로 계산한다
  HM.load(); route();
})(window);
