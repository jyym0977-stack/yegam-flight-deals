# 특가 항공권 (공개 페이지)

인천·김포 출발과 지방 출발 특가 항공권을 한곳에 모아, 몇 시간마다 자동으로
새로 확인해 보여주는 정적 페이지입니다. GitHub Pages로 배포합니다.

## 구조

```
index.html                  페이지 뼈대
style.css                   디자인 (예감마켓 무드 참고: 쑥빛 초록 상단, 하얀 여백, 얇은 실선)
app.js                      data.json을 읽어 탭·검색·필터·정렬 렌더링
data.json                   수집된 특가 데이터 (자동 생성, 직접 편집하지 않음)
scripts/fetch_deals.py      데이터 수집 스크립트 (Python 표준 라이브러리만 사용)
.github/workflows/update.yml  3시간마다 수집 → data.json 커밋 → Pages 배포
```

## 데이터 수집

`scripts/fetch_deals.py`가 아래 출처를 확인해 `data.json`을 만듭니다.

- 땡처리닷컴 오늘오픈 목록
- 모두투어 공동구매(할인항공) — 가격은 항공료+유류할증료+제세공과금 총액
- 대한항공 할인 쿠폰 프로모션 — 봇 차단이 걸리면 실패로 기록하고 이전 프로모션을 유지

한 출처가 실패해도 나머지는 갱신되고, 실패한 출처는 이전 데이터를 유지합니다.
전부 실패하면 `data.json`을 덮어쓰지 않습니다. 이전 데이터와 비교해
신규·가격 하락 표시를 붙입니다.

예약 링크 주의: 땡처리닷컴의 팝업 상세 페이지를 직접 열면 예약 버튼이
동작하지 않으므로, 노선으로 필터링된 목록 페이지로 연결합니다.

## 로컬 실행

```bash
python3 scripts/fetch_deals.py          # 데이터 수집 (선택)
python3 -m http.server 8000             # http://localhost:8000 에서 확인
```

`data.json`을 `fetch`로 읽기 때문에 파일로 직접 열면 안 되고 로컬 서버가 필요합니다.

## GitHub Pages 배포

1. 이 폴더를 GitHub 저장소(public)에 푸시합니다.
2. 저장소 **Settings → Pages → Build and deployment → Source**를
   **GitHub Actions**로 설정합니다.
3. **Actions** 탭에서 `특가 데이터 업데이트 및 Pages 배포` 워크플로를
   수동 실행(workflow_dispatch)해 첫 배포와 데이터 수집을 확인합니다.
4. 이후에는 3시간마다 자동 수집·배포됩니다. 주소는
   `https://<계정>.github.io/<저장소>/` 형태입니다.
5. 커스텀 도메인을 붙이려면 Settings → Pages → Custom domain에 도메인을
   넣고 DNS에 CNAME을 추가합니다.

첫 Actions 실행에서 확인할 것: 해외 서버에서 각 출처 접속이 막히지 않는지
(워크플로 로그의 `[ok]` / `[실패]` 줄). 막히는 출처가 있으면 그 출처는
이전 데이터가 유지되며, 페이지의 마지막 확인 시각으로 알 수 있습니다.

공개 주소: https://jyym0977-stack.github.io/yegam-flight-deals/

<!-- refresh -->

<!-- refresh 2026-12-19 00:05 -->

<!-- refresh 2026-12-19 09:43 -->

<!-- refresh 2026-12-19 09:55 -->

<!-- refresh 2026-12-19 11:22 -->

<!-- refresh 2026-12-19 14:05 -->

<!-- refresh 2026-12-19 15:21 -->

<!-- refresh 2026-12-19 17:52 -->

<!-- refresh 2026-12-19 18:51 -->

<!-- refresh 2026-12-19 19:51 -->

<!-- refresh 2026-12-19 20:02 -->

<!-- refresh 2026-12-19 21:21 -->

<!-- refresh 2026-12-19 22:20 -->

<!-- refresh 2026-12-20 00:20 -->

<!-- refresh 2026-12-20 01:21 -->

<!-- refresh 2026-12-20 05:22 -->

<!-- refresh 2026-12-20 05:50 -->

<!-- refresh 2026-12-20 07:52 -->

<!-- refresh 2026-12-20 10:22 -->

<!-- refresh 2026-12-20 13:08 -->

<!-- refresh 2026-12-20 14:51 -->

<!-- refresh 2026-12-20 18:38 -->

<!-- refresh 2026-12-20 22:38 -->

<!-- refresh 2026-12-21 04:38 -->

<!-- refresh 2026-12-21 10:38 -->
