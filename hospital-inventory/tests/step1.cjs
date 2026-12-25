// 완성된 '병원물품관리.html'을 실제 브라우저로 열어 Step 1 기능을 점검한다.  사용법: node tests/step1.cjs
const { chromium } = require('playwright'), fs = require('fs'), path = require('path'), os = require('os');
const URL_ = 'file://' + encodeURI(path.join(__dirname, '..', '병원물품관리.html')), FX = path.join(__dirname, 'fixtures');
const OUT = process.env.OUT || fs.mkdtempSync(path.join(os.tmpdir(), 'hm-')); fs.mkdirSync(OUT, { recursive: true });
let bad = 0, good = 0;
const eq = (name, got, want) => { const a = JSON.stringify(got), b = JSON.stringify(want); if (a === b) good++; else { bad++; console.log('✗', name, '\n   나온 값', a, '\n   맞는 값', b); } };
const ok = (name, v) => eq(name, !!v, true);
(async () => {
  const b = await chromium.launch({ env: Object.assign({}, process.env, { LC_ALL: 'C.UTF-8' }) });   // 한글 파일 이름을 쓰려면 필요
  const boss = async p => { await p.click('.me button:has-text("관리자 모드")'); await p.fill('#pw', '1234'); await p.press('#pw', 'Enter'); await p.waitForSelector('header.on'); };
  const open = async (hash, opt, admin) => {
    const c = await b.newContext(Object.assign({ viewport: { width: 1366, height: 768 }, offline: true, timezoneId: 'Asia/Seoul', locale: 'ko-KR', acceptDownloads: true }, opt));
    const p = await c.newPage(); p.setDefaultTimeout(6000); p.errs = []; p.on('pageerror', e => p.errs.push(e.message)); p.on('console', m => { if (m.type() === 'error') p.errs.push(m.text()); });
    await p.goto(URL_); if (admin) await boss(p); await p.goto(URL_ + '#' + (hash || 'dash')); return p;
  };
  const upload = async (p, f) => { await p.setInputFiles('#file', typeof f === 'string' ? path.join(FX, f) : f); await p.waitForSelector('#dlg[open], .err'); };
  const prev = p => p.$$eval('.prev tbody tr', rs => rs.map(r => [...r.children].map(c => c.textContent)));
  const chips = p => p.$$eval('.chip b', x => x.map(e => +e.textContent));
  const dl = async (p, sel) => { const [d] = await Promise.all([p.waitForEvent('download'), p.click(sel)]); p.dir = p.dir || fs.mkdtempSync(path.join(OUT, 'd-')); const f = path.join(p.dir, d.suggestedFilename()); await d.saveAs(f); return f; };
  const state = p => p.evaluate(() => JSON.parse(localStorage.getItem('hospital-supplies.v1')));
  const T = {};

  T['날짜와 수량 읽기'] = async () => {
    const p = await open();
    const r = await p.evaluate(() => { const d = (v, m) => { const x = HM.parseDate(v, m); return x.error ? 'ERR' : x.date; }, n = v => { const x = HM.parseQty(v); return x.error ? 'ERR' : x.n; };
      return { d: ['2027-03-15', '2027.3.5', '2027/3/5', '2027. 3. 5.', '2027년 3월 5일', '20270305', '27.03.05', '2027-03-15 13:20', '2027-03-15(월)', 46461, 20270815, '2028-02-29'].map(v => d(v)), e: ['2027-02-29', '2027-02-30', '2027-13-01', '03/15/27', '모름', 12, '2027-02'].map(v => d(v)), m: [d('2028-02', true), d('2027년 2월', true), d('2027.12', true)],
        n: ['1,240', '8박스', ' 12 EA', 3.5, '0', '１２'].map(n), ne: ['모름', '10~20', '8/10', '1,2,3개'].map(n), blank: [n(''), n('-'), d('-'), d('없음')],
        cal: [HM.addDays('2028-02-28', 1), HM.addDays('2028-02-29', 365), HM.addDays('2026-12-31', 1), HM.diffDays('2028-02-01', '2028-03-01'), HM.diffDays('2027-02-01', '2027-03-01'), HM.diffDays('2026-03-07', '2026-11-03')] }; });
    eq('바른 날짜', r.d, ['2027-03-15', '2027-03-05', '2027-03-05', '2027-03-05', '2027-03-05', '2027-03-05', '2027-03-05', '2027-03-15', '2027-03-15', '2027-03-15', '2027-08-15', '2028-02-29']);
    eq('틀린 날짜', r.e, ['ERR', 'ERR', 'ERR', 'ERR', 'ERR', 'ERR', 'ERR']); eq('달까지만 적힌 유효기간', r.m, ['2028-02-29', '2027-02-28', '2027-12-31']);
    eq('수량', r.n, [1240, 8, 12, 3.5, 0, 12]); eq('틀린 수량', r.ne, ['ERR', 'ERR', 'ERR', 'ERR']); eq('빈칸', r.blank, [null, null, null, null]);
    eq('윤년 계산', r.cal, ['2028-02-29', '2029-02-28', '2027-01-01', 29, 28, 241]); eq('오류 없음', p.errs, []);
  };

  T['현황판과 예시'] = async () => {
    const p = await open('dash', null, true); const s = await state(p);
    eq('예시 건수', [s.items.filter(i => i.kind === 'medical').length, s.items.filter(i => i.kind === 'supply').length, s.replacements.length], [5, 3, 3]);
    eq('현황 숫자', await p.$$eval('.tabs em', x => x.map(e => +e.textContent)), [10, 1, 1, 1, 7]);
    ok('램프 D-5', (await p.textContent('tr:has-text("할로겐 램프")')).includes('D-5'));
    ok('알림 3건', (await p.textContent('.alert strong')).includes('3건'));
    await p.click('.tabs button:has-text("유효기간")'); eq('유효기간만 보기', await p.$$eval('#grid .nm', x => x.map(e => e.textContent)), ['기관내관 7.0mm']);
    await p.click('.tabs button:has-text("전체")'); await p.fill('[data-in=q]', '응급카트'); eq('위치로 찾기', await p.$$eval('#grid .nm', x => x.map(e => e.textContent)), ['기관내관 7.0mm']);
    await p.fill('[data-in=q]', '없는물건'); ok('찾은 것 없음 안내', (await p.textContent('#grid')).includes('찾는 품목이 없습니다')); await p.click('text=검색과 분류 지우기');
    await p.click('.tree button:has-text("비품")'); eq('분류로 보기', await p.$$eval('#grid tbody tr', x => x.length), 3); await p.click('.tree button:has-text("전체")');
    await p.click('th button:has-text("현재재고")'); await p.click('th button:has-text("현재재고")'); eq('재고 많은 순', await p.$eval('#grid .nm', e => e.textContent), '일회용 주사기 5cc');
    await p.click('text=예시 지우고 시작하기'); await p.click('#ask button:has-text("취소")'); eq('취소하면 그대로', (await state(p)).items.length, 8);
    await p.click('text=예시 지우고 시작하기'); await p.click('#ask button[value=yes]'); await p.waitForSelector('#toasts .toast:has-text("지웠습니다")'); ok('빈 화면 안내', (await p.textContent('main')).includes('등록된 품목이 없습니다'));
    for (const v of ['stock', 'sterile', 'part', 'log', 'claim', 'file']) { await p.goto(URL_ + '#' + v); ok('빈 상태 ' + v, (await p.textContent('main')).length > 20); }
    await p.goto(URL_ + '#dash'); await p.click('text=예시 다시 보기'); eq('예시 다시 넣기', (await state(p)).items.length, 8);
    await p.reload(); eq('새로 고쳐도 남음', (await state(p)).items.length, 8); eq('오류 없음', p.errs, []);
  };

  T['소독 순환'] = async () => {
    const p = await open('sterile'); const it = async () => { const i = (await state(p)).items.find(x => x.name === '드레싱 세트'); return [i.lots.reduce((a, l) => a + l.qty, 0), i.used, i.cssd]; };
    ok('오늘 3 사용 3 내림', /오늘 3세트 사용, 3세트 소독으로 내림/.test(await p.textContent('.set')));
    await p.click('.set button:has-text("사용·내림")'); await p.fill('#sUsed', '2'); eq('내린 개수 자동', await p.inputValue('#sSent'), '2'); await p.fill('#sSent', '1');
    ok('미리 계산', /쓸 수 있음 5세트 → 3세트.*대기 0세트 → 1세트.*소독 중 3세트 → 4세트/s.test((await p.textContent('#sAfter')).replace(/ 세트/g, '세트')));
    await p.click('#dlg button:has-text("기록하기")'); eq('2 사용 1 내림', await it(), [3, 1, 4]); ok('오늘 합계', /오늘 5세트 사용, 4세트/.test(await p.textContent('.set')));
    await p.click('#toasts button'); eq('되돌리기', await it(), [5, 0, 3]);
    await p.click('.set button:has-text("사용·내림")');
    for (const [u, s, m] of [['6', '0', '지금 쓸 수 있는 것은 5'], ['2', '3', '내릴 수 있는 것은 2'], ['-1', '0', '0 이상'], ['1.5', '0', '0 이상'], ['0', '0', '적어 주세요']]) { await p.fill('#sUsed', u); await p.fill('#sSent', s); await p.click('#dlg button:has-text("기록하기")'); ok('막기 ' + u + '/' + s, (await p.textContent('#sErr')).includes(m)); }
    await p.fill('#sUsed', '5'); await p.fill('#sSent', '5'); await p.press('#sSent', 'Enter'); eq('모두 사용', await it(), [0, 0, 8]); ok('소독품 부족 표시', (await p.textContent('.set')).includes('소독품 부족'));
    await p.click('.set button:has-text("소독 완료")'); eq('기본 개수', await p.inputValue('#sQty'), '8'); await p.fill('#sQty', '9'); await p.click('#dlg button:has-text("기록하기")'); ok('초과 막기', (await p.textContent('#sErr')).includes('소독 중인 것은 8'));
    await p.fill('#sQty', '6'); const day = await p.inputValue('#sDate'); eq('유효기간 자동 +30일', await p.inputValue('#sExp'), await p.evaluate(d => HM.addDays(d, 30), day));
    await p.fill('#sDate', await p.evaluate(d => HM.addDays(d, -2), day)); eq('소독한 날을 바꾸면 따라감', await p.inputValue('#sExp'), await p.evaluate(d => HM.addDays(d, 28), day));
    await p.click('#dlg button:has-text("기록하기")'); eq('소독 완료', await it(), [6, 0, 2]);
    const r = await p.evaluate(() => { const t = '2027-01-10', i = { unit: '개', lots: [{ qty: 2, expiry: '2027-01-09' }, { qty: 3, expiry: '2027-01-10' }, { qty: 1, expiry: null }], used: 0, cssd: 0 }; const a = HM.sterileUse(i, { used: 1, sent: 0 }, t).item.lots; let e = ''; try { HM.sterileUse(i, { used: 5, sent: 0 }, t); } catch (x) { e = x.message; } const c = HM.sterileResend(i, t).item; return [a, e.includes('4'), c.lots.length, c.cssd, i.cssd]; });
    eq('기간 지난 것은 사용 안 됨, 당일은 됨', r, [[{ qty: 2, expiry: '2027-01-09' }, { qty: 2, expiry: '2027-01-10' }, { qty: 1, expiry: null }], true, 2, 2, 0]); eq('오류 없음', p.errs, []);
  };

  T['병원 엑셀 올리기'] = async () => {
    const p = await open('file', null, true); await upload(p, 'legacy.xlsx');
    eq('새로 등록·바뀜·그대로·오류', await chips(p), [6, 0, 0, 4]); const rows = await prev(p), by = n => rows.find(r => r[0] === String(n));
    ok('숫자 아님', by(9)[5].includes('"모름"은 숫자가 아닙니다')); ok('음수', by(10)[5].includes('0보다 작은')); ok('이름 없음', by(11)[5].includes('품목명이 비어')); ok('없는 날짜', by(12)[5].includes('달력에 없는 날짜'));
    ok('예시 지우기 기본 선택', await p.isChecked('[data-in=iWipe]')); await p.click('[data-act=doImport]'); await p.waitForSelector('#toasts .toast'); const s = await state(p);
    eq('등록 결과', s.items.map(i => [i.name, i.unit, i.safety, i.lots, i.location]), [['일회용 주사기 10cc', '개', 300, [{ qty: 1500, expiry: '2028-03-15' }], '중앙 창고'], ['일회용 주사기 20cc', '개', 200, [{ qty: 420, expiry: '2027-05-31' }], '중앙 창고'], ['멸균 장갑 7호', '켤레', 50, [{ qty: 80, expiry: '2027-02-28' }], '수술실'], ['알코올 솜', '통', 20, [{ qty: 45, expiry: '2027-04-20' }], '처치실'], ['에어웨이 3호', '개', 2, [{ qty: 5, expiry: '2027-08-15' }, { qty: 7, expiry: '2027-12-01' }], '응급카트']]);
    eq('예시는 지워짐', [s.sample, s.parts.length], [false, 0]); await p.goto(URL_ + '#file'); await upload(p, 'legacy.xlsx'); eq('다시 올리면 그대로', await chips(p), [0, 0, 6, 4]); ok('등록 버튼 잠김', await p.isDisabled('[data-act=doImport]')); await p.click('[data-act=closeDlg]');
    await upload(p, { name: '재고 수정.csv', mimeType: 'text/csv', buffer: Buffer.from('품목명,현재재고\n에어웨이 3호,9\n일회용 주사기 10cc,2000\n알코올솜,45\n새 물건,1\n새 물건,1\n다른 물건,1\n다른 물건,2\n') });
    eq('수정 파일', await chips(p), [2, 2, 1, 2]); await p.check('[data-in=iSkip]'); ok('새 것만 1건', (await p.textContent('[data-act=doImport]')).includes('1건')); await p.uncheck('[data-in=iSkip]'); await p.click('[data-act=doImport]'); await p.waitForSelector('#toasts .toast');
    const s2 = await state(p), L = n => s2.items.find(i => i.name === n).lots; eq('줄어들면 급한 유효기간부터 뺌', L('에어웨이 3호'), [{ qty: 2, expiry: '2027-08-15' }, { qty: 7, expiry: '2027-12-01' }]); eq('늘어난 것은 유효기간 없이', L('일회용 주사기 10cc'), [{ qty: 1500, expiry: '2028-03-15' }, { qty: 500, expiry: null }]);
    await p.goto(URL_ + '#file'); await p.click('[data-act=undoBig]'); await p.click('#ask button[value=yes]'); await p.waitForSelector('#toasts .toast:has-text("되돌렸습니다")'); eq('업로드 되돌리기', (await state(p)).items.length, 5); eq('오류 없음', p.errs, []);
  };

  T['여러 형식과 잘못된 파일'] = async () => {
    const p = await open('file', null, true);
    for (const f of ['cp949.csv', 'bom.csv', 'utf8.csv', 'utf16.txt']) { await upload(p, f); const r = await prev(p); eq('한글 ' + f, [r[0][2], r[0][3], r[0][4]], ['똠방각하 거즈, 대형', '15', '2027-06-30']); await p.click('[data-act=closeDlg]'); }
    await upload(p, 'x1904.xlsx'); let r = await prev(p); eq('1904 날짜·수식·섞인 글꼴', r.map(x => x.slice(1, 5)), [['새로 등록', '생리식염수 500ml', '24', '2028-02-29'], ['새로 등록', '포도당 5%', '12.5', '2028-02-29']]); await p.click('[data-act=doImport]'); await p.waitForSelector('#toasts .toast');
    const n = (await state(p)).items[0]; eq('특수 글자 그대로', n.note, '=위험 & <b>글자</b>'); await p.click('.nm'); eq('글자가 코드로 실행되지 않음', await p.$$eval('#dlg dd b', x => x.filter(e => e.textContent === '글자').length), 0); await p.click('[data-act=closeDlg]');
    const csv = fs.readFileSync(await (async () => { await p.goto(URL_ + '#file'); return dl(p, '[data-what=stock][data-ext=csv]'); })()); eq('UTF-8 BOM', [...csv.subarray(0, 3)], [0xEF, 0xBB, 0xBF]); ok('수식 막기', csv.toString().includes("'=위험 & <b>글자</b>"));
    for (const [f, m] of [['old.xls', '옛날 엑셀'], ['empty.csv', '빈 파일'], ['photo.xlsx', '엑셀(.xlsx)이나 CSV'], ['cut.xlsx', '손상']]) { await p.goto(URL_ + '#dash'); await p.goto(URL_ + '#file'); await upload(p, f); ok('안내 ' + f, (await p.textContent('.err')).includes(m)); }
    await p.goto(URL_ + '#dash'); await p.goto(URL_ + '#file'); await upload(p, 'headonly.xlsx'); ok('제목만 있는 파일', (await p.textContent('#dlg')).includes('내용이 없습니다')); await p.click('[data-act=closeDlg]');
    await upload(p, 'nohead.xlsx'); ok('칸을 못 찾음', (await p.textContent('#dlg .err')).includes('품목명, 현재재고')); await p.selectOption('#m-name', '0'); await p.selectOption('#m-qty', '1'); await p.selectOption('#m-location', '2'); eq('직접 맞추면 등록 가능', (await prev(p))[0].slice(1, 4), ['새로 등록', '체온계', '4']); eq('오류 없음', p.errs, []);
  };

  T['교체 이력 올리기'] = async () => {
    const p = await open('file', null, true); await upload(p, 'parts.xlsx'); eq('종류 알아서 고름', await p.inputValue('[data-in=iKind]'), 'part'); eq('결과', await chips(p), [3, 0, 1, 1]); ok('앞날 막기', (await prev(p))[0][4].includes('오늘보다 뒤'));
    await p.uncheck('[data-in=iWipe]'); await p.click('[data-act=doImport]'); await p.waitForSelector('#toasts .toast'); const s = await state(p); eq('장비·이력 수', [s.parts.length, s.replacements.length], [4, 6]); eq('주기 비면 180', s.parts.find(x => x.name === '제논 램프').defaultCycle, 180);
    eq('다음 교체일', await p.evaluate(() => { const st = HM.state, x = st.parts.find(q => q.name === '관구 필터'); return HM.partView(x, st.replacements, '2025-03-01', st.settings).next; }), '2026-02-28'); eq('오류 없음', p.errs, []);
  };

  T['내려받아 다시 올리기, 백업'] = async () => {
    const p = await open('file', null, true); const f1 = await dl(p, '[data-what=stock][data-ext=xlsx]'), f2 = await dl(p, '[data-what=stock][data-ext=csv]'), f3 = await dl(p, '[data-what=part][data-ext=xlsx]');
    for (const w of ['claim', 'log']) { await dl(p, `[data-what=${w}][data-ext=xlsx]`); await dl(p, `[data-what=${w}][data-ext=csv]`); } await dl(p, '[data-what=part][data-ext=csv]'); await dl(p, '[data-act=tpl][data-kind=item]'); await dl(p, '[data-act=tpl][data-kind=part]');
    for (const [f, n] of [[f1, 9], [f2, 9], [f3, 3]]) { await p.setInputFiles('#file', f); await p.waitForSelector('#dlg[open]'); eq('그대로 ' + path.basename(f), await chips(p), [0, 0, n + (f === f3 ? 0 : 1), 0]); await p.click('[data-act=closeDlg]'); }
    const j = await dl(p, '[data-act=backup]'), before = await state(p); await p.click('text=예시 지우고 시작하기'); await p.click('#ask button[value=yes]'); await p.waitForSelector('#toasts .toast:has-text("지웠습니다")'); eq('지움', (await state(p)).items.length, 0);
    await p.setInputFiles('#json', j); await p.waitForSelector('#ask[open]'); ok('복원 전 내용 보여 줌', (await p.textContent('#ask')).includes('8건')); await p.click('#ask button[value=yes]'); await p.waitForSelector('#toasts .toast:has-text("복원했습니다")'); const after = await state(p); for (const k of ['items', 'logs', 'parts', 'replacements', 'settings']) eq('복원 ' + k, after[k], before[k]);
    for (const [t, m] of [['{"a":1}', '백업 파일이 아닙니다'], ['그냥 글', '아니거나'], ['{"app":"hospital-supplies","version":1}', '빠져'], ['{"app":"hospital-supplies","version":9,"items":[],"parts":[],"logs":[],"replacements":[]}', '더 새 버전']]) { await p.setInputFiles('#json', { name: 'x.json', mimeType: 'application/json', buffer: Buffer.from(t) }); await p.waitForFunction(m => document.querySelector('#toasts').textContent.includes(m), m); good++; }
    eq('틀린 파일은 자료를 안 건드림', (await state(p)).items.length, 8); eq('오류 없음', p.errs, []);
  };

  T['화면 크기'] = async () => {
    await Promise.all([[1280, 800], [1366, 768], [1920, 1080], [1024, 768], [390, 844]].map(async ([width, height]) => { const p = await open('dash', { viewport: { width, height } });
      for (const v of ['dash', 'stock', 'sterile', 'part', 'log', 'claim', 'file']) { await p.goto(URL_ + '#' + v); const r = await p.evaluate(() => [document.documentElement.scrollWidth - innerWidth, Math.max(0, ...[...document.querySelectorAll('.scroll')].map(e => e.scrollWidth - e.clientWidth))]); ok(width + ' ' + v + ' 가로로 안 넘침', r[0] <= 0); if (width >= 1280) eq(width + ' ' + v + ' 표가 안 잘림', r[1], 0); } eq(width + ' 오류 없음', p.errs, []); }));
  };

  T['저장 문제와 창 두 개'] = async () => {
    const p = await open(), q = await p.context().newPage(); await q.goto(URL_ + '#sterile'); await q.click('.set button:has-text("사용·내림")'); await q.fill('#sUsed', '1'); await q.click('#dlg button:has-text("기록하기")'); await p.waitForFunction(() => document.querySelector('main').textContent.includes('4 / 8')); good++;
    await p.evaluate(() => localStorage.setItem('hospital-supplies.v1', '{깨진 자료')); await p.reload(); ok('깨진 자료 안내', (await p.textContent('.stop')).includes('손상')); eq('원본 보관', await p.evaluate(() => localStorage.getItem('hospital-supplies.broken')), '{깨진 자료');
    const c = await open(); await c.evaluate(() => { Storage.prototype.setItem = () => { throw new DOMException('x', 'QuotaExceededError'); }; }); await c.goto(URL_ + '#sterile'); await c.click('.set button:has-text("사용·내림")'); await c.fill('#sUsed', '1'); await c.click('#dlg button:has-text("기록하기")'); ok('저장 실패 알림', (await c.textContent('.stop')).includes('저장하지 못했습니다'));
  };

  const only = process.argv[2];
  await Promise.all(Object.keys(T).filter(k => !only || k.includes(only)).map(k => T[k]().then(() => console.log('끝', k), e => { bad++; console.log('✗ 멈춤', k, e.message.split('\n').slice(0, 3).join(' ')); })));
  await b.close(); console.log(`통과 ${good}, 실패 ${bad}`); process.exit(bad ? 1 : 0);
})();
