/*
 * Cloudflare Pages Function: GenRank.com API v2 읽기 전용 프록시.
 * (netlify/functions/genrank.js 의 Cloudflare Pages 이식본 — 허용 목록·쿼리 처리·오류 응답 동일)
 *
 * - API 키는 Pages 프로젝트 환경변수(Encrypted) GENRANK_API_KEY에만 둡니다. 브라우저로 보내지 않습니다.
 * - 번역: GET /api/genrank/categories/places-travel-countries/rankings?language=ko
 *         → GET https://www.genrank.com/api/v2/categories/places-travel-countries/rankings?language=ko
 * - 허용한 경로만 넘깁니다(임의 프록시 금지).
 * - v4: language는 ko(한국어 지수, 기본)·en(북미 지수)·ja(일본어 지수)만 통과시키고
 *       그 외 값은 ko로 고정합니다(GenRank.com API v2는 같은 카테고리를 언어별로 따로 측정).
 * - 응답은 6시간 캐시(s-maxage=21600). 주간 측정(일요일 KST)이 새로 나오면 자연스럽게 갱신됩니다.
 *
 * 라우팅: functions/api/genrank/[[path]].js → /api/genrank/* (catch-all)
 *   context.params.path = ['categories', 'places-travel-countries', 'rankings'] 등
 */
const BASE = 'https://www.genrank.com/api/v2';
const ALLOWED = [
  /^categories\/places-travel-countries$/,
  /^categories\/places-travel-countries\/rankings$/,
  /^questions\/[a-z0-9-]+\/results$/,
  /^questions\/results$/,
  /^runs$/,
  /^models$/
];

function json(statusCode, body, extraHeaders) {
  const headers = new Headers({
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': statusCode === 200 ? 'public, max-age=0, s-maxage=21600, stale-while-revalidate=86400' : 'no-store'
  });
  if (extraHeaders) {
    Object.keys(extraHeaders).forEach(function (k) {
      if (extraHeaders[k] !== undefined && extraHeaders[k] !== null) headers.set(k, String(extraHeaders[k]));
    });
  }
  return new Response(typeof body === 'string' ? body : JSON.stringify(body), {
    status: statusCode,
    headers: headers
  });
}

export async function onRequest(context) {
  const request = context.request;
  if (request.method !== 'GET') return json(405, { error: 'Method not allowed', code: 'METHOD_NOT_ALLOWED' });

  const url = new URL(request.url);
  let sub = (url.pathname || '')
    .replace(/^.*\/api\/genrank\//, '')
    .replace(/^\/+/, '');
  // 라우트 파라미터가 있으면 그걸 우선 사용(인코딩된 세그먼트도 안전하게 처리)
  if (context.params && context.params.path !== undefined) {
    const p = context.params.path;
    sub = Array.isArray(p) ? p.join('/') : String(p || '');
  }
  // 쿼리 없는 경로를 넘길 때를 대비한 안전장치
  sub = sub.split('?')[0];
  if (!sub || !ALLOWED.some(function (re) { return re.test(sub); })) {
    return json(403, { error: 'Path not allowed', code: 'PATH_NOT_ALLOWED' });
  }

  const key = context.env && context.env.GENRANK_API_KEY;
  if (!key) {
    return json(503, { error: 'GENRANK_API_KEY is not configured on the server', code: 'NO_API_KEY' });
  }

  const LANGUAGES = { ko: true, en: true, ja: true };
  const params = new URLSearchParams();
  let language = 'ko';
  url.searchParams.forEach(function (value, k) {
    if (k === 'language') return;
    if (value !== undefined && value !== null && value !== '') params.set(k, String(value));
  });
  var wantLang = url.searchParams.get('language');
  if (wantLang && LANGUAGES[String(wantLang).toLowerCase()]) language = String(wantLang).toLowerCase();
  params.set('language', language);

  const controller = new AbortController();
  const timer = setTimeout(function () { controller.abort(); }, 8000);
  try {
    const resp = await fetch(BASE + '/' + sub + '?' + params.toString(), {
      method: 'GET',
      headers: {
        'Authorization': 'Bearer ' + key,
        'Accept': 'application/json',
        'User-Agent': 'passport-check-genrank-contest-2027'
      },
      signal: controller.signal
    });
    const text = await resp.text();
    const headers = {};
    if (resp.headers.get('retry-after')) headers['Retry-After'] = resp.headers.get('retry-after');
    if (resp.status === 429 || resp.status === 503) headers['Cache-Control'] = 'no-store';
    // 업스트림 상태(401/403/429/500/503 등)를 그대로 전달(본문 포함) — Netlify 버전과 동일
    return json(resp.status, text, headers);
  } catch (err) {
    return json(502, { error: 'Upstream request failed', code: 'UPSTREAM_ERROR' });
  } finally {
    clearTimeout(timer);
  }
}
