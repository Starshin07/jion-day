// Step 2 점검: 입고, 처방 건수 차감, 사용·폐기, 청구 전환, 교체 주기 계산.  사용법: node tests/step2.cjs [이름일부]
const { chromium } = require('playwright'), fs = require('fs'), path = require('path'), os = require('os');
const URL_ = 'file://' + encodeURI(path.join(__dirname, '..', '병원물품관리.html'));
const OUT = process.env.OUT || fs.mkdtempSync(path.join(os.tmpdir(), 'hm-')); fs.mkdirSync(OUT, { recursive: true });
let bad = 0, good = 0;
const eq = (name, got, want) => { const a = JSON.stringify(got), b = JSON.stringify(want); if (a === b) good++; else { bad++; console.log('✗', name, '\n   나온 값', a, '\n   맞는 값', b); } };
const ok = (name, v, seen) => { if (v) good++; else { bad++; console.log('✗', name, seen == null ? '' : '\n   화면 ' + seen); } };
(async () => {
  const b = await chromium.launch({ env: Object.assign({}, process.env, { LC_ALL: 'C.UTF-8' }) });
  const open = async (hash, opt, at) => {
    const c = await b.newContext(Object.assign({ viewport: { width: 1366, height: 768 }, offline: true, timezoneId: 'Asia/Seoul', locale: 'ko-KR', acceptDownloads: true }, opt));
    const p = await c.newPage(); p.setDefaultTimeout(6000); p.errs = []; p.on('pageerror', e => p.errs.push(e.message)); p.on('console', m => { if (m.type() === 'error') p.errs.push(m.text()); });
    if (at) await p.clock.setFixedTime(new Date(at));
    await p.goto(URL_ + '#' + (hash || 'dash')); return p;
  };
  const state = p => p.evaluate(() => JSON.parse(localStorage.getItem('hospital-supplies.v1')));
  const item = async (p, name) => (await state(p)).items.find(i => i.name === name);
  const qty = i => i.lots.reduce((a, l) => a + l.qty, 0);
  const text = (p, sel) => p.textContent(sel).then(t => t.replace(/\s+/g, ' '));
  const save = p => p.click('#dlg button:has-text("기록하기")');
  const pick = async (p, name) => { await p.click('#grid .nm:has-text("' + name + '")'); };
  const day = (p, n) => p.evaluate(x => HM.addDays(HM.today(), x), n);
  const tabs = p => p.$$eval('.tabs em', x => x.map(e => +e.textContent));
  const T = {};

  T['교체 주기 계산'] = async () => {
    const p = await open();
    const r = await p.evaluate(() => {
      const set = { warnReplaceDays: 14, defaultCycleDays: 180 }, part = { id: 'x', equipment: 'e', name: 'n', defaultCycle: 200 };
      const v = (dates, today) => { const x = HM.partView(part, dates.map(d => ({ partId: 'x', date: d })), today, set); return [x.cycle, x.byAvg, x.next, x.days]; };
      return { none: v([], '2027-01-01'), one: v(['2027-01-01'], '2027-01-11'), two: v(['2027-01-01', '2027-04-11'], '2027-04-11'), three: v(['2027-01-01', '2027-04-11', '2027-06-10'], '2027-06-10'), mixed: v(['2027-06-10', '2027-01-01', '2027-04-11'], '2027-06-10'),
        leap: v(['2028-01-30', '2028-02-29'], '2028-02-29'), leap1: v(['2027-08-13'], '2028-02-28'), overLeap: v(['2028-02-01', '2028-03-01'], '2028-03-01'), late: v(['2026-01-01', '2026-04-11'], '2026-08-01') };
    });
    eq('기록 없음은 예상일도 없음', r.none, [200, false, null, null]);
    eq('1회는 기본 권장 주기', r.one, [200, false, '2027-07-20', 190]);
    eq('2회는 실제 간격', r.two, [100, true, '2027-07-20', 100]);
    eq('3회는 평균(100일, 60일)', r.three, [80, true, '2027-08-29', 80]); eq('순서가 섞여도 같음', r.mixed, r.three);
    eq('윤년 2월 29일 교체', r.leap, [30, true, '2028-03-30', 30]); eq('기본 주기가 윤년 2월 29일에 닿음', r.leap1, [200, false, '2028-02-29', 1]); eq('윤년 2월을 지나는 간격 29일', r.overLeap, [29, true, '2028-03-30', 29]);
    eq('예상일이 지남', r.late.slice(2), ['2026-07-20', -12]);
  };

  T['입고와 차감 계산'] = async () => {
    const p = await open();
    const r = await p.evaluate(() => {
      const T = '2028-02-29', it = m => Object.assign({ id: 'a', name: '가', unit: '개', manage: 'consume', lots: [{ qty: 5, expiry: '2028-02-28' }, { qty: 10, expiry: '2028-03-10' }, { qty: 20, expiry: null }], used: 0, cssd: 0, safety: 5, perCase: 3, receivedAt: null, periodDays: null }, m);
      const set = { warnExpiryDays: 30, warnSterileDays: 3, warnPeriodDays: 14, warnReplaceDays: 14, defaultCycleDays: 180 }, t = f => { try { return f(); } catch (e) { return e.message; } }, lots = x => typeof x === 'string' ? x : x.item.lots.map(l => l.qty + '/' + l.expiry);
      const src = it(), cs = n => t(() => HM.useCases(src, { cases: n, date: T }, T));
      const rc = (o, m) => t(() => HM.receive(it(m), Object.assign({ qty: 10, date: T, expiry: '', periodDays: '' }, o), T)), due = x => typeof x === 'string' ? x : HM.itemView(x.item, T, set).due;
      const co = o => lots(t(() => HM.consume(it(), Object.assign({ used: '', discard: '', date: T }, o), T)));
      const pv = days => HM.itemView(it({ lots: [{ qty: 50, expiry: null }], receivedAt: T, periodDays: days }), T, set).flags.map(f => f.key);
      return { view: HM.itemView(src, T, set).casesLeft, c10: lots(cs(10)), c11: lots(cs(11)), bad: [cs('-1'), cs('1.5'), cs(''), cs('0')].map(lots), log: cs(10).logs[0], same: lots({ item: src }),
        dec: (() => { const x = it({ lots: [{ qty: 0.3, expiry: null }], perCase: 0.1 }); return [HM.maxCases(x, 0.3), HM.useCases(x, { cases: 3, date: T }, T).item.lots]; })(),
        inn: lots(rc({ expiry: '2028-03-10' })), due: [due(rc({ periodDays: 366 })), due(rc({ periodDays: 1 })), due(rc({ periodDays: 30, date: '2028-02-01' }))], rbad: [rc({ qty: '' }), rc({ qty: '-3' }), rc({ expiry: '2028-02-28' }), rc({ date: '2028-03-01' }), rc({ date: '' }), rc({ periodDays: '1.5' })],
        older: rc({ date: '2028-01-01' }, { receivedAt: '2028-02-01' }).item.receivedAt, use: [co({ used: 12 }), co({ used: 31 }), co({ discard: 5 }), co({ used: 30, discard: 6 }), co({ used: 2, discard: 7 }), co({})], flag: [pv(14), pv(15)],
        cons: HM.consumption([{ type: 'use', itemId: 'a', qty: -3, at: '2028-02-29 10:00' }, { type: 'case', itemId: 'a', qty: -7, at: '2028-02-20' }, { type: 'use', itemId: 'a', qty: -100, at: '2028-01-30 09:00' }, { type: 'discard', itemId: 'a', qty: -9, at: '2028-02-29' }, { type: 'in', itemId: 'a', qty: 9, at: '2028-02-29' }], T),
        left: (() => { const v = HM.itemView(it(), T, set, { a: { sum: 10, first: '2028-02-20' } }); return [v.perDay, v.basis, v.daysLeft]; })(),
        sterile: (() => { const x = HM.useCases(it({ manage: 'sterile', lots: [{ qty: 6, expiry: '2028-03-20' }] }), { cases: 2, date: T }, T).item; return [HM.sumLots(x.lots), x.used, x.cssd]; })() };
    });
    eq('남은 건수(지난 것 제외 30개 ÷ 3)', r.view, 10); eq('딱 맞게 다 씀', r.c10, ['5/2028-02-28']); eq('1건 넘으면 막음', r.c11, '재고가 모자랍니다. 10건까지 적을 수 있습니다');
    ok('잘못된 건수 막음', r.bad.every(x => typeof x === 'string'), JSON.stringify(r.bad)); eq('기록 내용', [r.log.type, r.log.qty, r.log.cases, r.log.after], ['case', -30, 10, 5]); eq('원래 자료는 그대로', r.same.length, 3);
    eq('소수 소모량', r.dec, [3, []]); eq('같은 유효기간은 합침', r.inn, ['5/2028-02-28', '20/2028-03-10', '20/null']); eq('청구 예정일(윤년)', r.due, ['2029-03-01', '2028-03-01', '2028-03-02']);
    ok('잘못된 입고 막음', r.rbad.every(x => typeof x === 'string'), JSON.stringify(r.rbad)); eq('지난 입고를 늦게 적어도 최근 입고일 유지', r.older, '2028-02-01');
    eq('유효기간 임박한 것부터 사용', r.use[0], ['5/2028-02-28', '18/null']); eq('쓸 수 있는 것보다 많이 못 씀', r.use[1], '지금 쓸 수 있는 것은 30개입니다'); eq('폐기는 지난 것부터', r.use[2], ['10/2028-03-10', '20/null']);
    eq('사용과 폐기 합이 재고를 못 넘음', r.use[3], '폐기할 수 있는 것은 5개입니다'); eq('사용과 폐기 같이', r.use[4], ['6/2028-03-10', '20/null']); ok('빈 기록 막음', typeof r.use[5] === 'string');
    eq('사용기간 14일 전부터 청구', [r.flag[0].includes('claim'), r.flag[1].includes('claim')], [true, false]); eq('최근 30일 사용만 셈', r.cons, { a: { sum: 10, first: '2028-02-20' } }); eq('하루 평균과 남은 날', r.left, [1, 10, 30]);
    eq('소독물품은 사용 후 대기로', r.sterile, [0, 6, 0]);
  };

  T['처방 건수 입력'] = async () => {
    const p = await open(); await p.click('.tool button:has-text("처방 건수 입력")');
    const row = p.locator('#fRows tr[data-name="심전도 전극"]'), box = row.locator('input');
    await box.fill('10'); eq('적는 동안 바로 계산', [await row.locator('.r-left').textContent(), await row.locator('.r-case').textContent()], ['500 개', '50건']);
    await box.fill('61'); ok('모자라면 붉게', (await row.getAttribute('class')).includes('over') && (await row.locator('.r-left').textContent()).includes('10 개 모자람')); await save(p);
    ok('넘으면 저장 안 됨', await p.isVisible('#sErr') && (await text(p, '#sErr')).includes('60건까지'), await text(p, '#sErr')); eq('재고 그대로', qty(await item(p, '심전도 전극')), 600);
    await box.fill('-5'); await save(p); eq('음수 막음', qty(await item(p, '심전도 전극')), 600); await box.fill('1.5'); await save(p); eq('소수 막음', qty(await item(p, '심전도 전극')), 600);
    await box.fill('30'); await p.fill('#fRows tr[data-name="일회용 주사기 5cc"] input', '40'); ok('바뀌는 품목 미리 알림', /청구 필요로 바뀌는 품목: 심전도 전극/.test(await text(p, '#sAfter')), await text(p, '#sAfter'));
    await p.fill('#sBy', '간호사 1'); await save(p);
    eq('여러 품목 한 번에', [qty(await item(p, '심전도 전극')), qty(await item(p, '일회용 주사기 5cc'))], [300, 1200]); eq('청구 필요 숫자', await tabs(p), [10, 2, 1, 1, 6]);
    ok('맨 위 알림에 바로 뜸', (await text(p, '.alert')).includes('심전도 전극')); ok('바뀌었다는 안내', (await text(p, '#toasts')).includes('청구 필요로 바뀌었습니다: 심전도 전극')); eq('메뉴 숫자', (await text(p, 'nav a[href="#claim"]')).replace(/\D/g, ''), '2');
    const l = (await state(p)).logs.slice(-2); eq('기록', l.map(x => [x.type, x.cases, x.qty, x.by]).sort(), [['case', 30, -300, '간호사 1'], ['case', 40, -40, '간호사 1']]);
    await p.click('#toasts .toast:has-text("되돌리기") button:has-text("되돌리기")'); eq('한 번에 되돌림', [qty(await item(p, '심전도 전극')), qty(await item(p, '일회용 주사기 5cc'))], [600, 1240]); eq('숫자도 돌아옴', await tabs(p), [10, 1, 1, 1, 7]);
    await p.click('.tool button:has-text("처방 건수 입력")'); await p.fill('.cases >> nth=0', '2'); await p.press('.cases >> nth=0', 'Enter'); ok('엔터로 저장', !(await p.isVisible('#dlg'))); await p.reload(); eq('새로 고쳐도 남음', (await state(p)).logs.slice(-1)[0].cases, 2); eq('오류 없음', p.errs, []);
  };

  T['입고 기록'] = async () => {
    const p = await open(); await p.click('.tool button:has-text("입고 기록")'); await save(p); ok('품목을 골라야 함', (await text(p, '#sErr')).includes('품목'));
    await p.fill('#fItem', '니트릴 장갑 M'); ok('지금 재고 안내', (await text(p, '#fQty-h')).includes('8 박스')); await p.fill('#fQty', '20'); await p.fill('#fExp', await day(p, 400));
    ok('바뀔 내용', /현재재고 8 박스 → 28 박스.*청구 필요 → 정상/.test(await text(p, '#sAfter')), await text(p, '#sAfter')); await save(p);
    eq('유효기간별로 나눔', (await item(p, '니트릴 장갑 M')).lots.map(l => l.qty), [20, 8]); eq('청구 필요 풀림', (await tabs(p))[1], 0);
    await p.click('.tool button:has-text("입고 기록")'); await p.fill('#fItem', '니트릴 장갑 M'); await p.fill('#fQty', '5'); await p.fill('#fExp', await day(p, -1)); await save(p); ok('지난 유효기간 막음', (await text(p, '#sErr')).includes('지난 날짜'));
    await p.fill('#fExp', await day(p, 100)); await p.fill('#fDate', await day(p, 1)); await save(p); ok('내일 입고 막음', (await text(p, '#sErr')).includes('오늘보다 뒤'), await text(p, '#sErr')); await p.click('#dlg button:has-text("취소")'); eq('취소하면 그대로', qty(await item(p, '니트릴 장갑 M')), 28);
    await pick(p, 'A4 복사용지'); await p.click('.acts button:has-text("입고 기록")'); eq('사용기간 미리 채움', await p.inputValue('#fPeriod'), '90'); await p.fill('#fQty', '3'); ok('청구 예정일 다시 계산', (await text(p, '#sAfter')).includes(await day(p, 90)), await text(p, '#sAfter'));
    await p.fill('#fPeriod', '10'); ok('사용기간 임박이면 청구 필요', /정상 → 청구 필요/.test(await text(p, '#sAfter')), await text(p, '#sAfter')); await p.press('#fQty', 'Enter'); ok('청구 목록에 들어감', (await text(p, '#toasts')).includes('A4 복사용지'));
    await p.goto(URL_ + '#claim'); ok('청구 화면', (await text(p, 'main')).includes('A4 복사용지')); await p.click('main button:has-text("입고 기록")'); ok('청구 화면에서 바로 입고', (await text(p, '#dlgT')).includes('A4')); await p.click('#dlg button:has-text("취소")');
    await p.goto(URL_ + '#dash'); await pick(p, '드레싱 세트'); await p.click('.acts button:has-text("입고 기록")'); eq('소독물품 유효기간 자동', await p.inputValue('#fExp'), await day(p, 30)); await p.fill('#fDate', await day(p, -5)); eq('입고일을 바꾸면 따라감', await p.inputValue('#fExp'), await day(p, 25)); eq('오류 없음', p.errs, []);
  };

  T['사용과 폐기'] = async () => {
    const p = await open('dash', {}, '2027-03-01T10:00:00+09:00'); await p.clock.setFixedTime(new Date('2027-03-25T10:00:00+09:00')); await p.reload();
    ok('기간 지남 표시', (await text(p, '#grid tr:has-text("기관내관")')).includes('지남'), await text(p, '#grid tr:has-text("기관내관")')); await pick(p, '기관내관'); await p.click('.acts button:has-text("폐기하기")'); eq('지난 수량 채움', [await p.inputValue('#fOut'), await p.inputValue('#fWhy')], ['2', '유효기간 지남']); await save(p);
    const i = await item(p, '기관내관 7.0mm'), l = (await state(p)).logs.slice(-1)[0]; eq('지난 것만 빠짐', i.lots.map(x => x.qty), [4]); eq('폐기 기록', [l.type, l.qty, l.memo], ['discard', -2, '유효기간 지남']);
    await p.click('.acts button:has-text("사용·폐기")'); await p.fill('#fUse', '9'); await save(p); ok('많이 못 씀', (await text(p, '#sErr')).includes('4개')); await p.fill('#fUse', '0'); await p.click('[data-for="fUse"][data-d="1"]'); await save(p); eq('사용', qty(await item(p, '기관내관 7.0mm')), 3); eq('오류 없음', p.errs, []);
  };

  T['날짜가 지나면 저절로 청구 필요'] = async () => {
    const p = await open('dash', {}, '2028-01-05T09:00:00+09:00'), due = await p.evaluate(() => HM.itemView(HM.state.items.find(i => i.name === 'A4 복사용지'), HM.today(), HM.state.settings).due);
    const at = async n => { await p.clock.setFixedTime(new Date(await p.evaluate(([d, x]) => HM.addDays(d, x), [due, n]) + 'T09:00:00+09:00')); await p.reload(); return text(p, '#grid tr:has-text("A4 복사용지")'); };
    ok('15일 전에는 정상', !(await at(-15)).includes('청구')); ok('14일 전부터 청구 필요', /청구/.test(await at(-14))); ok('알림이 많아도 청구 필요는 따로 보임', /청구 필요 5건.*A4 복사용지|청구 필요 5건.*외 1건/.test(await text(p, '.alert')), await text(p, '.alert')); if (await p.isVisible('.al button:has-text("외 1건")')) { await p.click('.al button:has-text("외 1건")'); ok('외 1건을 누르면 모두 보임', (await text(p, '#grid')).includes('A4 복사용지')); await p.click('.tabs button:has-text("전체")'); } ok('지난 뒤에도 청구 필요', /청구/.test(await at(3)));
  };

  T['교체 기록'] = async () => {
    const p = await open('part'); ok('평균으로 계산', /180일.*2회 교체 평균.*D-5/.test(await text(p, 'tr:has-text("할로겐 램프")')), await text(p, 'tr:has-text("할로겐 램프")')); ok('1회는 기본 주기', /365일.*기본 권장 주기.*D-41/.test(await text(p, 'tr:has-text("산소포화도 센서")')));
    await p.click('button:has-text("교체 기록")'); await save(p); ok('소모품을 골라야 함', (await text(p, '#sErr')).includes('골라'));
    await p.selectOption('#fPart', { label: '산소포화도 측정기, 산소포화도 센서' }); ok('1회에서 2회가 되면 평균으로', /365일 \(기본 권장 주기\) → 324일 \(2회 교체 평균\)/.test(await text(p, '#sAfter')), await text(p, '#sAfter'));
    await p.fill('#fDate', await day(p, 1)); await save(p); ok('내일 교체 막음', (await text(p, '#sErr')).includes('뒤')); await p.fill('#fDate', await day(p, -324)); await save(p); ok('같은 날 두 번 막음', (await text(p, '#sErr')).includes('이미'));
    await p.fill('#fDate', await day(p, 0)); await p.fill('#fMemo', '정기 교체'); await save(p); const want = await day(p, 324), row = await text(p, 'tr:has-text("산소포화도 센서")'); ok('표가 바뀜', row.includes('324일') && row.includes(want), row);
    eq('기록 남음', (await state(p)).replacements.length, 4); ok('이력 표', (await text(p, 'main')).includes('정기 교체')); await p.click('#toasts button:has-text("되돌리기")'); eq('되돌리기', (await state(p)).replacements.length, 3);
    await p.goto(URL_ + '#dash'); await pick(p, '할로겐 램프'); await p.click('.acts button:has-text("교체 기록")'); await save(p); eq('교체 임박 풀림', (await tabs(p))[3], 0); ok('간격 보임', /175일/.test(await text(p, '.card'))); eq('오류 없음', p.errs, []);
  };

  T['내려받아 다시 올리기'] = async () => {
    const p = await open(); await p.click('.tool button:has-text("처방 건수 입력")'); await p.fill('#fRows tr[data-name="심전도 전극"] input', '7'); await save(p);
    const r = await p.evaluate(() => { const s = HM.state, d = HM.today(), o = {}; ['stock', 'part', 'log'].forEach(k => { const t = HM.tables[k](s, d), b = HM.readTable('a.xlsx', HM.writeXlsx([t])); const rows = b.sheets[0].rows, kind = k === 'stock' ? 'item' : k; o[k] = rows.slice(0, 12).map(x => x.map(String)); if (k !== 'log') { const g = HM.detect(rows, kind), pl = HM.plan(kind, rows, g.header, g.map, s); o[k + 'Plan'] = pl.count; } }); const back = HM.parseBackup(HM.backupText()); o.cases = back.logs.slice(-1)[0].cases; return o; }).catch(e => e.message);
    if (typeof r === 'string') return ok('파일 만들기', false, r);
    const find = (rows, t) => rows.find(x => x.join('|').includes(t)) || []; const head = k => r[k].find(x => x.includes('품목명') || x.includes('소모품명')) || [];
    ok('재고 파일에 남은 건수·일수', ['남은 건수', '하루 평균 사용량', '예상 사용 가능 일수'].every(c => head('stock').includes(c)), head('stock').join()); eq('심전도 남은 건수', find(r.stock, '심전도 전극')[head('stock').indexOf('남은 건수')], '53');
    ok('교체 이력 파일에 평균 주기', head('part').includes('평균 교체 주기(일)') && find(r.part, '할로겐 램프')[head('part').indexOf('평균 교체 주기(일)')] === '180', JSON.stringify(r.part.slice(0, 4))); ok('기록 파일에 건수', head('log').includes('건수')); eq('백업에 건수 남음', r.cases, 7);
    for (const k of ['stockPlan', 'partPlan']) ok('그대로 다시 올리면 바뀌는 것 없음 ' + k, r[k] && !r[k].error && !r[k].new && !r[k].update, JSON.stringify(r[k]));
  };

  T['좁은 화면'] = async () => {
    await Promise.all([[390, 740], [1024, 700], [1280, 720]].map(async ([w, h]) => {
      const p = await open('dash', { viewport: { width: w, height: h } });
      for (const n of ['입고 기록', '처방 건수 입력']) { await p.click('.tool button:has-text("' + n + '")'); const o = await p.evaluate(() => { const d = document.getElementById('dlg'), r = d.getBoundingClientRect(), f = d.querySelector('.df').getBoundingClientRect(); return [r.left >= 0 && r.right <= innerWidth + 1, f.bottom <= innerHeight + 1, d.scrollWidth <= d.clientWidth + 1]; }); eq(n + ' 창 ' + w, o, [true, true, true]); await p.click('#dlg button:has-text("취소")'); }
      for (const v of ['dash', 'stock', 'part', 'claim', 'log']) { await p.goto(URL_ + '#' + v); eq('가로 넘침 ' + v + w, await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true); }
    }));
  };

  const pickT = process.argv[2], names = Object.keys(T).filter(n => !pickT || n.includes(pickT));
  await Promise.all(names.map(n => T[n]().then(() => console.log('끝', n), e => { bad++; console.log('✗ 멈춤', n, e.message.split('\n').slice(0, 4).join(' ')); })));
  await b.close(); console.log('통과 ' + good + ', 실패 ' + bad); process.exit(bad ? 1 : 0);
})();
