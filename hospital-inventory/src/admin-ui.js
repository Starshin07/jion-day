/* 관리자 모드 화면: 품목, 분류, 장비와 소모품, 설정. app.js가 공통 도구(T)를 넘겨 준다 */
(function (root) {
  'use strict';
  const HM = root.HM;
  HM.adminUI = function (T) {
    const { html, Safe, show, td, q, empty, textField, dateField, arrow, val, ui } = T, $ = id => document.getElementById(id);
    const S = () => HM.state, on = (x, word) => x ? new Safe(word) : '';
    const btn = (act, label, data, cls) => html`<button class="btn ${cls || ''}" data-act="${act}" ${Object.keys(data || {}).map(k => html`data-${k}="${data[k]}" `)}>${label}</button>`;
    const opts = (list, now) => list.map(([v, label]) => html`<option value="${v}" ${on(v === now, 'selected')}>${label}</option>`);
    const pickField = (id, label, list, now, help) => html`<div class="field"><label for="${id}">${label}</label><select id="${id}" data-in="form">${opts(list, now)}</select>${help ? html`<small>${help}</small>` : ''}</div>`;
    const numField = (id, label, v, help, any) => html`<div class="field"><label for="${id}">${label}</label><input type="number" id="${id}" data-in="form" min="0" step="${any ? 'any' : '1'}" inputmode="${any ? 'decimal' : 'numeric'}" value="${v == null ? '' : v}">${help ? html`<small>${help}</small>` : ''}</div>`;
    const wordField = (id, label, v, max, list, enter) => html`<div class="field"><label for="${id}">${label}</label><input type="text" id="${id}" data-in="form" maxlength="${max}" value="${v || ''}" autocomplete="off" ${list ? html`list="${id}-l"` : ''} ${enter ? html`data-enter="${enter}"` : ''}>${list ? html`<datalist id="${id}-l">${list.map(x => html`<option value="${x}"></option>`)}</datalist>` : ''}</div>`;
    const days = n => n == null ? null : HM.fmt(n) + '일';
    const changed = rows => { const out = rows.filter(r => r[1] !== r[2]); return out.length ? html`저장하면 이렇게 바뀝니다${out.map(r => arrow(r[0], r[1], r[2]))}` : '바뀐 내용이 없습니다'; };
    const EDIT = { noBy: true, ok: '저장하기', admin: true, on() {} };
    const item = id => { const it = S().items.find(i => i.id === id); if (!it) throw new Error('품목을 찾을 수 없습니다'); return it; };
    const part = id => { const p = S().parts.find(i => i.id === id); if (!p) throw new Error('소모품을 찾을 수 없습니다'); return p; };
    const catNames = kind => HM.categories(S()).filter(c => c.kind === kind).map(c => c.name);
    const equipments = () => Array.from(new Set(S().parts.map(p => p.equipment))).sort((a, b) => a.localeCompare(b, 'ko'));

    /* ---------- 관리 화면 ---------- */
    const SEC = [['item', '품목'], ['cat', '분류'], ['part', '장비와 소모품'], ['set', '설정']];
    function itemTable() {
      const f = ui.admin, words = f.q.trim().split(/\s+/).filter(Boolean).map(HM.key);
      const list = S().items.filter(i => { const t = HM.key([i.name, i.category, i.location, i.note].join(' ')); return words.every(w => t.indexOf(w) >= 0); }).sort((a, b) => a.name.localeCompare(b.name, 'ko'));
      if (!list.length) return T.noHit();
      return html`<div class="scroll"><table><thead><tr><th>구분</th><th>분류</th><th>품목명</th><th>관리방법</th><th class="num">현재재고</th><th class="num">안전재고</th><th class="num">사용기간</th><th class="num">1건당 소모량</th><th></th></tr></thead><tbody>
        ${list.slice(0, f.limit).map(i => html`<tr><td>${HM.KIND[i.kind]}</td><td>${i.category}</td><td>${i.name}</td><td>${HM.MANAGE[i.manage]}</td><td class="num">${q(HM.sumLots(i.lots), i.unit)}</td><td class="num">${q(i.safety, i.unit)}</td>${td(days(i.periodDays), 'num')}${td(i.perCase && q(i.perCase, i.unit), 'num')}<td><div class="row end">${btn('aItem', '고치기', { id: i.id })}${btn('aFix', '재고 맞추기', { id: i.id })}${btn('aItemDel', '삭제', { id: i.id }, 'x')}</div></td></tr>`)}</tbody></table></div>${T.more(list.length, f.limit)}`;
    }
    const secItem = () => html`<section class="box"><div class="bar"><h2>품목 ${S().items.length}건</h2><span class="sp"></span>${btn('aItem', '품목 추가', {}, 'p')}</div>${S().items.length ? html`<div class="tool"><input type="search" data-in="q" value="${ui.admin.q}" placeholder="품목, 분류, 위치로 찾기" aria-label="품목 찾기"></div><div id="grid">${itemTable()}</div><p class="hint">안전재고와 사용기간은 [고치기]에서, 실제로 센 수량과 다를 때는 [재고 맞추기]에서 바꿉니다.</p>` : empty('등록된 품목이 없습니다', '하나씩 추가하거나, 쓰시던 엑셀 파일을 올려 한꺼번에 등록할 수 있습니다.', html`${btn('aItem', '품목 추가', {}, 'p')}<a class="btn" href="#file">엑셀 올리기</a>`)}</section>`;
    const secCat = () => ['medical', 'supply'].map(kind => { const list = HM.categories(S()).filter(c => c.kind === kind); return html`<section class="box"><div class="bar"><h2>${HM.KIND[kind]} 분류 ${list.length}개</h2><span class="sp"></span>${btn('aCat', '분류 추가', { kind: kind }, 'p')}</div>${list.length ? html`<div class="scroll"><table><thead><tr><th>분류 이름</th><th class="num">품목 수</th><th></th></tr></thead><tbody>${list.map(c => html`<tr><td>${c.name}</td><td class="num">${HM.fmt(c.count)}건</td><td><div class="row end">${btn('aCat', '이름 바꾸기', { kind: kind, name: c.name })}${btn('aCatDel', '삭제', { kind: kind, name: c.name }, 'x')}</div></td></tr>`)}</tbody></table></div>` : empty('분류가 없습니다', '분류를 추가하면 품목을 등록할 때 고를 수 있습니다.')}</section>`; });
    const secPart = () => {
      const eq = equipments(), n = {}; S().replacements.forEach(r => { n[r.partId] = (n[r.partId] || 0) + 1; });
      return html`<section class="box"><div class="bar"><h2>장비 ${eq.length}대, 소모품 ${S().parts.length}건</h2><span class="sp"></span>${btn('aPart', '장비·소모품 추가', {}, 'p')}</div>${eq.length ? html`<div class="scroll"><table><thead><tr><th>소모품명</th><th>설치 위치</th><th class="num">기본 권장 주기</th><th class="num">교체 이력</th><th></th></tr></thead>${eq.map(e => html`<tbody><tr class="group"><th colspan="4" scope="rowgroup">${e}</th><th><div class="row end">${btn('aPart', '소모품 추가', { equipment: e })}${btn('aEq', '이름 바꾸기', { name: e })}${btn('aEqDel', '장비 삭제', { name: e }, 'x')}</div></th></tr>
        ${S().parts.filter(p => p.equipment === e).map(p => html`<tr><td>${p.name}</td>${td(p.location)}<td class="num">${days(p.defaultCycle)}</td><td class="num">${n[p.id] || 0}회</td><td><div class="row end">${btn('aPart', '고치기', { id: p.id })}${btn('aPartDel', '삭제', { id: p.id }, 'x')}</div></td></tr>`)}</tbody>`)}</table></div><p class="hint">잘못 적은 교체 날짜는 [장비 소모품] 메뉴의 교체 이력에서 고칩니다.</p>` : empty('등록된 장비가 없습니다', '장비 이름과 그 장비에 들어가는 소모품을 함께 추가합니다.', btn('aPart', '장비·소모품 추가', {}, 'p'))}</section>`;
    };
    const HELP = { warnExpiryDays: '일반 물품의 유효기간이 며칠 남았을 때부터', warnSterileDays: '소독물품의 유효기간이 며칠 남았을 때부터', warnPeriodDays: "청구 예정일이 며칠 남았을 때부터 '청구 필요'로", warnReplaceDays: '다음 예상 교체일이 며칠 남았을 때부터', defaultCycleDays: '주기를 적지 않고 올린 새 소모품에 넣을 값' };
    const secSet = () => html`<section class="box"><div class="bar"><h2>알림 기준</h2><span class="sp"></span>${btn('aSet', '기준 바꾸기', {}, 'p')}</div><div class="scroll"><table><tbody>${Object.keys(HELP).map(k => html`<tr><td>${HM.SETTING_NAMES[k]}</td><td class="wrap">${HELP[k]}</td><td class="num"><b>${days(S().settings[k])}</b></td></tr>`)}</tbody></table></div></section>
      <section class="box"><div class="bar"><h2>비밀번호</h2></div><div class="pad"><p>${HM.auth.isFirst() ? '지금은 처음 비밀번호를 쓰고 있습니다. 다른 사람이 바꾸지 못하게 새로 정해 주세요.' : '비밀번호가 정해져 있습니다.'} 비밀번호는 이 PC의 이 브라우저에만 저장되고 백업 파일에는 들어가지 않습니다.</p><div class="row">${btn('aPw', '비밀번호 바꾸기', {}, 'p')}</div><p>이 잠금은 실수로 바꾸는 일을 막는 장치입니다. 컴퓨터를 잘 아는 사람까지 막지는 못하니, 환자 정보처럼 숨겨야 하는 내용은 적지 마세요.</p></div></section>
      <section class="box"><div class="bar"><h2>데이터 초기화</h2></div><div class="pad"><p>품목, 분류, 장비, 교체 이력, 입고와 소모 기록을 모두 지웁니다. 알림 기준과 비밀번호는 그대로 둡니다.</p><div class="row">${btn('aReset', '데이터 초기화', {}, 'd')}</div></div></section>`;
    const view = () => html`${HM.auth.isFirst() ? html`<div class="memo first"><span>아직 처음 비밀번호를 쓰고 있습니다. 새 비밀번호로 바꿔 주세요.</span>${btn('aPw', '비밀번호 바꾸기', {}, 'p')}</div>` : ''}<div class="cols two"><nav class="box tree" aria-label="관리 메뉴"><h2>관리</h2><ul>${SEC.map(([k, label]) => html`<li class="p"><button data-act="aSec" data-sec="${k}" aria-pressed="${String(ui.admin.sec === k)}">${label}</button></li>`)}</ul></nav><div class="stack">${{ item: secItem, cat: secCat, part: secPart, set: secSet }[ui.admin.sec]()}</div></div>`;
    const locked = () => html`<div class="box">${empty('관리자만 볼 수 있는 화면입니다', '품목과 장비, 안전재고, 교체 주기를 바꾸려면 비밀번호가 필요합니다.', btn('bossOn', '비밀번호 입력', {}, 'p'))}</div>`;

    /* ---------- 품목 추가와 고치기 ---------- */
    function openItem(id) {
      const old = id ? item(id) : null, o = old || { kind: 'medical', manage: 'consume', unit: '개', safety: 0 };
      const f = Object.assign({}, EDIT, {
        on(el) {
          if (el.id === 'aKind') show($('aCate-l'), html`${catNames(el.value).map(x => html`<option value="${x}"></option>`)}`);
          if (el.id === 'aManage') $('aSd').disabled = el.value !== 'sterile';
        },
        run() {
          const now = id ? item(id) : null, p = { kind: val('aKind'), category: val('aCate'), name: val('aName'), unit: val('aUnit'), manage: val('aManage'), safety: val('aSafe'), perCase: val('aPer'), periodDays: val('aPeriod'), sterileDays: val('aSd'), location: val('aLoc'), note: val('aNote') };
          if (!now) Object.assign(p, { qty: val('aQty'), expiry: val('aExp'), receivedAt: val('aIn') });
          const r = HM.editItem(S(), now, p, HM.today()), a = now && T.iv(now), b = T.iv(r.item), u = r.item.unit;
          return { msg: r.item.name + (now ? ' 내용을 고쳤습니다' : ' 품목을 추가했습니다'), apply: (s, by) => { HM.putItem(s, r.item); r.logs.forEach(l => HM.log(s, r.item, l, by)); if (now) return; ui.admin.q = ''; },
            show: now ? changed([['품목명', now.name, r.item.name], ['구분', HM.KIND[now.kind], HM.KIND[r.item.kind]], ['분류', now.category, r.item.category], ['단위', now.unit, u], ['관리방법', HM.MANAGE[now.manage], HM.MANAGE[r.item.manage]], ['안전재고', q(now.safety, now.unit), q(r.item.safety, u)], ['1건당 소모량', now.perCase && q(now.perCase, now.unit), r.item.perCase && q(r.item.perCase, u)], ['사용기간', days(now.periodDays), days(r.item.periodDays)], ['소독 유효일수', days(now.sterileDays), days(r.item.sterileDays)], ['보관 위치', now.location, r.item.location], ['비고', now.note, r.item.note], ['청구 예정일', a.due, b.due], ['상태', a.label, b.label]])
              : html`추가하면 상태는 <b>${b.label}</b>입니다${b.due ? html`<br>청구 예정일 <b>${b.due}</b>` : ''}` };
        }
      });
      T.openForm(f, old ? old.name + ' 고치기' : '품목 추가', html`${wordField('aName', '품목명', o.name, 200)}<div class="tri">${pickField('aKind', '구분', [['medical', '의료용품'], ['supply', '비품']], o.kind)}${wordField('aCate', '분류', o.category, 60, catNames(o.kind))}${pickField('aManage', '관리방법', [['consume', '소모품'], ['sterile', '소독 후 재사용']], o.manage)}
        ${numField('aSafe', '안전재고', o.safety, "이 수량 이하면 '청구 필요'", true)}${numField('aPeriod', '사용기간(일)', o.periodDays, '한 번 들어오면 며칠 쓰는지')}${numField('aPer', '1건당 소모량', o.perCase, '처방·검사 1건에 쓰는 수량', true)}
        ${wordField('aUnit', '단위', o.unit, 20)}${numField('aSd', '소독 유효일수', o.sterileDays, '소독 후 재사용일 때만')}${wordField('aLoc', '보관 위치', o.location, 100, Array.from(new Set(S().items.map(i => i.location).filter(Boolean))))}
        ${old ? '' : [numField('aQty', '지금 재고', '', '지금 보관 중인 수량', true), dateField('aExp', '유효기간', '', '없으면 비워 두세요'), dateField('aIn', '입고일', '', '최근에 들어온 날짜', T.day())]}</div>${wordField('aNote', '비고', o.note, 500)}`, old ? 'aSafe' : 'aName', 'mid');
      f.on($('aManage'));
    }

    /* 재고 맞추기: 유효기간별 수량을 실제로 센 대로 고친다 */
    function openFix(id) {
      const old = item(id), u = old.unit, st = old.manage === 'sterile';
      const f = Object.assign({}, EDIT, {
        noBy: false, lots: old.lots.map(l => ({ qty: l.qty, expiry: l.expiry || '' })),
        draw() { show($('aLots'), html`${f.lots.map((l, i) => html`<tr><td><input type="number" class="cases" data-in="form" data-i="${i}" data-k="qty" min="0" step="${st ? '1' : 'any'}" value="${l.qty}" aria-label="${i + 1}번째 줄 수량"></td><td><input type="date" data-in="form" data-i="${i}" data-k="expiry" value="${l.expiry}" aria-label="${i + 1}번째 줄 유효기간"></td><td class="num">${btn('aLotDel', '빼기', { i: i }, 'x')}</td></tr>`)}`); },
        on(el) { if (el.dataset.k) f.lots[+el.dataset.i][el.dataset.k] = el.value; },
        run() {
          const now = item(id), r = HM.fixStock(now, { lots: f.lots, used: st ? val('aUsed') : 0, cssd: st ? val('aCssd') : 0, memo: val('aWhy') });
          return { items: [r], msg: now.name + ' 재고를 맞췄습니다', show: T.diff(now, r.item) };
        }
      });
      if (!f.lots.length) f.lots.push({ qty: '', expiry: '' });
      T.openForm(f, old.name + ' 재고 맞추기', html`<p>실제로 센 수량을 적어 주세요. 유효기간이 다르면 줄을 나눕니다.</p><div class="scroll edge"><table><thead><tr><th>${st ? '보관 중인 수량' : '수량'}(${u})</th><th>유효기간</th><th></th></tr></thead><tbody id="aLots"></tbody></table></div><div class="row">${btn('aLotAdd', '줄 추가')}</div>
        ${st ? html`<div class="pair">${numField('aUsed', '사용 후 대기', old.used, '아직 소독으로 내리지 않은 것')}${numField('aCssd', '소독 중', old.cssd, '소독으로 내려 보낸 것')}</div>` : ''}${wordField('aWhy', '이유', '실제 수량과 달라 맞춤', 200)}`);
      f.draw(); T.preview(); const el = $('aLots').querySelector('input'); el.focus(); el.select();
    }

    /* ---------- 장비와 소모품 ---------- */
    function openPart(d) {
      const old = d.id ? part(d.id) : null, o = old || { equipment: d.equipment || '', defaultCycle: S().settings.defaultCycleDays };
      T.openForm(Object.assign({}, EDIT, { run() {
        const now = old && part(old.id), r = HM.editPart(S(), now, { equipment: val('aEquip'), name: val('aName'), location: val('aLoc'), defaultCycle: val('aCycle'), note: val('aNote'), date: now ? '' : val('aLast') }, HM.today()), p = r.part;
        const pv = (x, reps) => HM.partView(x, reps, T.day(), S().settings), a = now && pv(now, S().replacements), b = pv(p, S().replacements.concat(r.rep || []));
        return { msg: p.name + (now ? ' 내용을 고쳤습니다' : ' 소모품을 추가했습니다'), apply: s => HM.putPart(s, r),
          show: now ? html`${changed([['장비명', now.equipment, p.equipment], ['소모품명', now.name, p.name], ['설치 위치', now.location, p.location], ['기본 권장 주기', days(now.defaultCycle), days(p.defaultCycle)], ['비고', now.note, p.note], ['다음 예상 교체일', a.next, b.next], ['상태', a.label, b.label]])}${b.byAvg && now.defaultCycle !== p.defaultCycle ? html`<br>교체 기록이 ${b.count}회라 예상일은 평균 ${b.cycle}일로 계산합니다.` : ''}` : b.next ? html`추가하면 다음 예상 교체일은 <b>${b.next}</b>입니다` : '최근 교체일을 비우면 첫 교체를 기록한 뒤부터 예상일이 나옵니다' };
      } }), old ? old.name + ' 고치기' : '장비·소모품 추가', html`${wordField('aEquip', '장비명', o.equipment, 200, equipments())}${wordField('aName', '소모품명', o.name, 200)}<div class="pair">${numField('aCycle', '기본 권장 주기(일)', o.defaultCycle, '교체 기록이 1회일 때 씁니다')}${wordField('aLoc', '설치 위치', o.location, 100)}${old ? '' : dateField('aLast', '최근 교체일', '', '모르면 비워 두세요', T.day())}</div>${wordField('aNote', '비고', o.note, 500)}`, old ? 'aCycle' : d.equipment ? 'aName' : 'aEquip');
    }
    function openRep(id) {
      const old = S().replacements.find(r => r.id === id); if (!old) return;
      const p = part(old.partId);
      T.openForm(Object.assign({}, EDIT, { run() {
        const r = HM.editReplace(S(), id, { date: val('aDate'), by: val('aBy'), memo: val('aMemo') }, HM.today()), pv = reps => HM.partView(p, reps, T.day(), S().settings), a = pv(S().replacements), b = pv(S().replacements.map(x => x.id === id ? r : x));
        return { msg: '교체 기록을 고쳤습니다', apply: s => { s.replacements[s.replacements.findIndex(x => x.id === id)] = r; }, show: changed([['교체일', old.date, r.date], ['담당자', old.by, r.by], ['비고', old.memo, r.memo], ['교체 주기', days(a.cycle), days(b.cycle)], ['다음 예상 교체일', a.next, b.next]]) };
      } }), p.name + ' 교체 기록 고치기', html`${dateField('aDate', '교체일', old.date, null, T.day())}${wordField('aBy', '담당자', old.by, 40)}${wordField('aMemo', '비고', old.memo, 300)}`, 'aDate');
    }

    /* ---------- 이름 하나만 적는 창 ---------- */
    const openName = (title, label, now, max, run) => T.openForm(Object.assign({}, EDIT, { run: () => run(val('aOne')) }), title, wordField('aOne', label, now, max, null, 'saveForm'), 'aOne');
    const copy = () => JSON.parse(JSON.stringify(S()));
    const ask = (o, msg, fn, keep) => T.confirmBox(Object.assign({ ok: '삭제하기', danger: true }, o)).then(y => { if (!y) return; T.closeDlg(); T.change(msg, fn, { keep: keep, watch: true }); });

    const actions = {
      aSec: d => { ui.admin.sec = d.sec; T.render(); },
      aItem: d => openItem(d.id), aFix: d => openFix(d.id), aPart: d => openPart(d), aRep: d => openRep(d.id),
      aLotAdd: () => { const f = T.form(); f.lots.push({ qty: '', expiry: '' }); f.draw(); T.preview(); const all = $('aLots').querySelectorAll('.cases'); all[all.length - 1].focus(); },
      aLotDel: d => { const f = T.form(); f.lots.splice(+d.i, 1); f.draw(); T.preview(); },
      aItemDel: d => { const it = item(d.id), n = HM.sumLots(it.lots) + it.used + it.cssd; ask({ title: '품목을 삭제할까요?', body: it.name + (n ? ' (재고 ' + q(n, it.unit) + ')' : '') + '을 목록에서 지웁니다. 지난 입고와 소모 기록은 남습니다.' }, it.name + ' 품목을 삭제했습니다', s => HM.removeItem(s, d.id, ui.by), '품목 삭제'); },
      aCat: d => d.name
        ? openName('분류 이름 바꾸기', HM.KIND[d.kind] + ' 분류 이름', d.name, 60, to => { const s = copy(), merge = HM.renameCategory(s, d.kind, d.name, to), n = S().items.filter(i => i.kind === d.kind && i.category === d.name).length; return { msg: '분류 이름을 바꿨습니다', apply: x => { HM.renameCategory(x, d.kind, d.name, to); }, show: merge ? html`이미 있는 분류입니다. 저장하면 <b>${d.name}</b>의 품목 ${n}건을 그 분류와 합칩니다` : '품목 ' + n + '건의 분류 이름이 함께 바뀝니다' }; })
        : openName('분류 추가', HM.KIND[d.kind] + ' 분류 이름', '', 60, name => { HM.addCategory(copy(), d.kind, name); return { msg: '분류를 추가했습니다', apply: s => HM.addCategory(s, d.kind, name), show: '품목을 추가하거나 고칠 때 이 분류를 고를 수 있습니다' }; }),
      aCatDel: d => { const n = S().items.filter(i => i.kind === d.kind && i.category === d.name).length; if (n && d.name === '기타') return T.toast("'기타'에 품목이 남아 있어 지울 수 없습니다", { bad: true }); ask({ title: '분류를 삭제할까요?', body: d.name + ' 분류를 지웁니다.' + (n ? " 여기에 있는 품목 " + n + "건은 지우지 않고 '기타'로 옮깁니다." : '') }, d.name + ' 분류를 삭제했습니다', s => { HM.removeCategory(s, d.kind, d.name); }); },
      aPartDel: d => { const p = part(d.id), n = S().replacements.filter(r => r.partId === d.id).length; ask({ title: '소모품을 삭제할까요?', body: p.equipment + '의 ' + p.name + '을 지웁니다.' + (n ? ' 교체 이력 ' + n + '건도 함께 지워집니다.' : '') }, p.name + ' 소모품을 삭제했습니다', s => HM.removeParts(s, [d.id]), '소모품 삭제'); },
      aEq: d => openName('장비 이름 바꾸기', '장비명', d.name, 200, to => { const merge = HM.renameEquipment(copy(), d.name, to); return { msg: '장비 이름을 바꿨습니다', apply: s => { HM.renameEquipment(s, d.name, to); }, show: merge ? '이미 있는 장비입니다. 저장하면 그 장비의 소모품과 합칩니다' : '이 장비의 소모품과 교체 이력에 새 이름이 함께 쓰입니다' }; }),
      aEqDel: d => { const ids = S().parts.filter(p => p.equipment === d.name).map(p => p.id), n = S().replacements.filter(r => ids.indexOf(r.partId) >= 0).length; ask({ title: '장비를 삭제할까요?', body: d.name + '와(과) 소모품 ' + ids.length + '건, 교체 이력 ' + n + '건을 모두 지웁니다.' }, d.name + ' 장비를 삭제했습니다', s => HM.removeParts(s, ids), '장비 삭제'); },
      aRepDel: d => { const r = S().replacements.find(x => x.id === d.id); if (!r) return; const p = part(r.partId); ask({ title: '교체 기록을 삭제할까요?', body: p.equipment + '의 ' + p.name + ', ' + r.date + ' 기록을 지웁니다. 다음 예상 교체일이 다시 계산됩니다.' }, '교체 기록을 삭제했습니다', s => { s.replacements = s.replacements.filter(x => x.id !== d.id); }); },
      aSet: () => T.openForm(Object.assign({}, EDIT, { run() { const p = {}; Object.keys(HELP).forEach(k => { p[k] = val('a-' + k); }); const next = HM.editSettings(p), now = S().settings; return { msg: '알림 기준을 바꿨습니다', apply: s => { Object.assign(s.settings, next); }, show: changed(Object.keys(HELP).map(k => [HM.SETTING_NAMES[k], days(now[k]), days(next[k])])) }; } }), '알림 기준 바꾸기', html`<div class="pair">${Object.keys(HELP).map(k => numField('a-' + k, HM.SETTING_NAMES[k] + '(일)', S().settings[k], HELP[k]))}</div>`, 'a-warnExpiryDays'),
      aPw: () => { T.openDlg('비밀번호 바꾸기', html`${T.pwField('pwNow', '지금 비밀번호')}${T.pwField('pwNew', '새 비밀번호', '4자 이상')}${T.pwField('pwAgain', '새 비밀번호 한 번 더', null, 'aPwSave')}<p class="err" id="sErr" role="alert" hidden></p>`, html`${btn('closeDlg', '취소')}${btn('aPwSave', '바꾸기', {}, 'p')}`); $('pwNow').focus(); },
      aPwSave: () => { try { HM.auth.change(val('pwNow'), val('pwNew'), val('pwAgain')); } catch (x) { T.fail(x.message); return; } T.closeDlg(); T.render(); T.toast('비밀번호를 바꿨습니다'); },
      aReset: () => { const s = S(); T.openForm(Object.assign({}, EDIT, { danger: true, ok: '모두 지우기', run() { if (val('aOne').trim() !== '초기화') throw new Error("지우려면 위 칸에 '초기화'라고 적어 주세요"); return { msg: '데이터를 초기화했습니다', keep: '데이터 초기화', apply: HM.clearData, show: '[모두 지우기]를 누르면 바로 지워집니다' }; } }), '데이터 초기화',
        html`<p>아래 내용을 모두 지웁니다. 먼저 백업 파일을 받아 두세요.</p><dl><dt>품목</dt><dd>${HM.fmt(s.items.length)}건</dd><dt>입고와 소모 기록</dt><dd>${HM.fmt(s.logs.length)}건</dd><dt>장비 소모품</dt><dd>${HM.fmt(s.parts.length)}건</dd><dt>교체 이력</dt><dd>${HM.fmt(s.replacements.length)}건</dd></dl><div class="row">${btn('backup', '백업 파일 먼저 받기')}</div>${wordField('aOne', "확인을 위해 '초기화'라고 적어 주세요", '', 10)}`, 'aOne'); }
    };
    /* 다른 화면에 끼워 넣는 관리자 버튼 */
    const side = v => v.type === 'part'
      ? html`<div class="row adm">${btn('aPart', '고치기', { id: v.id })}${btn('aPartDel', '삭제', { id: v.id }, 'x')}</div>`
      : html`<div class="row adm">${btn('aItem', '고치기', { id: v.id })}${btn('aFix', '재고 맞추기', { id: v.id })}${btn('aItemDel', '삭제', { id: v.id }, 'x')}</div>`;
    const repBtns = r => html`<td><div class="row end">${btn('aRep', '고치기', { id: r.id })}${btn('aRepDel', '삭제', { id: r.id }, 'x')}</div></td>`;
    return { view, locked, itemTable, actions, side, repBtns, btn };
  };
})(window);
