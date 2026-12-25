# 처방변경 추적

안과 검사실에서 촬영 중 처방을 바꿔야 할 때(예: SPECTRALIS OCT 양안 → 단안), 요청이 지금 어디까지 갔는지 놓치지 않게 챙겨 주는 프로그램입니다.
인터넷 없이 PC 한 대에서 실행됩니다.

**주의: 이 저장소는 공개되어 있습니다. 실제 환자 자료, 프로그램이 만든 데이터 파일, 가리지 않은 아미스 화면을 여기에 올리지 마세요.**

## 만드는 순서

- [x] Step 1: 구조와 상태 흐름 설계 → [설계 문서](docs/step1-design.md)
- [ ] Step 2: 등록·상태 이동·지연 계산·저장·아미스 복사 문구
- [ ] Step 3: 화면 (목록, 빠른 등록, 항상 위 미니 창, 알림)
- [ ] Step 4: 연습용 가짜 아미스와 설정 메뉴
- [ ] Step 5: 실행 파일(.exe) 만들기와 현장 점검표

아직 실행되는 프로그램은 없습니다. 지금 있는 것은 설계와 뼈대입니다.

## 고칠 때

| 위치 | 내용 |
| --- | --- |
| `rx_tracker/core/fsm.py` | 상태와 이동 규칙 |
| `rx_tracker/core/model.py` | 요청 한 건, 기록, 알림의 모양 |
| `rx_tracker/core/settings.py` | 지연 기준 시간, 보관 기간, 복사 문구 |
| `rx_tracker/core/ports.py` | 저장소·알림·아미스 연결의 약속 |
| `rx_tracker/core/service.py` | 화면이 부르는 기능 목록 |
| `rx_tracker/storage/` | PC 안에 저장하는 부분 |
| `rx_tracker/adapters/` | 아미스 연결. 아미스 화면을 받으면 여기만 바꿉니다 |
| `rx_tracker/ui/` | 화면 |

점검: 이 폴더에서 `python -m pytest` (Python 3.11 이상)
