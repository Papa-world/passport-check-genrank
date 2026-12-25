# 여권검산 — AI가 뽑은 나라, 내 여권으로 갈 수 있나

> GenRank.com 개발·영상 공모전 2027 · 개발 트랙 출품작 (MVP)
> GenRank.com 2026-52주(2026-12-20 에디션) + 외교부 해외안전여행·각국 공관 여권 규정(2026-12-25 확인)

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
python3 scripts/build_site.py                                    # 스냅샷만
SITE_URL=https://<배포주소> python3 scripts/build_site.py        # canonical/og:url/sitemap.xml 포함
```

## 데이터 모드: 스냅샷 vs 실시간 API

| 모드 | 언제 | 동작 |
|---|---|---|
| **스냅샷(기본)** | `assets/config.js`의 `proxyBase`가 빈 문자열 | `assets/data.js`에 묶인 GenRank.com 2026-52주 공개 스냅샷만 사용. 외부 요청 0건. 화면 배지 `스냅샷 2026-52` |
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
│  ├─ styles.css                 Pretendard 기반 에디토리얼 디자인, 390px/1280px 반응형
│  ├─ app.js                     규칙 엔진·차트(SVG)·복사/다운로드(.txt/.ics)·URL/localStorage·선택적 실시간 API
│  ├─ data.js                    GenRank.com 2026-52주 스냅샷 + 나라별 규정 + 샘플 5종
│  ├─ config.js                  proxyBase 설정(기본 "" = 스냅샷)
│  ├─ og-image.png               1200×630 공유 그림
│  └─ fonts/                     Pretendard 서브셋(OFL 1.1) — Regular/SemiBold/ExtraBold
├─ netlify.toml, netlify/functions/genrank.js   실시간 API 프록시(선택)
├─ scripts/build_site.py         스냅샷 데이터·정적 페이지 빌더
├─ scripts/refresh_snapshot.py   API 키로 주간 스냅샷 갱신
├─ scripts/og.html               OG 이미지 원본
├─ tests/e2e.py                  Playwright 헤드리스 E2E (샘플 5종·엣지·모바일·링크)
├─ robots.txt, site.webmanifest
└─ README.md
```

## 심사 기준 대응 (개발 트랙)

| 항목 | 작품에서 확인할 곳 |
|---|---|
| 독창성 | AI 추천 나라를 여권 규정과 대조해 “내 여권 통과 판정 + 가장 늦은 입국일”을 내는 형식. 같은 날짜라도 목적·여권 만료일에 따라 결과가 달라짐. |
| 데이터의 새 쓰임 | GenRank.com 질문별 1~3위 + 국가 카테고리 순위를 외교부·공관 여권 규정, 정부24 재발급 안내와 결합. “일본 0개월·몰디브 1개월·솅겐 3개월” 같은 사실을 화면 `여기서 나온 사실`에 근거와 함께 표시. |
| 사용자와 문제 | 첫 화면 한 줄 “AI가 1위로 꼽은 나라, 내 여권으로 갈 수 있나.” / 샘플 5종 원클릭 / 지난 검산(localStorage)으로 다시 찾아올 이유. |
| 핵심 기능 | 샘플 5종·직접 입력 모두 즉시 판정·차트·요약 복사·.txt·.ics·정부24 링크까지 한 화면에서 이어짐. |
| 디자인과 만듦새 | 여권·검산표 모티프(종이·먹·인주 적·여권 녹), 그라데이션·이모지·유리 효과 없음. Pretendard 서브셋, 390px 가로 넘침 0. |
| 검색 노출 | 정적 HTML에 본문 포함, `noindex` 없음, `robots.txt Allow: /`. 페이지별 title·meta description·og:image. 국가 12개·질문 7개 별도 주소(`countries/*.html`, `purposes/*.html`). |
| GenRank.com 연결 | 데이터가 보이는 카드·표·차트마다 측정 주(`2026-52주`/`2026-12-20 에디션`)와 GenRank.com 질문·브랜드·카테고리 링크. 스냅샷 저장 + 실시간 API 모드/6시간 캐시로 새 주 갱신. |
| 안정성 | API 키는 서버 환경변수에만. 빈 입력·잘못된 날짜·지난 날짜·API 실패 안내. README에 실행법·API 경로. |
| 확산(인기상) | 시연 영상·소개 글은 제출 전 성윤님 단계(아래 제출 가이드 참고). |

## 테스트

```bash
# 저장소 루트에서 (Python 3 + playwright 필요)
python3 apps/genrank-mvp/tests/e2e.py --evidence evidence
```

- 샘플 5종 판정·차트·복사·.txt/.ics 다운로드, 직접 입력 엣지(빈 값·만료·6개월 경계·밤 비행기·나라 직접 선택·URL 파라미터), 모바일 390/360 가로 넘침, 내부 링크 19개 페이지 200 확인.
- 콘솔 에러·페이지 에러·실패 요청·4xx/5xx·외부 요청 0건을 검사합니다.

## 사용 도구와 범위

- 코드·문구 작성 보조: AI 코딩 도구(피클 개인 비서). 기획·사실 확인·최종 검수·제출은 참가자(성윤님)가 합니다.
- 라이브러리 없음(바닐라 HTML/CSS/JS). 글꼴: Pretendard (SIL Open Font License 1.1, 서브셋).
- 데이터: GenRank.com API v2/공개 페이지(출처 표기), 외교부 해외안전여행·각국 공관·정부24 공개 안내.
- GenRank.com과 제휴·후원 관계가 없습니다.
