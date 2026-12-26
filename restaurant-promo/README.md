# 레스토랑 홍보영상 (세로 1080x1920, 22.5초)

사진, 음악, 가게 정보는 공개 저장소에 올리지 않았습니다. 파일 속 가게 이름 등은 임시 글자입니다. 다시 만들려면 아래 파일이 필요합니다.

1. 사진 2장: `python3 scripts/prepare-photos.py <스테이크 사진> <문어 사진>`
2. 글꼴: [Gowun Batang Bold](https://github.com/google/fonts/tree/main/ofl/gowunbatang)를 `assets/fonts/GowunBatang-Bold.ttf`로 저장
3. 음악: "Night on the Docks - Sax" (Kevin MacLeod, CC BY 3.0)의 13.1초부터 22.5초 분량을 `assets/music.mp3`로 저장. 영상을 올릴 때 출처 표시가 필요합니다.
4. 가게 정보: `shop-info.json`에 `menu1`, `menu2`, `shop`, `place`, `insta`, `shopsize`(가게 이름 글자 크기)를 적기
5. `python3 scripts/build.py shop-info.json` 실행 후 `renders/build/`에서 영상 만들기

| 파일 | 내용 |
| --- | --- |
| `index.html` | 전체 순서, 길이, 음악 |
| `compositions/steak.html` | 0~10.7초 스테이크 |
| `compositions/octopus.html` | 10.7~17.8초 문어 |
| `compositions/closing.html` | 17.8~22.5초 가게 정보 |
