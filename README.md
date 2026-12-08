# positive-progress-case-studies

히포크라테스의 친구들 회원을 위한 **해외 사례 분석집**입니다.
해외 환우들의 호전·투병 기록을 원문 그대로, 시간 순서대로 정리한 HTML을 모읍니다.

첫 화면: https://davidkangkr.github.io/positive-progress-case-studies/

## 파일명 규칙 (새 사례부터)

```
{이름}-case-{암종}-{community|expert}-{YYYY-MM-DD}[-vN].html
```

- **이름**: 사례 주인공의 Given name, 소문자 (`shawna`, `jenni`)
- **암종**: 영어, 하이픈으로 연결 (`colon-cancer`, `ovarian-cancer`, `NSCLC`)
- **community / expert**: 회원용 / 전문가용
- **날짜**: 정리한 날
- **-vN**: 고친 판. 숫자가 가장 큰 파일이 첫 화면에 연결됩니다 (`-vN`이 없으면 v1)

예: `shawna-case-colon-cancer-community-2026-12-08.html`

## 새 사례 추가

1. 위 규칙대로 이름을 붙인 HTML을 저장소 맨 위에 넣기
2. `build_index.py`의 `CASES`에 그 사례를 한 줄 추가
   (성별, 암종 분류, 대표 복용법, 병원 치료, 한 줄 요약, 검색어)
3. `python build_index.py` 실행 → `index.html` 갱신
4. `!`로 시작하는 경고가 없는지 확인하고 commit & push

새 대표 복용법이 생기면 `RX`에, 새 읽을거리는 `READING`에 한 줄 추가합니다.
`index.html`은 스크립트가 만드는 파일이라 직접 고치지 않습니다.

> 교육·정보 목적의 정리이며 의학적 조언이 아닙니다. 치료 결정은 담당 의료진과 상의하세요.
