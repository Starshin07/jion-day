// Step 3 점검: 관리자 비밀번호 잠금, 품목·분류·장비 고치기, 알림 기준, 데이터 초기화.  사용법: node tests/step3.cjs [이름일부]
const { chromium } = require('playwright'), crypto = require('crypto'), path = require('path');
const URL_ = 'file://' + encodeURI(path.join(__dirname, '..', '병원물품관리.html'));
let bad = 0, good = 0;
const eq = (name, got, want) => { const a = JSON.stringify(got), b = JSON.stringify(want); if (a === b) good++; else { bad++; console.log('✗', name, '\n   나온 값', a, '\n   맞는 값', b); } };
const ok = (name, v, seen) => { if (v) good++; else { bad++; console.log('✗', name, seen == null ? '' : '\n   화면 ' + seen); } };
(async () => {
  const b = await chromium.launch({ env: Object.assign({}, process.env, { LC_ALL: 'C.UTF-8' }) });
  const raw = async (hash, opt) => {
    const c = await b.newContext(Object.assign({ viewport: { width: 1366, height: 768 }, offline: true, timezoneId: 'Asia/Seoul', locale: 'ko-KR', acceptDownloads: true }, opt));
    const p = await c.newPage(); p.setDefaultTimeout(6000); p.errs = []; p.on('pageerror', e => p.errs.push(e.message)); p.on('console', m => { if (m.type() === 'error') p.errs.push(m.text()); });
    await p.goto(URL_ + '#' + (hash || 'dash')); return p;
  };
  const pw = async (p, v) => { await p.fill('#pw', v); await p.press('#pw', 'Enter'); };
  const boss = async (p, v) => { await p.click('.me button:has-text("관리자 모드")'); await pw(p, v || '1234'); };
  const open = async (hash, opt) => { const p = await raw('dash', opt); await boss(p); await p.waitForSelector('header.on'); await p.goto(URL_ + '#' + (hash || 'admin')); return p; };
  const state = p => p.evaluate(() => JSON.parse(localStorage.getItem('hospital-supplies.v1')));
  const item = async (p, n) => (await state(p)).items.find(i => i.name === n);
  const text = (p, sel) => p.textContent(sel).then(t => t.replace(/\s+/g, ' '));
  const save = p => p.click('#dlg .df .btn:last-child');
  const err = p => text(p, '#sErr');
  const yes = p => p.click('#ask button[value=yes]');
  const day = (p, n) => p.evaluate(x => HM.addDays(HM.today(), x), n);
  const sec = (p, n) => p.click('.tree button:has-text("' + n + '")');
  const row = n => '#grid tr:has-text("' + n + '")';
  const undo = p => p.click('#toasts button:has-text("되돌리기")');
  const T = {};

  T['비밀번호 잠금'] = async () => {
    const p = await raw(); ok('일반 모드에는 관리 메뉴 없음', !(await text(p, 'nav')).includes('관리')); ok('일반 모드에는 고치기 버튼 없음', !(await p.$('.adm')));
    await p.goto(URL_ + '#admin'); ok('주소로 들어와도 막힘', (await text(p, 'main')).includes('관리자만 볼 수 있는')); ok('막힌 화면에 자료 없음', !(await p.$('main table')));
    await p.click('main button:has-text("비밀번호 입력")'); await p.click('#dlg button:has-text("들어가기")'); ok('빈칸', (await err(p)).includes('적어 주세요'));
    await pw(p, '0000'); ok('틀리면 막힘', (await err(p)).includes('4번 더')); ok('아직 일반 모드', !(await p.$('header.on'))); await pw(p, '1234 '); ok('빈칸 붙으면 틀림', (await err(p)).includes('3번 더'));
    await pw(p, '1234'); await p.waitForSelector('header.on'); ok('처음 비밀번호 1234', (await text(p, 'main')).includes('품목 8건')); ok('처음 비밀번호 경고', (await text(p, '.first')).includes('새 비밀번호'));
    await p.click('.me button:has-text("끝내기")'); ok('끝내면 잠김', !(await p.$('header.on')) && !(await p.$('.adm'))); eq('현황판으로 돌아감', await p.evaluate(() => location.hash), '#dash');
    await boss(p); await p.waitForSelector('header.on'); await p.reload(); ok('새로 고치면 잠김', !(await p.$('header.on'))); eq('오류 없음', p.errs, []);
  };

  T['비밀번호 바꾸기'] = async () => {
    const p = await open(); await p.click('.first button');
    const fill = async (a, c, d) => { await p.fill('#pwNow', a); await p.fill('#pwNew', c); await p.fill('#pwAgain', d); await p.click('#dlg button:has-text("바꾸기")'); };
    await fill('1234', '123', '123'); ok('짧음', (await err(p)).includes('4자')); await fill('1234', 'abcd', 'abce'); ok('두 칸 다름', (await err(p)).includes('서로 다릅니다')); await fill('1234', '1234', '1234'); ok('처음 것과 같음', (await err(p)).includes('다른 것')); await fill('9999', '병동7층!', '병동7층!'); ok('지금 비밀번호 틀림', (await err(p)).includes('맞지 않습니다'));
    await fill('1234', '병동7층!', '병동7층!'); await p.waitForSelector('#dlg', { state: 'hidden' }); ok('경고 사라짐', !(await p.$('.first')));
    const st = await p.evaluate(() => [localStorage.getItem('hospital-supplies.auth'), HM.backupText()]); ok('글자 그대로 저장 안 함', !st[0].includes('병동7층') && /"hash":"[0-9a-f]{64}"/.test(st[0]), st[0]); ok('백업에 비밀번호 없음', !/hash|salt|병동7층/.test(st[1]));
    await p.reload(); await boss(p, '1234'); ok('예전 비밀번호 안 됨', (await err(p)).includes('맞지 않습니다')); await pw(p, '병동7층!'); await p.waitForSelector('header.on'); eq('오류 없음', p.errs, []);
  };

  T['다섯 번 틀리면 잠금, 오래 두면 잠금'] = async () => {
    const p = await raw(); await p.clock.install(); await p.reload(); await p.click('.me button'); for (let i = 0; i < 5; i++) await pw(p, 'x' + i); ok('다섯 번째에 잠금', (await err(p)).includes('60초'), await err(p));
    await pw(p, '1234'); ok('맞아도 기다려야 함', (await err(p)).includes('잠겼습니다')); await p.reload(); await p.click('.me button'); await pw(p, '1234'); ok('새로 고쳐도 잠금 유지', (await err(p)).includes('잠겼습니다'));
    await p.clock.fastForward(61000); await pw(p, '1234'); await p.waitForSelector('header.on'); ok('1분 뒤 풀림', true);
    await p.clock.fastForward(9 * 60000); await p.clock.runFor(11000); ok('9분에는 그대로', !!(await p.$('header.on'))); await p.click('.tree button:has-text("품목")'); await p.clock.fastForward(9 * 60000); await p.clock.runFor(11000); ok('누르면 다시 셈', !!(await p.$('header.on')));
    await p.click('button:has-text("품목 추가")'); await p.clock.fastForward(10 * 60000); await p.clock.runFor(21000); ok('10분 두면 잠김', !(await p.$('header.on'))); ok('열린 관리자 창도 닫힘', !(await p.isVisible('#dlg'))); eq('오류 없음', p.errs, []);
  };

  T['일반 모드에서 막는 일'] = async () => {
    const p = await raw('file'), before = await state(p), same = async () => JSON.stringify((await state(p)).items) === JSON.stringify(before.items), asks = async n => { ok(n + ' 비밀번호 물음', await p.isVisible('#pw')); await p.click('#dlg button:has-text("취소")'); };
    await p.click('button:has-text("파일 고르기")'); await asks('엑셀 올리기'); await p.setInputFiles('#file', { name: 'a.csv', mimeType: 'text/csv', buffer: Buffer.from('품목명,현재재고\n가,1\n') }); await asks('파일 넣기'); await p.click('button:has-text("백업 파일로 복원")'); await asks('복원'); await p.setInputFiles('#json', { name: 'a.json', mimeType: 'application/json', buffer: Buffer.from('{}') }); await asks('복원 파일');
    await p.click('button:has-text("예시 지우고")'); await asks('예시 지우기'); await p.click('button:has-text("예시 처음으로")'); await asks('예시 되돌리기'); ok('자료 그대로', await same());
    await p.setInputFiles('#file', { name: 'a.csv', mimeType: 'text/csv', buffer: Buffer.from('품목명,현재재고\n가,1\n') }); await pw(p, '1234'); await p.waitForSelector('.prev'); ok('비밀번호를 맞히면 하던 일로 이어짐', (await text(p, '#dlg')).includes('올리기 전에')); await p.click('#dlg button:has-text("취소")');
    const q = await raw(); for (const [btn, n] of [['.tool button:has-text("입고 기록")', '입고'], ['.tool button:has-text("처방 건수")', '처방 건수'], ['.acts button:has-text("사용·폐기")', '사용']]) { await q.click(btn); ok(n + '은 비밀번호 없이', !(await q.$('#pw')) && await q.isVisible('#sBy')); await q.click('#dlg button:has-text("취소")'); }
    await q.goto(URL_ + '#part'); await q.click('button:has-text("교체 기록")'); ok('교체 기록도 비밀번호 없이', !(await q.$('#pw'))); await q.click('#dlg button:has-text("취소")'); await q.goto(URL_ + '#file'); const [d] = await Promise.all([q.waitForEvent('download'), q.click('[data-act=backup]')]); ok('백업 받기도 비밀번호 없이', !!d);
  };

  T['품목 추가·고치기·삭제'] = async () => {
    const p = await open(); await p.click('button:has-text("품목 추가")'); await save(p); ok('이름 필요', (await err(p)).includes('품목명'));
    await p.fill('#aName', '니트릴장갑 m'); await save(p); ok('같은 이름 막음(띄어쓰기·대소문자)', (await err(p)).includes('이미 있습니다')); await p.fill('#aName', '알코올 솜 <b>대</b>'); await p.fill('#aCate', '주사와처치'); await p.fill('#aSafe', '-1'); await save(p); ok('음수 막음', (await err(p)).includes('안전재고'));
    await p.fill('#aSafe', '20'); await p.fill('#aUnit', '통'); await p.fill('#aPeriod', '366'); await p.fill('#aQty', '15'); await p.fill('#aIn', await day(p, 1)); await save(p); ok('앞날 입고 막음', (await err(p)).includes('오늘보다 뒤')); await p.fill('#aIn', await day(p, 0)); ok('추가하면 어떤 상태인지', (await text(p, '#sAfter')).includes('청구 필요'), await text(p, '#sAfter')); await save(p);
    let i = await item(p, '알코올 솜 <b>대</b>'); eq('추가됨', [i.category, i.unit, i.safety, i.periodDays, i.lots, i.kind], ['주사와 처치', '통', 20, 366, [{ qty: 15, expiry: null }], 'medical']); eq('기록도 남음', (await state(p)).logs.slice(-1)[0].memo, '새 품목 등록'); ok('이름이 코드로 바뀌지 않음', (await p.$$eval('#grid td b', x => x.length)) === 0);
    await p.click(row('알코올 솜') + ' button:has-text("고치기")'); ok('안전재고 칸부터', await p.evaluate(() => document.activeElement.id === 'aSafe')); await p.fill('#aSafe', '10'); ok('바뀌는 것만 보임', /안전재고 20 통 → 10 통 ?상태 청구 필요 → 정상/.test(await text(p, '#sAfter')), await text(p, '#sAfter')); await p.fill('#aName', '알코올 솜'); await save(p);
    i = await item(p, '알코올 솜'); eq('고쳐짐', [i.safety, i.lots[0].qty], [10, 15]); eq('지난 기록 이름도 바뀜', (await state(p)).logs.slice(-1)[0].itemName, '알코올 솜');
    await p.fill('[data-in=q]', '없는것'); ok('못 찾음', (await text(p, '#grid')).includes('찾는 품목이 없습니다')); await p.click('text=검색과 분류 지우기'); await p.fill('[data-in=q]', '알코올'); eq('찾기', await p.$$eval('#grid tbody tr', x => x.length), 1);
    await p.click('#grid button:has-text("삭제")'); await p.click('#ask button:has-text("취소")'); ok('취소하면 그대로', !!(await item(p, '알코올 솜'))); await p.click('#grid button:has-text("삭제")'); await yes(p); await p.waitForSelector('#toasts .toast'); ok('삭제', !(await item(p, '알코올 솜'))); eq('삭제 기록', (await state(p)).logs.slice(-1)[0].type, 'del'); await undo(p); ok('되돌리기', !!(await item(p, '알코올 솜')));
    await p.goto(URL_ + '#dash'); await p.click('#grid .nm:has-text("드레싱")'); await p.click('.adm button:has-text("고치기")'); ok('현황판에서도 고치기', (await text(p, '#dlgT')).includes('드레싱')); await p.selectOption('#aManage', 'consume'); await save(p); ok('소독 중인 것이 있으면 소모품으로 못 바꿈', (await err(p)).includes('소독 중')); await p.selectOption('#aManage', 'sterile'); await p.fill('#aSafe', '1.5'); await save(p); ok('소독물품 소수 막음', (await err(p)).includes('소수')); eq('오류 없음', p.errs, []);
  };

  T['재고 맞추기'] = async () => {
    const p = await open(); await p.click(row('기관내관') + ' button:has-text("재고 맞추기")'); await save(p); ok('안 바꾸면 저장 안 됨', (await err(p)).includes('바뀐 내용이 없습니다'));
    await p.fill('#aLots [data-i="0"][data-k=qty]', '-2'); await save(p); ok('음수 막음', (await err(p)).includes('1번째 줄')); await p.fill('#aLots [data-i="0"][data-k=qty]', '1'); await p.click('button:has-text("줄 추가")'); await p.fill('#aLots [data-i="2"][data-k=qty]', '3'); await p.fill('#aLots [data-i="2"][data-k=expiry]', await day(p, 100)); ok('미리 계산', (await text(p, '#sAfter')).includes('현재재고 6 개 → 8 개'), await text(p, '#sAfter')); await p.fill('#aWhy', '월말 실사'); await p.fill('#sBy', '수간호사'); await save(p);
    let i = await item(p, '기관내관 7.0mm'); eq('유효기간별로 맞춤', i.lots.map(l => l.qty), [1, 3, 4]); const l = (await state(p)).logs.slice(-1)[0]; eq('기록', [l.type, l.qty, l.after, l.memo, l.by], ['fix', 2, 8, '월말 실사', '수간호사']);
    await p.click(row('기관내관') + ' button:has-text("재고 맞추기")'); await p.click('#aLots tr:first-child button'); await p.click('#aLots tr:first-child button'); await p.click('#aLots tr:first-child button'); await save(p); eq('줄을 다 빼면 0', (await item(p, '기관내관 7.0mm')).lots, []);
    await p.click(row('드레싱') + ' button:has-text("재고 맞추기")'); await p.fill('#aCssd', '1'); await p.fill('#aUsed', '2'); await save(p); i = await item(p, '드레싱 세트'); eq('소독 수량', [i.used, i.cssd], [2, 1]); ok('무엇이 바뀌었는지 기록', (await state(p)).logs.slice(-1)[0].memo.includes('소독 중 3에서 1')); eq('오류 없음', p.errs, []);
  };

  T['분류'] = async () => {
    const p = await open(); await sec(p, '분류'); await p.click('section:has-text("의료용품 분류") button:has-text("분류 추가")'); await p.fill('#aOne', '보호 구'); await save(p); ok('이미 있는 분류', (await err(p)).includes('이미 있는')); await p.fill('#aOne', '수술용품'); await p.press('#aOne', 'Enter'); ok('빈 분류도 남음', (await text(p, 'tr:has-text("수술용품")')).includes('0건')); await p.reload(); await boss(p); await p.waitForSelector('header.on'); await sec(p, '분류'); ok('새로 고쳐도 남음', !!(await p.$('tr:has-text("수술용품")')));
    await p.click('tr:has-text("보호구") button:has-text("이름 바꾸기")'); await p.fill('#aOne', '수술용품'); ok('합침 안내', (await text(p, '#sAfter')).includes('합칩니다')); await save(p); eq('합쳐짐', (await item(p, '니트릴 장갑 M')).category, '수술용품'); ok('옛 분류 없음', !(await p.$('tr:has-text("보호구")')));
    await p.click('tr:has-text("수술용품") button:has-text("삭제")'); ok('품목은 남는다고 알림', (await text(p, '#ask')).includes("'기타'로 옮깁니다")); await yes(p); await p.waitForSelector('#toasts .toast'); eq('기타로 옮김', (await item(p, '니트릴 장갑 M')).category, '기타'); await p.click('tr:has-text("기타") button:has-text("삭제")'); ok('기타는 못 지움', (await text(p, '#toasts')).includes('지울 수 없습니다'));
    await sec(p, '품목'); await p.click('button:has-text("품목 추가")'); await p.selectOption('#aKind', 'supply'); eq('비품을 고르면 비품 분류가 나옴', await p.$$eval('#aCate-l option', x => x.map(o => o.value)), ['사무용품', '위생용품']); eq('오류 없음', p.errs, []);
  };

  T['장비와 소모품'] = async () => {
    const p = await open(); await sec(p, '장비'); await p.click('.bar button:has-text("추가")'); await p.fill('#aEquip', '세극등현미경'); await p.fill('#aName', '할로겐램프'); await save(p); ok('같은 소모품 막음', (await err(p)).includes('이미 있습니다'));
    await p.fill('#aName', '퓨즈'); await p.fill('#aCycle', '0'); await save(p); ok('주기 0 막음', (await err(p)).includes('1 이상')); await p.fill('#aCycle', '90'); await p.fill('#aLast', await day(p, -80)); ok('예상일 미리', (await text(p, '#sAfter')).includes(await day(p, 10))); await save(p);
    let s = await state(p), f = s.parts.find(x => x.name === '퓨즈'); eq('있는 장비에 붙음', [f.equipment, f.defaultCycle, s.replacements.filter(r => r.partId === f.id).length], ['세극등 현미경', 90, 1]);
    await p.click('tr:has-text("산소포화도 센서") button:has-text("고치기")'); await p.fill('#aCycle', '300'); ok('1회뿐이면 예상일이 바뀜', (await text(p, '#sAfter')).includes('다음 예상 교체일'), await text(p, '#sAfter')); await save(p); await p.click('tr:has-text("할로겐 램프") button:has-text("고치기")'); await p.fill('#aCycle', '100'); ok('2회 이상이면 평균을 쓴다고 알림', (await text(p, '#sAfter')).includes('평균 180일')); await save(p);
    await p.click('tr.group:has-text("세극등") button:has-text("이름 바꾸기")'); await p.fill('#aOne', '세극등 A'); await save(p); eq('장비 이름', (await state(p)).parts.filter(x => x.equipment === '세극등 A').length, 2);
    await p.goto(URL_ + '#part'); await p.click('tr:has-text("담당자 2") button:has-text("고치기")'); await p.fill('#aDate', await day(p, -355)); await save(p); ok('같은 날 막음', (await err(p)).includes('이미 있습니다')); await p.fill('#aDate', await day(p, -155)); ok('주기 다시 계산', (await text(p, '#sAfter')).includes('180일 → 200일'), await text(p, '#sAfter')); await save(p); ok('표에 반영', (await text(p, 'tr:has-text("할로겐 램프")')).includes('200일'));
    await p.click('tr:has-text("담당자 2") button:has-text("삭제")'); await yes(p); await p.waitForSelector('#toasts .toast:has-text("삭제")'); ok('1회가 되면 기본 주기로', /100일.*기본 권장 주기/.test(await text(p, 'tr:has-text("할로겐 램프")')));
    await p.goto(URL_ + '#admin'); await p.click('tr.group:has-text("세극등 A") button:has-text("장비 삭제")'); ok('함께 지워지는 것 알림', (await text(p, '#ask')).includes('소모품 2건, 교체 이력 2건')); await yes(p); await p.waitForSelector('#toasts .toast:has-text("장비를 삭제")'); s = await state(p); eq('이력까지 삭제', [s.parts.length, s.replacements.length], [1, 1]); eq('오류 없음', p.errs, []);
  };

  T['알림 기준과 초기화'] = async () => {
    const p = await open(); await sec(p, '설정'); await p.click('button:has-text("기준 바꾸기")'); await p.fill('#a-warnExpiryDays', ''); await save(p); ok('빈칸 막음', (await err(p)).includes('채워')); await p.fill('#a-warnExpiryDays', '10'); await p.fill('#a-warnReplaceDays', '60'); await save(p); eq('저장', [(await state(p)).settings.warnExpiryDays, (await state(p)).settings.warnReplaceDays], [10, 60]);
    await p.goto(URL_ + '#dash'); eq('현황판에 바로 반영', await p.$$eval('.tabs em', x => x.map(e => +e.textContent)), [10, 1, 0, 2, 7]); await p.goto(URL_ + '#admin'); await p.click('button:has-text("데이터 초기화")'); await save(p); ok('글자를 적어야 지움', (await err(p)).includes('초기화')); eq('아직 그대로', (await state(p)).items.length, 8);
    await p.fill('#aOne', '초기화'); await p.press('#aOne', 'Enter'); eq('엔터로는 안 지워짐', (await state(p)).items.length, 8); await save(p); const s = await state(p); eq('모두 지움', [s.items, s.logs, s.parts, s.replacements, s.categories, s.sample], [[], [], [], [], [], false]); eq('기준은 그대로', s.settings.warnExpiryDays, 10);
    for (const v of ['dash', 'stock', 'part', 'admin']) { await p.goto(URL_ + '#' + v); ok('빈 화면 ' + v, (await text(p, 'main')).length > 20); } for (const n of ['품목', '분류', '장비', '설정']) await sec(p, n);
    await p.goto(URL_ + '#file'); await p.click('button:has-text("데이터 초기화 하기 전으로")'); await yes(p); await p.waitForSelector('#toasts .toast:has-text("되돌렸습니다")'); eq('초기화 되돌리기', (await state(p)).items.length, 8); eq('오류 없음', p.errs, []);
  };

  T['검색과 필터 함께 쓰기'] = async () => {
    const p = await raw(), names = () => p.$$eval('#grid .nm', x => x.map(e => e.textContent)), find = v => p.fill('[data-in=q]', v), tab = n => p.click('.tabs button:has-text("' + n + '")'), cat = n => p.click('.tree button:has-text("' + n + '")');
    await find('중앙 창고'); eq('위치로', (await names()).sort(), ['니트릴 장갑 M', '손소독제 리필 500ml', '일회용 주사기 5cc']); await cat('비품'); eq('위치+분류', await names(), ['손소독제 리필 500ml']); await tab('청구 필요'); ok('셋을 겹쳐 하나도 없으면 안내', (await text(p, '#grid')).includes('찾는 품목이 없습니다')); await cat('의료용품'); eq('위치+분류+상태', await names(), ['니트릴 장갑 M']);
    await p.reload(); await find('장갑 니트릴'); eq('낱말 순서가 달라도', await names(), ['니트릴 장갑 M']); await find('  a4  '); eq('영어 소문자와 빈칸', await names(), ['A4 복사용지']); await find('할로겐램프'); eq('띄어쓰기 없이', await names(), ['할로겐 램프']); await find('.*'); ok('특수 글자도 오류 없음', (await text(p, '#grid')).includes('찾는 품목이 없습니다')); await find('');
    await tab('교체 임박'); eq('교체 임박만', await names(), ['할로겐 램프']); await tab('정상'); eq('정상만', (await names()).length, 7); await tab('전체'); await p.click('th button:has-text("현재재고")'); const up = await names(); eq('적은 순, 빈칸은 아래', [up[0], up.slice(-2).sort()], ['드레싱 세트', ['산소포화도 센서', '할로겐 램프']]); await p.click('th button:has-text("현재재고")'); const down = await names(); eq('많은 순에도 빈칸은 아래', [down[0], down.slice(-2).sort()], ['일회용 주사기 5cc', ['산소포화도 센서', '할로겐 램프']]);
    await p.goto(URL_ + '#stock'); await cat('소독물품'); eq('재고 화면 분류', await names(), ['드레싱 세트']); await cat('전체'); await find('응급'); eq('재고 화면 찾기', await names(), ['기관내관 7.0mm']); await p.goto(URL_ + '#log'); await p.selectOption('[data-in=logType]', 'case'); eq('기록 종류로', await p.$$eval('main tbody tr', x => x.length), 8); eq('오류 없음', p.errs, []);
  };

  T['비밀번호 계산과 백업 호환'] = async () => {
    const p = await raw(), words = ['', 'abc', '1234', '가나다', 'a'.repeat(55), 'a'.repeat(56), 'a'.repeat(64), 'x'.repeat(1000)]; const got = await p.evaluate(w => w.map(x => Array.from(HM.sha256(new TextEncoder().encode(x)), b => b.toString(16).padStart(2, '0')).join('')), words); eq('표준 계산과 같음', got, words.map(w => crypto.createHash('sha256').update(w).digest('hex')));
    const r = await p.evaluate(() => { const s = JSON.parse(HM.backupText()); delete s.categories; const old = HM.parseBackup(JSON.stringify(s)); s.categories = [{ kind: 'supply', name: '새 분류' }, { kind: 'supply', name: '새 분류' }, { name: '' }, null, 3]; const n = HM.parseBackup(JSON.stringify(s)); const t = Date.now(); try { HM.auth.change('1234', '새비번77', '새비번77'); } catch (e) { return e.message; } return [old.categories, n.categories, Date.now() - t < 1500]; }); eq('Step 2 백업도 열림', r, [[], [{ kind: 'supply', name: '새 분류' }], true]);
  };

  T['화면 크기와 많은 자료'] = async () => {
    await Promise.all([[390, 844], [1024, 768], [1280, 720], [1366, 768]].map(async ([w, h]) => {
      const p = await open('admin', { viewport: { width: w, height: h } }), fit = n => p.evaluate(() => document.documentElement.scrollWidth <= innerWidth).then(v => ok('가로 넘침 ' + n + ' ' + w, v)), dlg = async n => { eq(n + ' 창 ' + w, await p.evaluate(() => { const d = document.getElementById('dlg'), r = d.getBoundingClientRect(), f = d.querySelector('.df').getBoundingClientRect(), b = d.querySelector('.db'); return [r.left >= 0 && r.right <= innerWidth + 1, f.bottom <= innerHeight + 1, b.scrollWidth <= b.clientWidth + 1]; }), [true, true, true]); await p.click('#dlg button:has-text("취소")'); };
      if (w >= 1280) { for (const n of ['품목', '장비', '분류']) { await sec(p, n); ok('표가 다 보임 ' + n + w, await p.$$eval('.scroll', x => x.every(e => e.scrollWidth <= e.clientWidth + 1))); } await sec(p, '품목'); }
      await fit('품목'); await p.click('button:has-text("품목 추가")'); await dlg('품목 추가'); await p.click('#grid button:has-text("재고 맞추기") >> nth=0'); await dlg('재고 맞추기'); for (const n of ['분류', '장비', '설정']) { await sec(p, n); await fit(n); } await p.click('button:has-text("데이터 초기화")'); await dlg('초기화');
      for (const v of ['dash', 'stock', 'part']) { await p.goto(URL_ + '#' + v); await fit(v); }
    }));
  };

  const only = process.argv[2];
  await Promise.all(Object.keys(T).filter(k => !only || k.includes(only)).map(k => T[k]().then(() => console.log('끝', k), e => { bad++; console.log('✗ 멈춤', k, e.message.split('\n').slice(0, 4).join(' ')); })));
  await b.close(); console.log('통과 ' + good + ', 실패 ' + bad); process.exit(bad ? 1 : 0);
})();
