// 안내 영상 대본. cap: 화면 자막, say: 읽는 글(다를 때만), run: 그 말을 하는 동안 화면에서 하는 일
// 시각은 말 속의 낱말로 적는다. 예: r.click('기록하기를', 고를곳) → "기록하기를" 이라고 말할 때 누름
const dlgOk = '#dlg .df .btn:last-child', row = n => '#grid tr:has-text("' + n + '")', nav = n => 'nav a:has-text("' + n + '")';
module.exports = [
  { card: 'title', lines: [
    { cap: '안녕하세요. 병원 물품관리 프로그램을 처음 쓰는 분을 위한 안내 영상입니다.' },
    { cap: '재고와 유효기간, 소독물품, 장비 소모품 교체일을 한곳에서 챙기는 프로그램이에요.' },
    { cap: '꼭 필요한 것만 일곱 가지로 나눠 천천히 보여 드릴게요.' }
  ] },
  { name: '열기와 첫 화면', lines: [
    { cap: '받은 파일을 두 번 누르면 바로 열립니다. 설치도 인터넷도 필요 없어요.', card: 'file' },
    { cap: '처음에는 연습용 예시가 들어 있습니다. 진짜 재고가 아니니 마음껏 눌러 보세요.', run: async r => { await r.cam(0, null); await r.mark('연습용', '.memo'); } },
    { cap: '맨 위 빨간 줄은 지금 꼭 확인할 물품입니다. 여기부터 보시면 됩니다.', run: async r => { await r.cam(0, ['.alert strong', '.alert .go >> nth=2'], 1.6); await r.mark('빨간', ['.alert strong', '.alert .go >> nth=0', '.alert .go >> nth=1', '.alert .go >> nth=2'], true); } },
    { cap: '아래 표는 급한 물품부터 차례로 보여 줍니다.', run: async r => { await r.cam(0, '.cols > .stack > .box', 1.3); await r.mark('급한', '#grid tbody'); } },
    { cap: '빨간색은 청구할 물품, 노란색은 날짜가 다가온 물품, 초록색은 괜찮은 물품입니다.', run: async r => { await r.cam(0, ['#grid tbody tr:nth-child(1)', '#grid tbody tr:nth-child(5)'], 1.75); await r.mark('빨간색', '#grid tbody tr:nth-child(1) td:nth-child(-n+2)'); await r.mark('노란색', ['#grid tbody tr:nth-child(2) td:nth-child(-n+2)', '#grid tbody tr:nth-child(3) td:nth-child(-n+2)']); await r.mark('초록색', ['#grid tbody tr:nth-child(4) td:nth-child(-n+2)', '#grid tbody tr:nth-child(6) td:nth-child(-n+2)']); } },
    { cap: '물품 이름을 누르면 오른쪽에 자세한 내용이 나옵니다.', run: async r => { await r.cam(0, null); await r.click('이름을', row('기관내관') + ' .nm'); await r.cam('오른쪽', '.card', 1.3); await r.mark('오른쪽', '.card'); } }
  ] },
  { name: '물품 찾기', lines: [
    { cap: "찾는 칸에 이름 일부만 적으면 됩니다. '장갑'이라고 적으면 장갑만 나와요.", say: '찾는 칸에 이름 일부만 적으면 됩니다. 장갑이라고 적으면, 장갑만 나와요.', run: async r => { await r.cam(0, '.cols > .stack > .box', 1.4); await r.click('이름', '[data-in=q]'); await r.type('장갑이라고', '[data-in=q]', '장갑'); await r.mark('장갑만', '#grid tbody'); } },
    { cap: '보관 위치로도 찾을 수 있고, 적은 글자를 지우면 전체가 다시 보입니다.', run: async r => { await r.wipe(0, '[data-in=q]'); await r.type('보관', '[data-in=q]', '중앙 창고'); await r.wipe('지우면', '[data-in=q]'); } }
  ] },
  { name: '처방·검사 건수 적기', lines: [
    { cap: '가장 자주 쓰는 기능입니다. [처방 건수 입력]을 누르세요.', say: '가장 자주 쓰는 기능입니다. 처방 건수 입력을 누르세요.', run: async r => { await r.cam(0, '.cols > .stack > .box', 1.3); await r.mark('처방', '.tool button:has-text("처방 건수 입력")'); await r.click('누르세요', '.tool button:has-text("처방 건수 입력")'); await r.cam('누르세요', '#dlg', 1.6, '', .5); } },
    { cap: '오늘 심전도 검사를 8번 했다면, 심전도 전극 칸에 8이라고 적습니다.', say: '오늘 심전도 검사를 여덟 번 했다면, 심전도 전극 칸에 팔이라고 적습니다.', run: async r => { const b = '#fRows tr[data-name="심전도 전극"]'; await r.click('심전도 전극 칸', b + ' input'); await r.type('팔이라고', b + ' input', '8'); await r.cam('팔이라고', '#dlg', 1.6, '', .3); } },
    { cap: '1건에 10개씩 쓰는 물품이라, 80개가 빠진 뒤의 재고를 미리 보여 줍니다.', say: '한 건에 열 개씩 쓰는 물품이라, 팔십 개가 빠진 뒤의 재고를 미리 보여 줍니다.', run: async r => { await r.mark('팔십', '#fRows tr[data-name="심전도 전극"]'); } },
    { cap: '[기록하기]를 누르면 재고가 바로 줄어듭니다. 직접 빼서 계산할 필요가 없어요.', say: '기록하기를 누르면 재고가 바로 줄어듭니다. 직접 빼서 계산할 필요가 없어요.', run: async r => { await r.click('누르면', dlgOk); await r.cam('누르면', '.cols > .stack > .box', 1.4, '', .4); await r.scroll('재고가', row('심전도 전극')); await r.mark('바로', row('심전도 전극')); } },
    { keep: true, cap: '잘못 적었다면 [되돌리기]를 누르세요. 방금 한 일이 취소됩니다.', say: '잘못 적었다면, 되돌리기를 누르세요. 방금 한 일이 취소됩니다.', run: async r => { await r.cam(0, null); await r.mark('되돌리기', '#toasts button:has-text("되돌리기")'); await r.click('누르세요', '#toasts button:has-text("되돌리기")'); await r.scroll('방금', row('심전도 전극')); await r.mark('취소', row('심전도 전극')); } }
  ] },
  { name: '청구와 입고 적기', lines: [
    { cap: '부족한 물품은 [청구 목록]에 저절로 모입니다.', say: '부족한 물품은, 청구 목록에 저절로 모입니다.', run: async r => { await r.click('청구', nav('청구 목록')); await r.cam('저절로', 'main tbody td:nth-child(-n+8)', 1.6); await r.mark('저절로', 'main tbody td:nth-child(-n+8)'); } },
    { cap: '[엑셀 내려받기]를 누르면 청구할 때 쓸 엑셀 파일이 만들어집니다.', say: '엑셀 내려받기를 누르면, 청구할 때 쓸 엑셀 파일이 만들어집니다.', run: async r => { await r.mark(0, 'main .btn.p'); await r.click('누르면', 'main .btn.p'); await r.cam('엑셀 파일이', null); await r.mark('엑셀 파일이', '#toasts .toast'); } },
    { cap: '주문한 물건이 들어오면 [입고 기록]을 누릅니다.', say: '주문한 물건이 들어오면, 입고 기록을 누릅니다.', run: async r => { await r.click('누릅니다', 'main tbody button:has-text("입고 기록")'); await r.cam('누릅니다', '#dlg', 1.6, '', .5); } },
    { cap: '들어온 수량과 유효기간을 적으세요. 유효기간이 없는 물품은 비워 두면 됩니다.', run: async r => { await r.click(.02, '#fQty'); await r.type('수량과', '#fQty', '20'); await r.cam('수량과', '#dlg', 1.6, '', .5); await r.date('적으세요', '#fExp', '2029-01-31'); await r.cam('적으세요', '#dlg', 1.6, '', .6); } },
    { cap: '저장하기 전에 무엇이 바뀌는지 보여 줍니다. 확인하고 [기록하기]를 누르세요.', say: '저장하기 전에 무엇이 바뀌는지 보여 줍니다. 확인하고, 기록하기를 누르세요.', run: async r => { await r.cam(0, '#dlg', 1.6); await r.mark('무엇이', '#sAfter'); await r.click('누르세요', dlgOk); await r.cam('누르세요', null, 0, '', .4); } },
    { cap: "현황판으로 돌아오면 '청구 필요'가 '정상'으로 바뀌어 있습니다.", say: '현황판으로 돌아오면, 청구 필요가 정상으로 바뀌어 있습니다.', run: async r => { await r.click('현황판으로', nav('현황판')); await r.scroll('청구 필요가', row('니트릴')); await r.cam('청구 필요가', '.cols > .stack > .box', 1.4); await r.mark('정상으로', row('니트릴')); } }
  ] },
  { name: '소독물품 적기', lines: [
    { cap: '드레싱 세트처럼 소독해서 다시 쓰는 물품은 [소독물품]에서 봅니다.', say: '드레싱 세트처럼 소독해서 다시 쓰는 물품은, 소독물품에서 봅니다.', run: async r => { await r.cam(0, null); await r.click('소독물품에서', nav('소독물품')); } },
    { cap: '전체 8개 중 지금 쓸 수 있는 것, 소독 중인 것, 오늘 쓴 개수가 한눈에 보여요.', say: '전체 여덟 개 중, 지금 쓸 수 있는 것, 소독 중인 것, 오늘 쓴 개수가 한눈에 보여요.', run: async r => { await r.cam(0, '.set > div:nth-child(2)', 1.7); await r.mark('지금', '.set > div:nth-child(2)'); await r.cam('오늘', '.set .today', 1.7); await r.mark('오늘', '.set .today'); } },
    { cap: '2개를 썼다면 [사용·내림 기록]을 누르고 숫자 2를 적습니다.', say: '두 개를 썼다면, 사용 내림 기록을 누르고, 숫자 이를 적습니다.', run: async r => { await r.cam(0, '.set .acts', 1.6); await r.click('누르고', '.set button:has-text("사용·내림")'); await r.cam('누르고', '#dlg', 1.6, '', .4); await r.type('숫자', '#sUsed', '2', true); await r.cam('숫자', '#dlg', 1.6, '', .4); } },
    { cap: '소독실로 내린 개수도 함께 적고 [기록하기]를 누르세요.', say: '소독실로 내린 개수도 함께 적고, 기록하기를 누르세요.', run: async r => { await r.mark(0, '#sSent'); await r.click('누르세요', dlgOk); await r.cam('누르세요', '.set > div:nth-child(2)', 1.6, '', .4); } },
    { cap: '소독이 끝나 돌아오면 [소독 완료]를 누릅니다. 새 유효기간은 저절로 계산돼요.', say: '소독이 끝나 돌아오면, 소독 완료를 누릅니다. 새 유효기간은 저절로 계산돼요.', run: async r => { await r.cam(0, '.set', 1.4); await r.click('누릅니다', '.set button:has-text("소독 완료")'); await r.cam('누릅니다', '#dlg', 1.6, '', .4); await r.mark('유효기간은', '#sExp'); await r.click(1.02, dlgOk); await r.cam(1.02, '.set > div:nth-child(2)', 1.6, '', .3); } }
  ] },
  { name: '장비 소모품 교체 적기', lines: [
    { cap: '현미경 램프처럼 장비에 들어가는 소모품은 [장비 소모품]에서 봅니다.', say: '현미경 램프처럼 장비에 들어가는 소모품은, 장비 소모품에서 봅니다.', run: async r => { await r.cam(0, null); await r.click('장비 소모품에서', nav('장비 소모품')); } },
    { cap: '새것으로 갈았다면 [교체 기록]을 누르고, 소모품과 날짜를 확인한 뒤 기록하세요.', say: '새것으로 갈았다면 교체 기록을 누르고, 소모품과 날짜를 확인한 뒤 기록하세요.', run: async r => { await r.click('누르고', 'main .btn.p:has-text("교체 기록")'); await r.cam('누르고', '#dlg', 1.6, '', .4); await r.pick('소모품과', '#fPart', '세극등 현미경, 할로겐 램프'); await r.cam('소모품과', '#dlg', 1.6, '', .4); await r.mark('확인한', '#sAfter'); await r.click(1, dlgOk); await r.cam(1, null, 0, '', .3); } },
    { cap: '두 번 이상 교체하면 평균 간격으로 다음 교체일을 알아서 계산해 줍니다.', run: async r => { const t = 'main .box:nth-of-type(1) tr:has-text("할로겐 램프") td:nth-child(n+5)'; await r.cam(0, t, 1.6); await r.mark('평균', t); } }
  ] },
  { name: '관리자 모드와 백업', lines: [
    { cap: '품목을 추가하거나 안전재고를 바꾸는 일은 관리자만 할 수 있습니다.', run: async r => { await r.cam(0, '.me', 1.5); await r.mark('관리자만', '.me button'); } },
    { cap: '[관리자 모드]를 누르고 비밀번호를 적으세요. 처음 비밀번호는 1234입니다.', say: '관리자 모드를 누르고 비밀번호를 적으세요. 처음 비밀번호는, 일 이 삼 사, 입니다.', run: async r => { await r.click('누르고', '.me button'); await r.cam('누르고', '#dlg', 1.6, '', .4); await r.type('일 이', '#pw', '1234'); await r.click(1.02, dlgOk); await r.cam(1.02, null, 0, '', .3); } },
    { cap: '들어간 뒤에는 꼭 새 비밀번호로 바꿔 주세요.', run: async r => { await r.mark('새 비밀번호', '.first'); } },
    { cap: '쓰던 엑셀 파일이 있다면 [엑셀과 백업]에서 한꺼번에 올릴 수 있어요.', say: '쓰던 엑셀 파일이 있다면, 엑셀과 백업에서 한꺼번에 올릴 수 있어요.', run: async r => { await r.click('엑셀과', nav('엑셀과 백업')); await r.cam('한꺼번에', '#drop', 1.45, '', -.3); await r.mark('한꺼번에', '#drop'); } },
    { cap: '자료는 이 컴퓨터에만 저장됩니다. 일주일에 한 번은 백업 파일을 받아 두세요.', run: async r => { const s = 'main section:has([data-act=backup])'; await r.scroll(0, '[data-act=backup]'); await r.cam(0, s, 1.6); await r.mark('일주일에', '[data-act=backup]'); await r.click('받아', '[data-act=backup]'); } },
    { cap: '연습이 끝났으면 [예시 지우고 시작하기]를 눌러 우리 병원 자료로 시작하세요.', say: '연습이 끝났으면, 예시 지우고 시작하기를 눌러, 우리 병원 자료로 시작하세요.', run: async r => { await r.cam(0, null); await r.click(.05, nav('현황판')); await r.cam('예시', '.memo button:has-text("예시 지우고")', 1.45); await r.mark('예시', '.memo button:has-text("예시 지우고")'); } }
  ] },
  { card: 'end', lines: [
    { cap: '이것만 기억하세요. 쓰면 건수 입력, 들어오면 입고 기록, 갈면 교체 기록입니다.' },
    { cap: '천천히 눌러 보면 금방 익숙해집니다. 봐 주셔서 고맙습니다.' }
  ] }
];
