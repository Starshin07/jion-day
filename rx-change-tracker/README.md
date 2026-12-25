# 처방변경 추적

안과 검사실에서 촬영 중 처방을 바꿔야 할 때(예: SPECTRALIS OCT 양안 → 단안), 요청이 지금 어디까지 갔는지 놓치지 않게 챙겨 주는 프로그램입니다.
인터넷 없이, 병원 안의 PC 여러 대(최대 30대)를 연결해서 쓰는 것이 목표입니다.

**주의: 이 저장소는 공개되어 있습니다. 실제 환자 자료, 프로그램이 만든 데이터 파일, 가리지 않은 아미스 화면을 여기에 올리지 마세요.**

## 만드는 순서

- [x] Step 1: 구조와 상태 흐름 설계 → [설계 문서](docs/design.md)
- [x] Step 2: 등록·상태 이동·지연 알림·검사와 사유 목록·저장과 복구·아미스 복사 문구
- [x] Step 3: 화면 (목록, 빠른 등록, 항상 위 미니 창, 알림, 문구 카드)
- [x] Step 4: 연습용 가짜 아미스, 설정, 아미스 연결 자리
- [ ] Step 5: 실행 파일(.exe) 만들기와 현장 점검표
- [ ] PC 30대를 잇는 통로: 병원 전산 답변을 받은 뒤 (설계 문서 4장)

지금은 **PC 한 대에서 연습용으로** 쓸 수 있습니다. PC끼리는 아직 이어지지 않으므로 PC마다 따로 저장됩니다.

## 켜 보기

실행 파일은 인터넷이 되는 윈도우 PC에서 만들고, 만들어진 파일만 병원 PC로 옮깁니다.

1. [python.org](https://www.python.org/downloads/)에서 파이썬을 설치합니다 (3.11 이상).
2. 이 폴더의 `build_exe.bat`을 두 번 누릅니다. 몇 분 걸립니다.
3. `dist` 폴더에 생긴 `RxChangeTracker.exe`를 두 번 누릅니다.

처음 켜면 역할을 묻습니다. **혼자 사용**을 고르면 모든 단추를 눌러 볼 수 있습니다.

**연습**: `메뉴 → 연습하기`를 누르면 가짜 아미스와 연습 검사자 창이 열립니다.

1. 가짜 아미스에서 환자를 고르고, 연습 창에서 `새 요청`을 등록합니다.
2. 가짜 아미스에서 처방을 바꾸고 `처방목록 다시 조회`를 누르면 확인 창이 뜹니다.
3. 접수대와 간호사 창도 가짜 아미스에서 엽니다. `시간 5분 보내기`로 지연 알림을 바로 볼 수 있습니다.

연습 기록은 따로 저장되고, 가짜 아미스 창을 닫으면 모두 지워집니다.

실행 파일을 만들지 않고 바로 켜려면 `pip install -r requirements.txt` 후 `python run.py`.

저장 위치는 `%LOCALAPPDATA%\RxChangeTracker`입니다. 이 폴더에는 환자 정보가 들어 있으므로 밖으로 옮기지 마세요.

## 고칠 때

| 위치 | 내용 |
| --- | --- |
| `rx_tracker/core/fsm.py` | 상태와 이동 규칙 |
| `rx_tracker/core/roles.py` | 역할별로 누를 수 있는 단추 |
| `rx_tracker/core/routing.py` | 어떤 일을 어느 PC에 알리는지 |
| `rx_tracker/core/settings.py` | 지연 기준 시간, 보관 기간처럼 모든 PC가 함께 쓰는 값. 대부분 `메뉴 → 설정`에서 바꿉니다 |
| `rx_tracker/core/catalog.py` | 검사·사유·직원·문구 카드 목록, 처음 들어 있는 값 |
| `rx_tracker/core/service.py` | 화면이 부르는 기능 전부 |
| `rx_tracker/storage/` | 저장, 백업, 복구 |
| `rx_tracker/adapters/` | 아미스 연결. 아미스 화면을 받으면 `screen.py`와 `profile.py`를 채웁니다 |
| `rx_tracker/ui/theme.py` | 색, 글자 크기 |
| `rx_tracker/ui/texts.py` | 알림 문장, 이름 가리기 |
| `rx_tracker/ui/sounds.py` | 알림음 |
| `rx_tracker/ui/actions.py` | 어떤 단추가 한 번 더 묻는지 |
| `rx_tracker/ui/` 나머지 | 창 모양 |

점검: 이 폴더에서 `python -m pytest` (Python 3.11 이상, `pip install pytest -r requirements.txt`)
