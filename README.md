# 여권검산 — AI가 뽑은 나라, 내 여권으로 갈 수 있나

> GenRank.com 개발·영상 공모전 2027 · 개발 트랙 출품작 (MVP)
> GenRank.com 2026-52주(2026-12-20 에디션) + 외교부 해외안전여행·각국 공관 여권 규정(2026-12-25 확인)

## v5 업데이트 (2026-12-28) — 오인 감점 보완: API 응답 기반 · 상태 처리 · 다음 행동

1. **API 응답 기반 기본 결과** — 첫 방문에 보이는 기본 예시 결과(`인기 전체` GenRank.com 국가 카테고리 TOP 5 × 3월 도쿄 샘플 날짜 2027-03-12 출국 · 3박 · 여권 2027-08-20 만료)가 **첫 HTML에 정적으로 들어 있습니다**(`#result` 숨김 아님). API 응답이 도착하기 전에는 상단 배지 `API 연결 중…`, `#apiStatus`·결과 eyebrow·`#resultOrigin`·`#paradoxStatus`·`#crossStatus`·`#crossInsights` 모두 **`실시간 GenRank API 불러오는 중…`**만 표시합니다(기본 상태의 '저장 스냅샷' 표시 제거). 응답을 받으면 결과 카드 상단(`.result-eyebrow`)·`#resultOrigin`·`#apiStatus`·`#crossInsights`·`#crossStatus`·`#paradoxStatus`에 **`실시간 API · {측정 주} · {count}개국 수신`** 문구가 일관되게 표시됩니다. 실제 실패·빈 결과일 때만 **`임시 스냅샷 표시 중 · [다시 시도]`** 배너로 전환합니다.
2. **안정성 — API 상태 처리 정리** — `assets/app.js`의 API 상태 함수를 이름으로 드러냈습니다: `API_SLOW_MS = 1200` / `API_TIMEOUT_MS = 8000`, `showApiLoading()` · `showApiSlowNotice()`(1.2초 지연 경고) · `showApiLive()` · `showApiEmpty()`(`EMPTY_RANKINGS`·`EMPTY_FIELDS`·`NO_RANKINGS_FIELD`·`NO_RULE_COUNTRY`) · `showApiError()`(5xx·네트워크·8초 `AbortController` 타임아웃) · `retryApiFetch()`([다시 시도]/[다시 불러오기]). `#apiStatus`에 `data-slow-ms="1200"`·`data-timeout-ms="8000"`·`data-api-code`, 바로 아래 `#apiStateGuide`에 지연·빈 결과·오류 시 폴백/재시도 안내를 종이-잉크 톤으로 두었습니다(첫 HTML에서도 읽힘).
3. **핵심 기능 — 결과 뒤 다음 행동을 첫 HTML 기본 결과 카드에 정적 포함** — 기본 결과 카드 안에 **`최소 손실 대안 1클릭 전환`**(`[data-jump-country]`) · **`정부24 여권 재발급 신청 (온라인 재발급)`**(`a[data-action="renewal-gov24"]`, gov.kr 새 창) · **`재발급 알림 .ics 저장`**(`[data-card-ics]`, aria-label `재발급 마지노선 .ics 저장 — 마지노선 30일 전 · 재발급 권장일`) · **`출국 전 체크리스트`**(`[data-checklist-toggle]`)를 넣었습니다. JS가 실행되면 `applyDefaultSample()`이 같은 기준으로 다시 렌더해 버튼·링크가 실제로 작동합니다.
4. **다시 찾아올 이유** — `#myPassport` 헤더를 1줄로 정리: `내 여권 저장 — 다시 오면 바로: 출국 6개월 전 재발급 D-day · .ics 리마인더 · 최근 검산 3건 (이 브라우저에만 저장)`.
5. **탑승권 PNG 미세 간격** — `#receiptCard` Canvas(1080×1350)에서 하단 녹색 대안 박스 아랫줄을 16px 위로 올려(`boxTop = 938`) 아래 `기준일` 글자와 **11px** 간격을 띄웠습니다.

## 심사 확인 포인트 (코드 위치)

| 심사 항목 | 파일 · 함수 / 요소 | 실제 동작 | 재현 확인 방법 |
|---|---|---|---|
| 안정성 — 느린 응답 1200ms | `assets/app.js` `API_SLOW_MS = 1200`, `startApiSlowTimer()` → `showApiSlowNotice()` → `apiStatusBannerHTML()` | 응답이 1.2초 넘게 없으면 `#apiStatus[data-slow="1"]`에 `응답이 느립니다 — 실시간 API 불러오는 중…` 배너(최대 8초 후 중단 안내) | `tests/e2e.py` (B3) 요청을 1.45초 보류 후 `#apiStatus[data-slow="1"]`·`응답이 느립니다` 확인 · DevTools Network에서 `/api/genrank/...` 1.5초 지연 |
| 안정성 — 8초 타임아웃 | `assets/app.js` `API_TIMEOUT_MS = 8000`, `startApiTimeout(ctrl)` → `ctrl.abort()` → `showApiError()` → `apiErrorReason()` | 8초 안에 응답이 없으면 AbortController가 요청을 중단하고 `#apiStatus[data-api-state="error"]`에 `응답 시간 초과 — 8초 안에 응답이 오지 않아 중단` + `임시 스냅샷 표시 중` + `[다시 시도]` | DevTools Network에서 요청을 8초 넘게 보류하거나 오프라인 전환 |
| 안정성 — 빈 결과 | `assets/app.js` `inspectLiveRankings()` → `showApiEmpty(problem)` | HTTP 200이어도 `rankings[]`가 비었거나 필수 필드가 없으면 `#apiStatus[data-api-state="empty"][data-api-code="EMPTY_RANKINGS"]`(또는 `EMPTY_FIELDS`) + `빈 결과` 배너 + `[다시 시도]`(`#apiRetryBtn`) | `tests/e2e.py` (B2) 빈 배열·빈 필드 모의 응답 |
| 안정성 — 5xx·네트워크 오류 폴백 | `assets/app.js` `showApiError(err)` → `apiStatusBannerHTML()` · `retryApiFetch()` → `fetchLiveApi()` | `#apiStatus[data-api-state="error"][data-api-code="UPSTREAM_ERROR"]`에 `실시간 API 연결 실패(사유) — 임시 스냅샷 표시 중` + `[다시 시도]` 버튼. 누르면 같은 요청을 다시 보내 live로 복구 | `tests/e2e.py` (B) HTTP 500 모의 → `[다시 시도]` 클릭 → 200 복구 |
| 안정성 — 초기 상태 안내 | `scripts/build_site.py` `api_status_html()` · `api_state_guide_html()` | 첫 HTML의 `#apiStatus[data-api-state="loading"][data-slow-ms="1200"][data-timeout-ms="8000"]`와 `#apiStateGuide`(지연·빈 결과·오류 → 폴백/재시도 안내) | `curl -s https://passport-check-genrank.pages.dev/ \| grep -o 'id="apiStateGuide"'` |
| 데이터의 새 쓰임 — API 응답 기반 | `assets/app.js` `fetchLiveApi()` → `applyLiveRankings()` → `rankedUniverse()`·`topCategoryItems()` → `renderResult()` · `refreshAfterApiChange()` · `applyDefaultSample()` | 결과 카드의 나라·순서·순위·점수가 GenRank.com API v2 응답에서 나옵니다. 응답 전에는 `실시간 GenRank API 불러오는 중…`, 응답 후에는 `실시간 API · {측정 주} · {count}개국 수신`이 결과 카드 상단·`#resultOrigin`·`#apiStatus`·`#crossInsights`·`#crossStatus`에 일관 표시 | 페이지를 열고 `#apiStatus` · `#result .result-eyebrow` · `#crossInsights [data-cross-live]` 문구 확인 · `tests/e2e.py` (A) 모의 API 200(1위 베트남 555.1·2026-53주)로 카드 순서·점수 일치 확인 |
| 서버 프록시 | `functions/api/genrank/[[path]].js` `onRequest(context)` | 허용 경로만 통과(`categories/places-travel-countries/rankings` 등) · `language=ko`·`en`·`ja`만 통과 · API 키는 서버 환경변수 `GENRANK_API_KEY`에만 · 업스트림 8초 `AbortController` · 403 `PATH_NOT_ALLOWED` · 405 `METHOD_NOT_ALLOWED` · 502 `UPSTREAM_ERROR` · 503 `NO_API_KEY` | `curl -i 'https://passport-check-genrank.pages.dev/api/genrank/categories/places-travel-countries/rankings?language=ko'` → 200 · `curl -i 'https://passport-check-genrank.pages.dev/api/genrank/evil/path'` → 403 |
| 핵심 기능 — 결과 뒤 다음 행동 | `assets/app.js` `nextActionsHTML()` · `handleResultClick()` · 정적 조각 `scripts/static_result.json`(생성 `scripts/capture_static_result.py`) | 불가/주의 카드: `최소 손실 대안 1클릭 전환`(`[data-jump-country]`) · `정부24 여권 재발급 신청 (온라인 재발급)`(`a[data-action="renewal-gov24"]`) · `재발급 알림 .ics 저장`(`[data-card-ics]`) / 가능 카드: `출국 전 체크리스트`(`[data-checklist-toggle]`) | 첫 화면 기본 결과에서 바로 클릭 · `tests/e2e.py` (A2) 체크리스트 토글·.ics 다운로드·1클릭 전환·정부24 href · `curl -s .../ \| grep -c '최소 손실 대안 1클릭 전환'` → 3 |
| 다시 찾아올 이유 | `scripts/build_site.py` `my_passport_html()` · `assets/app.js` `renderMyPassport()` · `ddayHTML()` · `historyHTML()` · `buildDdayICS()` | `#myPassport` 1줄 헤더: 출국 6개월 전 재발급 D-day · .ics 리마인더 · 최근 검산 3건. 만료일 저장 → D-day 상태판·`.ics` 2종·최근 검산 3건 | 만료일 저장 후 새로고침 · `tests/e2e.py` 내 여권 저장·D-day·기록 3건 |
| 탑승권 PNG 간격 | `assets/app.js` `renderReceiptCanvas()` (`boxTop = 938`) | 하단 녹색 대안 박스 아랫줄과 `기준일` 글자 사이 11px | `tests/e2e.py` `v5: 탑승권 녹색 대안 박스 아랫줄과 '기준일' 글자 간격 8~12px (gap=11px)` |

## v4 업데이트 (2026-12-27) — 독창성·새 사실·디자인·OG·안정성 대응

1. **여권 생존 탑승권 / 탈락 영수증 (`#receiptCard`)** — 검산 결과 바로 아래에서 Canvas로 **1080×1350 PNG**를 실제로 그립니다. PASS/DENIED 출입국 도장(AI 1순위 나라 판정), `AI가 꼽은 TOP N 중 내 여권 생존율 XX%`, 탈락한 최고 AI 추천 나라와 부족 일수, 가장 점수 손실이 적은 대안 1곳, 기준일·GenRank 측정 주·`출처: GenRank.com`. `[PNG 저장]`(`canvas.toBlob` → `여권검산_탑승권_{출국일}.png`)·`[공유 링크 복사]`.
2. **GenRank × 여권 규정 교차 발견 (`#crossInsights`)** — ① AI 추천 착시율(Blind-Spot Index: 6개월 규정 나라 AI 점수 비중 vs 0~3개월 규정 나라 비중, 상위 10곳·상위 50곳 12개국) ② 점수 손실 최소 대안 쌍 TOP 3(문턱 3개월↑ 낮고 점수 차 최소) ③ **골든타임 절벽 타임라인(`#cliffTimeline`)** — 오늘~만료일 사이 6→3→1→0개월 절벽마다 사라지는 AI 점수 비중을 SVG 단계형 차트·정확한 날짜(D-day)로 ④ 한국어·영어(북미)·일본어 GenRank 지수 TOP 10 온도차 × 내 여권 생존율(`language=ko|en|ja` 실제 응답). 전부 실시간 API 재계산, 실패/오프라인 시 스냅샷 표시(2026-12-27 09:39 KST 실측 en/ja 스냅샷 포함).
3. **안정성 3상태** — `fetch()` 8초 `AbortController`, **1200ms 지연 시 ‘응답이 느립니다’ 안내**(`data-slow`), **HTTP 200 빈 결과 전용 배너**(`data-api-state="empty"`, `EMPTY_RANKINGS`·`EMPTY_FIELDS`·`NO_RANKINGS_FIELD`·`NO_RULE_COUNTRY`, `[다시 시도]`, 스냅샷 임시 표시), 500/네트워크 오류 배너 유지.
4. **20페이지 고유 OG 이미지** — `scripts/build_og.py`가 `assets/og/`에 1200×630 PNG 20장(`index.png`, `countries-{id}.png` 12, `purposes-{id}.png` 7) 생성. 모든 페이지 `og:image`·`og:image:width/height/type/alt`·`twitter:image`·`canonical` 절대 URL(하위 19페이지의 깨진 `…/../assets/og-image.png` 수정).
5. 프록시 `functions/api/genrank/[[path]].js`는 `language=ko`(기본)·`en`·`ja`만 통과(그 외 ko 고정).

## v3 업데이트 (2026-12-26) — 재심사 감점 5종 대응

1. **GenRank.com 연결** — 데이터가 나오는 모든 자리 옆에 원문 링크를 인라인으로 붙였습니다: 결과 카드 순위 배지·점수 옆 `GenRank 카테고리`·`이 나라 GenRank 페이지`·(질문 모드) `이 질문 GenRank 페이지` 칩, 역설 히어로 카테고리 원문, 막대 10행 각 `↗`, 질문 칩 8개 `↗`, 질문별 추천 21개 나라·질문 7개, 규칙 표 12개, 출처 질문 7개, `#apiStatus`·`#resultOrigin` 링크, 나라 페이지 `GenRank에서 보기` 버튼, 질문 페이지 제목 옆 버튼 — **20페이지 합계 338개**(첫 페이지 114개, 전부 `data.js`의 검증 URL).
2. **첫 화면에서 바로 쓰기** — 히어로를 제목 2줄+한 줄 안내로 압축하고, 검산기(목적 칩·출국일·기간·만료일·[여권 검산하기])와 샘플 5종이 **1280×720·390×844 첫 화면** 안에 들어옵니다. 설명 불릿은 결과 아래 접힌 `<details class="hero-more">`, 내 여권 저장·D-day는 결과 아래로 옮겼습니다.
3. **AI 추천 역설 리포트 강화** — **‘6개월 오해 바로잡기’ 스트립**(일본 0·몰디브 1·셰겐 3·6개월 8개국 + 실시간 GenRank 순위·점수), **‘내 여권 탈락 점수’ 계산기**(만료일 입력/`[6개월 남음]`·`[4개월 남음]`·`[1개월 남음]` → 상위 10곳 총점 중 몇 %·몇 점이 입국 불가인지와 갈 수 있는 최고 점수 1위를 실시간 API로 재계산).
4. **모바일 완성도** — 2열 입력칸·44px 터치 타깃·목적 칩/샘플 가로 스와이프·sticky 판정 바 여유 padding, 390·360 전 20페이지 가로 넘침 0.
5. **검색 노출 고유 주소** — 20페이지 모두 고유 `title`·`description`·`canonical`=`og:url`=`og:title` 일치, 모든 페이지에 `WebApplication`+`FAQPage` JSON-LD, 결과에 `공유 링크 복사`(?dep·nights·exp 상태 포함 주소).

## v2 업데이트 (2026-12-26) — 예선 심사 감점 4종 해소

1. **실시간 GenRank.com API v2가 1차 데이터** — 페이지를 열면 `GET /api/genrank/categories/places-travel-countries/rankings?language=ko&limit=50`을 바로 호출해, 결과 카드의 순위·점수·전주 순위, **AI 추천 역설 리포트**, 순위 순서를 그 응답(`rankings[]`, `week_start`, `meta.generated_at`, `total`)으로 만듭니다. 결과 바로 위 **API 상태 막대**에 `실시간 API 응답 · 2026-52주 · 86개국 중 50개국 수신 · 생성 09:47 KST`와 `다시 불러오기` 버튼을 표시합니다. 연결에 실패하면 `실시간 API 연결 실패(사유) — 마지막 저장 스냅샷으로 임시 표시 중 · 다시 시도` 배너가 뜨고 배지도 `스냅샷 · API 실패`로 바뀝니다. 저장 스냅샷(`assets/data.js`)은 **오류 시 대체용**으로만 씁니다.
2. **다시 찾아올 이유 — 내 여권 저장 · D-day 상태판** — 검산기 위 `내 여권 저장(이 브라우저에만 저장 · 로그인 없음)`에 만료일과 별명만 `localStorage`에 저장합니다(여권번호·이름·서버 전송 없음). 다시 열면 `내 여권 D-day 상태판`(만료 D-day, 동남아 6개월 기준 입국 마지노선, 셰겐 3개월·몰디브 1개월·일본 0개월 마지노선, 정상/6개월 주의/재발급 필요 등급)과 `.ics` 리마인더 2종(마지노선 30일 전 · 재발급 권장일), **최근 검산 기록 3건**(지난 검산 대비 비교 · 다시 보기)이 보입니다.
3. **AI 추천 역설 리포트 (`#paradox`)** — GenRank.com 국가 순위 상위 10곳의 점수 막대와 여권 허들(0/1/3/6개월 칸)을 나란히 놓고, API 배열에서 실시간으로 4개 인사이트를 계산합니다: ① 상위 10곳 중 6개월 기준 비율·점수 비중, ② 점수와 허들의 역설(최상위권 6개월 기준), ③ 6개월을 못 채우는 여권이어도 갈 수 있는 고점수·저허들 대안(저장 여권이 있으면 그 여권으로 동적 계산), ④ AI 6곳 패널 질문 7개 168개 답변 중 언급 횟수.
4. **결과 카드 안 다음 행동** — `불가`/`주의` 카드에는 **내 여권으로 지금 갈 수 있는 최고 점수 AI 추천지 1클릭 이동**(12개 나라를 현재 날짜로 다시 계산해 GenRank 점수 최고의 가능 나라로 전환), 정부24 재발급 신청, 재발급 알림 `.ics`가, `가능` 카드에는 이 조건으로 나라별 상세 규정 보기, 요약 복사·검산표 `.txt`, 출국 전 체크리스트(저장 유지)가 붙습니다.
5. **모바일 다듬기** — 결과를 스크롤하는 동안 하단에 붙는 가벼운 판정 요약 바(`sticky`), 390px 여백·카드 위계 정리, 숫자 `tabular-nums`, 가로 넘침 0.

## 무엇인가

해외여행을 예약하기 직전, **“AI가 1위로 꼽은 그 나라, 내 여권으로 정말 갈 수 있나?”**를 30초 만에 검산하는 웹 앱입니다.

- 사용자와 순간: 겨울·봄 여행을 앞두고 항공권·숙소를 결제하기 전, “여권 만료일이 6개월 안 남았는데 어디까지 갈 수 있지?”가 궁금한 순간.
- 입력: 여행 목적(GenRank.com 질문 7개 중 하나), 출국일, 여행 기간(박), 여권 만료일, (선택) 밤 비행기·나라 직접 선택.
- 출력: 그 질문에서 AI 6곳이 꼽은 나라 3곳(또는 직접 고른 나라)의 **판정(가능·주의·불가)**, 필요한 유효기한, **가장 늦은 입국일**, 잔여 유효기간 vs 필요 기준 막대그래프, “일본은 6개월 규정이 없다” 같은 사실 카드, 요약 복사·검산표 .txt·캘린더 .ics.

핵심 발견: “여권 6개월”은 만능 규칙이 아닙니다. GenRank.com이 “첫 해외여행으로 가기 좋은 나라” 1위로 꼽은 **일본은 잔여기간 6개월 규정이 없고**(체류기간 내 유효), “신혼여행” 1위 **몰디브는 1개월**, 이탈리아·스페인(솅겐)은 **출국일 기준 3개월**, 나머지 동남아·이집트·인도네시아는 **입국일 기준 6개월**입니다. 같은 날 출국해도 여권 만료일에 따라 나라별 판정이 갈립니다.

## 왜 이 작품인가 (GenRank.com 개발 트랙 기준)

- **GenRank.com API·데이터가 핵심**: 국가 카테고리 순위와 7개 질문의 “AI 서비스 6곳이 꼽은 나라 1~3위”를 화면의 핵심 결과(어떤 나라를 검산할지, 점수, 순위)에 씁니다.
- **다른 데이터와 결합**: 외교부 해외안전여행·주한/주재 공관·상대국 출입국 당국의 **여권 잔여 유효기간 규정**과 정부24 여권 재발급 안내(처리 8근무일·수수료)를 엮어, 순위표로는 할 수 없는 “내 여권 통과 판정 + 가장 늦은 입국일”을 만듭니다.
- **이미 많이 나온 형식이 아님**: AI 추천 점검 리포트, 순위 표·차트·지도 대시보드, AI 서비스 간 비교, API 위 챗봇·검색창이 아닙니다.
- **바로 이어 하는 일**: 가능/불가 판정에서 정부24 여권 재발급 신청, 캘린더 저장(.ics), 요약 복사·검산표 다운로드로 이어집니다.
- **개인정보 최소화**: 여권 번호·이름을 받지 않고 날짜 세 개만 브라우저 안에서 계산합니다.

## 실행

정적 사이트입니다. 빌드 도구 없이 바로 열립니다.

```bash
cd apps/genrank-mvp
python3 -m http.server 8000
# http://localhost:8000/index.html
```

정적 페이지를 다시 만들려면(선택):

```bash
python3 apps/genrank-mvp/scripts/capture_static_result.py         # v5: 기본 예시 결과 정적 조각(scripts/static_result.json) 재캡처
python3 apps/genrank-mvp/scripts/build_site.py --site-url https://passport-check-genrank.pages.dev --pretty-urls
```

- `capture_static_result.py`는 `index.html?static=1`을 headless Chromium으로 열어(API 호출 없음) `#result`의 실제 렌더 결과와 폼 상태(목적 칩·날짜)를 JSON으로 저장합니다. `build_site.py`는 그 조각을 첫 HTML의 `#result`와 폼에 그대로 넣습니다.
- `?static=1`은 API를 호출하지 않고 기본 예시 결과만 그리는 미리보기 모드입니다(정적 캡처용).
- `index.html` 첫 HTML은 `#apiStatus[data-api-state="loading"]`·`#apiStateGuide`·`#result`(기본 예시 결과, 숨김 아님)를 포함합니다.

## 데이터 모드: 스냅샷 vs 실시간 API

| 모드 | 언제 | 동작 |
|---|---|---|
| **실시간 API (배포 기본)** | `assets/config.js`의 `proxyBase: "/api/genrank"` + 서버 환경변수 `GENRANK_API_KEY` | 서버리스 프록시가 GenRank.com API v2를 호출. 화면 배지 `실시간 API · YYYY-WW주`, 결과 위 상태 막대에 수신 국가 수·생성 시각 표시. 결과 카드·역설 리포트·차트가 이 응답으로 만들어짐 |
| **오류 대체(저장 스냅샷)** | 실시간 API 호출 실패 (HTTP 4xx/5xx·네트워크·시간 초과) | 빨간 배너 `실시간 API 연결 실패(사유) — 마지막 저장 스냅샷으로 임시 표시 중 · 다시 시도`, 배지 `스냅샷 · API 실패`, 결과 카드에 `스냅샷 대체` 태그. 빈 화면 없음 |
| **스냅샷 모드** | `proxyBase`가 빈 문자열일 때만 | `assets/data.js`에 묶인 GenRank.com 2026-52주 공개 스냅샷만 사용. 외부 요청 0건. 배지 `스냅샷 2026-52` |
| **실시간 API** | `proxyBase: "/api/genrank"` + 서버 환경변수 `GENRANK_API_KEY` | 서버리스 프록시가 GenRank.com API v2를 호출. 화면 배지 `실시간 API · YYYY-WW주` |

> ⚠️ **공모전 예선 기준 “GenRank.com API를 씀”을 충족하려면 실시간 API 모드로 배포해야 합니다.**
> 스냅샷 모드는 로컬 데모·오프라인 테스트용입니다. 제출 전 `assets/config.js`의 `proxyBase`를 `"/api/genrank"`로 바꾸고 Netlify 환경변수에 API 키를 넣은 뒤, 화면 배지가 “실시간 API”인지 확인하세요.

### 실시간 API 모드 (Netlify)

1. GenRank.com 공모전 참가 등록(Google 로그인 + 문자 인증) 후 받은 API 키를 **브라우저 코드·저장소에 넣지 않습니다.**
2. Netlify에 `apps/genrank-mvp` 폴더를 배포합니다(`netlify.toml`의 `publish = "."`, `functions = "netlify/functions"`).
3. Netlify 사이트 설정 → Environment variables → `GENRANK_API_KEY`에 키를 넣고 재배포합니다.
4. `assets/config.js`를 한 줄 바꿉니다.
   ```js
   window.GENRANK_CONFIG = { proxyBase: "/api/genrank" };
   ```
5. 배포 주소를 `SITE_URL`로 다시 빌드(`python3 scripts/build_site.py --site-url https://...`)하고 커밋·재배포하면 페이지별 canonical/og:url/sitemap.xml까지 채워집니다.

프록시는 `netlify/functions/genrank.js`(Netlify Functions 핸들러)이며:
- API 키는 `process.env.GENRANK_API_KEY`에서만 읽고 응답·화면에 내보내지 않습니다.
- 허용 경로만 넘깁니다: `categories/places-travel-countries`, `categories/places-travel-countries/rankings`, `questions/{slug}/results`, `questions/results`, `runs`, `models`.
- `language=ko` 고정, 8초 타임아웃, 응답 6시간 캐시(`s-maxage=21600`) — 주간 측정(일요일 KST)이 새로 나오면 자동으로 새 주를 읽습니다.
- API 호출 실패·쿼터 초과(429)·키 미설정 시 화면은 번들 스냅샷으로 계속 동작하고 배지가 `스냅샷 … (API 연결 실패)`로 바뀝니다(빈 화면 없음).

### 쓰는 GenRank.com API v2 경로

| 경로 | 어디에 쓰나 |
|---|---|
| `GET /categories/places-travel-countries` | 국가 카테고리(브랜드 86개, 질문 7개) 메타 |
| `GET /categories/places-travel-countries/rankings?language=ko&limit=50` | 실시간 모드에서 국가별 순위·점수·전주 순위 갱신 |
| `GET /questions/{slug}/results?language=ko` | 질문별 상위 3곳 스냅샷의 원본(빌드 시 확인) |
| `GET /runs?language=ko&weeks=2` | 최신 완료 주 확인 (`scripts/refresh_snapshot.py`) |
| `GET /models?language=ko` | 패널 6곳 가중치 표기 |

질문 슬러그 7개: `travel-countries-best-general-2`(첫 해외여행), `travel-countries-best-general-5`(겨울에 따뜻한 곳), `travel-countries-best-general-4`(물가 싼 곳), `countries-visit-ko`(여행하기 가장 좋은 곳), `travel-countries-best-general-6`(신혼여행), `travel-countries-best-general-3`(효도여행), `travel-countries-best-general`(역사·문화).

키를 서버에서만 쓰는 스냅샷 갱신 스크립트:

```bash
GENRANK_API_KEY=grk_... python3 scripts/refresh_snapshot.py
```

## 데이터 출처와 정직성

- **GenRank.com** — 2026-52주(2026-12-20 에디션, 방법론 v7.2) 공개 페이지에서 2026-12-25 확인한 국가 카테고리·질문별 순위 스냅샷. 화면 곳곳에 “출처: GenRank.com”, 측정 주, 원문 링크(국가 카테고리·질문·각 나라 페이지)를 붙였습니다.
- **외교부·각국 공관** — 2026-12-25 확인. 12개 나라의 규정 요지와 1차 출처 링크는 `scripts/build_site.py`의 `COUNTRIES`와 `index.html#rules`에 있습니다.
  - 일본: 잔여기간 제한 없음(체류기간 내 유효) — 주부산일본국총영사관 Q&A, 주오사카 대한민국 총영사관
  - 대만: 입국일 기준 6개월 — 주타이베이 대한민국 대표부
  - 싱가포르: 입국일 기준 6개월 — 싱가포르 ICA, 주싱가포르 대한민국 대사관
  - 태국: 입국일 기준 6개월(안전 계산) — 외교부 해외안전여행, 주태국 대한민국 대사관
  - 베트남: 입국일 기준 6개월 — 주베트남 대한민국 대사관 FAQ(2026-12-15)
  - 필리핀: 입국일 기준 6개월 — 주필리핀 대한민국 대사관, 필리핀 관광부
  - 라오스: 입국일 기준 6개월(180일) — Lao eVisa FAQ, 주라오스 대한민국 대사관
  - 이탈리아·스페인: 솅겐 출국일 기준 3개월 + 최근 10년 내 발급 — EU Your Europe, 솅겐 국경 규정, 주스페인 대한민국 대사관, 스페인 내무부
  - 몰디브: 입국일 기준 1개월 — Maldives Immigration(2026-09-10 갱신), 외교부 해외안전여행, Maldives Mission FAQ(2026-12-15)
  - 이집트: 입국일 기준 6개월 — 주이집트 대한민국 대사관
  - 인도네시아: 입국일 기준 6개월 — 인도네시아 관광부 안내, 이민국 e-Visa 포털
- **재발급 안내** — 정부24 여권 재발급 온라인 신청, 외교부 여권안내(처리 8근무일, 58면 52,000원 등), 2026-12-25 확인.
- **허위 수치·가짜 사용자 수·가짜 API 연동 표시 없음.** 스냅샷 모드에서는 “스냅샷”이라고 명시하고, 실시간 모드에서만 “실시간 API” 배지를 씁니다. 검산 결과는 참고용이며 최종 입국 허가는 항공사·현지 심사관의 권한임을 화면과 요약에 적습니다.

## 판정 규칙

1. `현지 입국일 = 출국일 (+ 밤 비행기면 +1일)`, `귀국일 = 입국일 + 박 수`.
2. 나라별 규칙(`assets/data.js`의 `countries[*]`):
   - `from_entry`(대만·싱가포르·태국·베트남·필리핀·라오스·몰디브·이집트·인도네시아): `입국일 + N개월`(달력 개월, 말일 보정)까지 여권이 유효해야 함. 몰디브는 1개월, 나머지는 6개월.
   - `from_departure`(이탈리아·스페인): `셰겐 최종 출국일(귀국일) + 3개월`까지 유효해야 함.
   - `no_fixed`(일본): 별도 잔여기간 제한 없음. `귀국일`까지 유효하면 됨.
3. 필요 기한은 `max(규칙 기한, 귀국일)`.
4. 판정: 만료일이 필요 기한보다 앞서거나 여행 중 만료되면 **불가**, 충족하지만 여유가 7일 이하이면 **주의**, 그보다 여유가 있으면 **가능**.
5. **가장 늦은 입국일**: 만료일에서 규칙 기간을 역산하고, 규칙 기한이 만료일을 넘지 않도록 하루씩 보정.

## 파일 구조

```
genrank-mvp/
├─ index.html                    메인(검산기·질문별 추천·나라별 규정·출처/FAQ 모두 첫 HTML에 정적 포함)
├─ countries/{id}.html           12개 나라별 규정 페이지(각자 title·description·og:image)
├─ purposes/{slug}.html          7개 질문별 AI 추천 3곳 페이지
├─ assets/
│  ├─ styles.css                 Pretendard 기반 에디토리얼 디자인, 1020/820/520px 반응형
│  ├─ app.js                     규칙 엔진·실시간 GenRank API v2(상태 막대·오류/빈 결과/느린 응답)·역설 리포트·교차 발견·탑승권 PNG·내 여권 저장/D-day·카드 다음 행동·차트(SVG)·복사/다운로드(.txt/.ics/.png)·URL/localStorage
│  ├─ data.js                    GenRank.com 2026-52주 스냅샷 + 나라별 규정 + 샘플 5종 + i18n(en/ja 실측 스냅샷)
│  ├─ config.js                  proxyBase 설정(배포 기본 "/api/genrank")
│  ├─ og/                        페이지별 OG 이미지 20장(1200×630 PNG, build_og.py 생성)
│  ├─ og-image.png               1200×630 공유 그림(v3 이전 공용 — v4부터 미참조)
│  └─ fonts/                     Pretendard 서브셋(OFL 1.1) — Regular/SemiBold/ExtraBold
├─ functions/api/genrank/[[path]].js   Cloudflare Pages Functions 프록시(/api/genrank/*, language=ko|en|ja)
├─ netlify.toml, netlify/functions/genrank.js   Netlify 프록시(선택·미변경)
├─ scripts/build_site.py         스냅샷 데이터·정적 페이지 빌더(빌드 시 OG 20장 생성)
├─ scripts/build_og.py           페이지별 OG 이미지 생성기(Pillow·Pretendard)
├─ scripts/capture_static_result.py  v5: 기본 예시 결과 정적 조각 캡처(Playwright)
├─ scripts/static_result.json    v5: 첫 HTML에 넣는 기본 예시 결과 조각(#result)·폼 상태
├─ scripts/refresh_snapshot.py   API 키로 주간 스냅샷 갱신
├─ scripts/og.html               OG 이미지 원본
├─ tests/e2e.py                  Playwright 헤드리스 E2E (v5 1,130검사: 기본 결과·상태 3종·탑승권 PNG 간격·교차 발견·OG 20장·모바일)
├─ robots.txt, site.webmanifest
└─ README.md
```

## 심사 기준 대응 (개발 트랙)

| 항목 | 작품에서 확인할 곳 |
|---|---|
| 독창성 | AI 추천 나라를 여권 규정과 대조해 “내 여권 통과 판정 + 가장 늦은 입국일”을 내는 형식. 같은 날짜라도 목적·여권 만료일에 따라 결과가 달라짐. |
| 데이터의 새 쓰임 | GenRank.com 질문별 1~3위 + 국가 카테고리 순위를 외교부·공관 여권 규정, 정부24 재발급 안내와 결합. **기본 예시 결과의 나라·순위·점수는 실시간 API 응답에서 나오고**, 응답 전엔 `실시간 GenRank API 불러오는 중…`, 응답 후엔 `실시간 API · {측정 주} · {count}개국 수신`을 결과 상단·`#apiStatus`·`#crossInsights`에 표시. “일본 0개월·몰디브 1개월·셰겐 3개월” 같은 사실을 화면 `여기서 나온 사실`에 근거와 함께 표시. |
| 사용자와 문제 | 첫 화면 한 줄 “AI가 1위로 꼽은 나라, 내 여권으로 갈 수 있나.” / 샘플 5종 원클릭 / **내 여권 저장 → D-day 상태판·.ics 리마인더·최근 검산 기록 3건**으로 다시 찾아올 이유. |
| 핵심 기능 | 샘플 5종·직접 입력 모두 즉시 판정·차트·요약 복사·.txt·.ics·정부24 링크. **첫 HTML의 기본 결과 카드에 다음 행동 4종을 정적으로 포함**(최소 손실 대안 1클릭 전환·정부24 온라인 재발급·재발급 마지노선 .ics 저장·출국 전 체크리스트, 정적 HTML에서 바로 확인 가능). |
| 디자인과 만듦새 | 여권·검산표 모티프(종이·먹·인주 적·여권 녹), 그라데이션·이모지·유리 효과 없음. Pretendard 서브셋, 390px 가로 넘침 0, 모바일 결과 스크롤 중 sticky 판정 요약 바, `tabular-nums`. |
| 검색 노출 | 정적 HTML에 본문 포함(역설 리포트·스트립·탈락 점수 카드도 첫 HTML에 정적), `noindex` 없음, `robots.txt Allow: /`·sitemap 20 URL. 20페이지 모두 고유 title·description·`canonical`=`og:url`·`og:title`=title, **20페이지 모두 JSON-LD(WebApplication+FAQPage, 페이지별 3문항)**. 결과에 `공유 링크 복사`. 국가 12개·질문 7개 별도 주소. |
| GenRank.com 연결 | **데이터 옆 인라인 GenRank.com 링크(20페이지 338개)**: 결과 카드 순위 배지·점수 옆 `GenRank 카테고리`·`이 나라 GenRank 페이지`·`이 질문 GenRank 페이지` 칩, 역설 히어로 카테고리 원문, 막대 10행 각 `↗`, 6개월 오해 스트립·탈락 점수 목록, 질문 칩 8개 `↗`, 질문별 추천 21개 나라·질문 7개, 규칙 표 12개, `#apiStatus`·`#resultOrigin` 링크, 나라 페이지 `GenRank에서 보기`·질문 페이지 제목 옆 버튼. **API v2 실시간 응답이 1차 데이터**, 상태 막대에 응답 시각·수신 국가 수. 모든 링크는 `data.js` 검증 URL. |
| 안정성 | API 키는 서버 환경변수에만(브라우저·저장소에 없음). 빈 입력·잘못된 날짜·지난 날짜. **API 상태 처리: 1200ms 느린 응답 경고 · 8000ms AbortController 타임아웃 · 빈 결과(EMPTY_RANKINGS) 배너 · 5xx/네트워크 오류 폴백 배너 + `[다시 시도]`** — 함수명·재현 방법은 위 `심사 확인 포인트 (코드 위치)` 표. |
| 확산(인기상) | 시연 영상·소개 글은 제출 전 성윤님 단계(아래 제출 가이드 참고). |

## 테스트

```bash
# 저장소 루트에서 (Python 3 + playwright 필요)
python3 apps/genrank-mvp/tests/e2e.py --evidence evidence
```

- v5(2026-12-28): 초기 HTML '스냅샷/저장 자료' 오인 문구 제거·`#apiStateGuide`·기본 예시 결과 정적 카드(5장)·다음 행동 4종(정적 존재 + 체크리스트 토글·.ics 다운로드·1클릭 전환·정부24 href 실제 작동)·실시간 API 문구 일관(6곳)·오류/빈 결과 `임시 스냅샷 표시 중 · 다시 시도`·탑승권 PNG 녹색 박스–기준일 간격 11px(8~12px) — **1,130/1,130 통과**, 에러 0건.
- 샘플 5종 판정·차트·복사·.txt/.ics 다운로드, 직접 입력 엣지(빈 값·만료·6개월 경계·밤 비행기·나라 직접 선택·URL 파라미터), 모바일 390/360 가로 넘침, 내부 링크 19개 페이지 200 확인.
- v4(2026-12-27): 탑승권 Canvas 1080×1350·PNG 다운로드·공유 링크, 교차 발견 4카드(착시율·대안 쌍·절벽 타임라인 SVG·다국어 온도차), 빈 결과(EMPTY_RANKINGS·EMPTY_FIELDS)·느린 응답 모의, OG 20장 파일·메타, 모바일 390·360 넘침 0 — **1,038/1,038 통과**, 에러 0건.
- v3(2026-12-26): 첫 화면 접힘(1280×720·390×844), GenRank 링크 감사(카드·역설 행 10·스트립 4·질문 칩 8·추천 7행·규칙 표 12·하위 페이지·20페이지 338개 전부 검증 URL), ‘내 여권 탈락 점수’ 동적 계산(4개월 71.1%·1개월 100%·6개월 58.3%·저장 여권 0.0%), 질문 칩·결과 카드·역설·하위 페이지 링크, 공유 링크 복사, 20페이지 JSON-LD·고유 주소, 390·360 40회 로드 넘침 0 — **627/627 통과**, 콘솔·페이지·네트워크·외부 요청 에러 0건.
- v2(2026-12-26): **실시간 API 200 모의 응답**(순서·점수·주차·생성 시각을 스냅샷과 다르게 해 결과·역설 리포트가 API를 따르는지 확인), **HTTP 500 모의 응답**(오류 배너·다시 시도·복구), 내 여권 저장·D-day·.ics 2종·최근 검산 기록 3건, 카드 다음 행동(1클릭 대안 이동·체크리스트 저장), 모바일 sticky 판정 바 — **347/347 통과**, 콘솔·페이지·네트워크·외부 요청 에러 0건.
- 콘솔 에러·페이지 에러·실패 요청·4xx/5xx·외부 요청 0건을 검사합니다.

## 사용 도구와 범위

- 코드·문구 작성 보조: AI 코딩 도구(피클 개인 비서). 기획·사실 확인·최종 검수·제출은 참가자(성윤님)가 합니다.
- 라이브러리 없음(바닐라 HTML/CSS/JS). 글꼴: Pretendard (SIL Open Font License 1.1, 서브셋).
- 데이터: GenRank.com API v2/공개 페이지(출처 표기), 외교부 해외안전여행·각국 공관·정부24 공개 안내.
- GenRank.com과 제휴·후원 관계가 없습니다.
