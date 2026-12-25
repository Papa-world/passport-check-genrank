/*
 * Netlify Function: GenRank.com API v2 읽기 전용 프록시.
 *
 * - API 키는 서버 환경변수 GENRANK_API_KEY에만 둡니다. 브라우저로 보내지 않습니다.
 * - 번역: GET /api/genrank/categories/places-travel-countries/rankings?language=ko
 *         → GET https://www.genrank.com/api/v2/categories/places-travel-countries/rankings?language=ko
 * - 허용한 경로만 넘깁니다(임의 프록시 금지). language=ko 고정.
 * - 응답은 6시간 캐시(s-maxage=21600). 주간 측정(일요일 KST)이 새로 나오면 자연스럽게 갱신됩니다.
 */
'use strict';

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
  return {
    statusCode: statusCode,
    headers: Object.assign({
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': statusCode === 200 ? 'public, max-age=0, s-maxage=21600, stale-while-revalidate=86400' : 'no-store'
    }, extraHeaders || {}),
    body: typeof body === 'string' ? body : JSON.stringify(body)
  };
}

exports.handler = async function (event) {
  if (event.httpMethod !== 'GET') return json(405, { error: 'Method not allowed', code: 'METHOD_NOT_ALLOWED' });

  const rawPath = event.path || '';
  let sub = rawPath
    .replace(/^.*\/api\/genrank\//, '')
    .replace(/^.*\/\.netlify\/functions\/genrank\/?/, '')
    .replace(/^\/+/, '');
  // Netlify가 쿼리 없는 경로를 넘길 때를 대비한 안전장치
  sub = sub.split('?')[0];
  if (!sub || !ALLOWED.some(function (re) { return re.test(sub); })) {
    return json(403, { error: 'Path not allowed', code: 'PATH_NOT_ALLOWED' });
  }

  const key = process.env.GENRANK_API_KEY;
  if (!key) {
    return json(503, { error: 'GENRANK_API_KEY is not configured on the server', code: 'NO_API_KEY' });
  }

  const params = new URLSearchParams();
  const incoming = event.queryStringParameters || {};
  Object.keys(incoming).forEach(function (k) {
    if (k === 'language') return;
    if (incoming[k] !== undefined && incoming[k] !== null && incoming[k] !== '') params.set(k, String(incoming[k]));
  });
  params.set('language', 'ko');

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
    return json(resp.status, text, headers);
  } catch (err) {
    return json(502, { error: 'Upstream request failed', code: 'UPSTREAM_ERROR' });
  } finally {
    clearTimeout(timer);
  }
};
