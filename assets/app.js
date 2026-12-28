/* 여권검산 v2 — client-side rule engine, live GenRank.com API v2, AI 추천 역설 리포트,
   내 여권 저장(localStorage)·D-day·리마인더, 결과 후 다음 행동, 차트, 복사/다운로드 (외부 라이브러리 없음) */
(function () {
  'use strict';

  var DATA = window.GENRANK_DATA;
  var CONFIG = window.GENRANK_CONFIG || {};
  if (!DATA) return;

  var doc = document;
  function $(sel, root) { return (root || doc).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || doc).querySelectorAll(sel)); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }

  /* ---------------- date helpers (UTC calendar dates, no DST issues) ---------------- */
  function parseISO(s) {
    if (typeof s !== 'string') return null;
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s.trim());
    if (!m) return null;
    var y = +m[1], mo = +m[2], d = +m[3];
    if (y < 1900 || y > 2200 || mo < 1 || mo > 12 || d < 1 || d > 31) return null;
    var dt = new Date(Date.UTC(y, mo - 1, d));
    if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return null;
    return dt;
  }
  function isoOf(dt) { return dt.getUTCFullYear() + '-' + pad2(dt.getUTCMonth() + 1) + '-' + pad2(dt.getUTCDate()); }
  function toISO(s) { var d = parseISO(s); return d ? isoOf(d) : null; }
  function addDays(s, n) { var d = parseISO(s); d.setUTCDate(d.getUTCDate() + n); return isoOf(d); }
  function addMonthsClamped(s, months) {
    var d = parseISO(s);
    var total = d.getUTCFullYear() * 12 + d.getUTCMonth() + months;
    var y = Math.floor(total / 12);
    var m0 = ((total % 12) + 12) % 12;
    var lastDay = new Date(Date.UTC(y, m0 + 1, 0)).getUTCDate();
    return isoOf(new Date(Date.UTC(y, m0, Math.min(d.getUTCDate(), lastDay))));
  }
  function diffDays(a, b) { // a - b (days)
    return Math.round((parseISO(a).getTime() - parseISO(b).getTime()) / 86400000);
  }
  function maxISO(a, b) { return parseISO(a).getTime() >= parseISO(b).getTime() ? a : b; }
  function todayISO() {
    try {
      var parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date());
      var map = {}; parts.forEach(function (p) { map[p.type] = p.value; });
      return map.year + '-' + map.month + '-' + map.day;
    } catch (e) {
      var n = new Date();
      return n.getFullYear() + '-' + pad2(n.getMonth() + 1) + '-' + pad2(n.getDate());
    }
  }
  function koDate(s) {
    var d = parseISO(s);
    try {
      return new Intl.DateTimeFormat('ko-KR', { timeZone: 'UTC', year: 'numeric', month: 'long', day: 'numeric' }).format(d);
    } catch (e) { return s; }
  }
  function formatKstDateTime(iso) {
    var d = iso ? new Date(iso) : new Date();
    if (isNaN(d.getTime())) return '';
    try {
      var parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }).formatToParts(d);
      var m = {}; parts.forEach(function (p) { m[p.type] = p.value; });
      if (m.hour === '24') m.hour = '00';
      return m.year + '-' + m.month + '-' + m.day + ' ' + m.hour + ':' + m.minute;
    } catch (e) {
      return d.toISOString().slice(0, 16).replace('T', ' ');
    }
  }
  function formatShortKst(ts) {
    var full = formatKstDateTime(new Date(ts).toISOString());
    return full ? full.slice(5) : '';
  }
  var TODAY = todayISO();
  // GenRank.com 주차 라벨(일요일 시작 주): 그 주의 월요일이 속한 ISO 주차 (예: 2026-12-20 → 2026-52)
  function genrankWeekLabel(weekStart) {
    if (!toISO(weekStart)) return null;
    var d = parseISO(addDays(weekStart, 1));
    d.setUTCDate(d.getUTCDate() + 3); // 그 주 목요일
    var isoYear = d.getUTCFullYear();
    var yearStart = new Date(Date.UTC(isoYear, 0, 1));
    var week = Math.ceil(((d.getTime() - yearStart.getTime()) / 86400000 + 1) / 7);
    return isoYear + '-' + pad2(week);
  }

  /* ---------------- storage keys ---------------- */
  var KEY_LAST = 'passport-check:last:v1';
  var KEY_PASSPORT = 'passport-check:passport:v1';
  var KEY_HISTORY = 'passport-check:history:v1';
  var KEY_CHECKLIST = 'passport-check:checklist:v1';

  function lsGet(key) { try { return localStorage.getItem(key); } catch (e) { return null; } }
  function lsSet(key, val) { try { localStorage.setItem(key, val); return true; } catch (e) { return false; } }
  function lsDel(key) { try { localStorage.removeItem(key); } catch (e) {} }
  function readSavedPassport() {
    var raw = lsGet(KEY_PASSPORT);
    if (!raw) return null;
    var o; try { o = JSON.parse(raw); } catch (e) { return null; }
    if (!o || !toISO(o.exp)) return null;
    return { exp: toISO(o.exp), label: (o.label || '내 여권').slice(0, 20), savedAt: o.savedAt || '' };
  }
  function readHistory() {
    var raw = lsGet(KEY_HISTORY);
    if (!raw) return [];
    var arr; try { arr = JSON.parse(raw); } catch (e) { return []; }
    return Array.isArray(arr) ? arr.filter(function (h) { return h && toISO(h.dep) && toISO(h.exp); }).slice(0, 3) : [];
  }
  function readChecklist() {
    var raw = lsGet(KEY_CHECKLIST);
    if (!raw) return {};
    try { var o = JSON.parse(raw); return o && typeof o === 'object' ? o : {}; } catch (e) { return {}; }
  }

  /* ---------------- live GenRank.com API state (primary data source) ----------------
   * v5: API 상태 처리 함수를 역할별로 정리 —
   *   showApiLoading()      요청 시작 ('실시간 GenRank API 불러오는 중…')
   *   showApiSlowNotice()   API_SLOW_MS(1200ms) 초과 시 '응답이 느립니다' 안내
   *   showApiLive()         응답 성공 → '실시간 API · {측정 주} · {count}개국 수신'
   *   showApiEmpty(problem) HTTP 200 빈 결과(EMPTY_RANKINGS 등) → 빈 결과 배너 + [다시 시도]
   *   showApiError(err)     5xx·네트워크·8초 타임아웃 → 임시 스냅샷 표시 중 + [다시 시도]
   *   retryApiFetch()       [다시 시도] 버튼 → fetchLiveApi()
   * ------------------------------------------------------------------------------ */
  var API_SLOW_MS = 1200;     // 이 시간(ms) 넘게 응답이 없으면 '응답이 느립니다' 경고
  var API_TIMEOUT_MS = 8000;  // AbortController로 요청을 중단하는 최대 대기(ms)
  var api = {
    state: 'idle',      // idle | snapshot | loading | live | empty | error
    reason: '',
    code: '',
    httpStatus: null,
    generatedAt: null,
    generatedLabel: '',
    weekStart: null,
    weekLabel: null,
    total: null,
    count: 0,
    apiVersion: 'v2',
    fetchedAt: 0,
    attempts: 0,
    slow: false,        // v4: 1200ms 넘게 응답이 없으면 true (느린 응답 안내)
    elapsedMs: 0,
    rankings: [],       // [{name, rank, score, previous_rank}]
    byName: {}          // name -> entry (only countries this app has rules for)
  };
  function isLive() { return api.state === 'live'; }
  function apiIsPending() { return api.state === 'idle' || api.state === 'loading'; }
  function apiLivePhrase() { return '실시간 API · ' + api.weekLabel + '주 · ' + api.count + '개국 수신'; }
  function genrankUrl() {
    var proxy = String(CONFIG.proxyBase || '').trim();
    if (!proxy) return '';
    return proxy.replace(/\/$/, '') + '/categories/' + DATA.meta.categoryKey + '/rankings?language=ko&limit=50';
  }
  function rankInfo(name) {
    if (isLive() && api.byName[name]) {
      var r = api.byName[name];
      return { rank: r.rank, score: Number(r.score), previous_rank: r.previous_rank };
    }
    var c = DATA.countries[name];
    if (c) return { rank: c.categoryRank, score: Number(c.categoryScore), previous_rank: c.prevRank };
    var ce = categoryEntryByName(name);
    if (ce) return { rank: ce.rank, score: Number(ce.score), previous_rank: ce.prevRank };
    return { rank: null, score: 0, previous_rank: null };
  }
  function curWeek() { return (isLive() && api.weekLabel) ? api.weekLabel : DATA.meta.editionWeek; }
  function curWeekStart() { return (isLive() && api.weekStart) ? api.weekStart : DATA.meta.editionDate; }
  function curEditionKo() { return koDate(curWeekStart()); }
  function originTextPlain() {
    if (isLive()) return apiLivePhrase() + ' — GenRank.com API v2 실시간 응답 (' + api.generatedLabel + ' KST 생성 · ' + api.total + '개국 중 ' + api.count + '개국 수신)';
    if (api.state === 'empty') return '실시간 API 빈 결과(' + api.reason + ') — 임시 스냅샷 표시 중 · 마지막 저장 스냅샷 ' + DATA.meta.editionWeek + '주(' + DATA.meta.fetchedAt + ' 확인)으로 대체';
    if (api.state === 'error') return '실시간 API 연결 실패(' + api.reason + ') — 임시 스냅샷 표시 중 · 마지막 저장 스냅샷 ' + DATA.meta.editionWeek + '주(' + DATA.meta.fetchedAt + ' 확인)으로 대체';
    if (apiIsPending()) return '실시간 GenRank API 불러오는 중… (응답이 도착하면 측정 주·수신 국가 수를 표시)';
    return '저장 스냅샷 모드 ' + DATA.meta.editionWeek + '주(' + DATA.meta.fetchedAt + ' 확인 · API 프록시 미설정)';
  }
  function apiTagHTML() {
    if (isLive()) return '<span class="api-tag" title="GenRank.com API v2 실시간 응답에서 받은 값입니다">실시간 API</span>';
    if (api.state === 'error') return '<span class="api-tag is-snapshot" title="실시간 API 연결 실패 — 임시 스냅샷으로 대체 표시 중">스냅샷 대체</span>';
    if (api.state === 'empty') return '<span class="api-tag is-snapshot" title="실시간 API가 빈 결과를 돌려줘 임시 스냅샷으로 대체 표시 중">빈 결과 · 스냅샷 대체</span>';
    if (apiIsPending()) return '<span class="api-tag is-loading" title="실시간 GenRank API 응답을 기다리는 중">실시간 API 불러오는 중…</span>';
    return '<span class="api-tag is-snapshot" title="저장 스냅샷 모드">스냅샷</span>';
  }
  // 순위 배열: 실시간 API 응답이 있으면 그것이 1차 데이터, 없을 때만 저장 스냅샷
  function rankedUniverse(limit) {
    var out = [];
    if (isLive() && api.rankings.length) {
      api.rankings.forEach(function (r) {
        out.push({ name: r.name, rank: r.rank, score: Number(r.score), previous_rank: r.previous_rank });
      });
    } else {
      DATA.categoryTop.forEach(function (c) {
        out.push({ name: c.name, rank: c.rank, score: Number(c.score), previous_rank: c.prevRank });
      });
    }
    out.sort(function (a, b) { return a.rank - b.rank; });
    return limit ? out.slice(0, limit) : out;
  }
  function topCategoryItems(n) {
    var items = [];
    rankedUniverse().forEach(function (r) {
      if (items.length >= n) return;
      var c = DATA.countries[r.name];
      if (!c) return;
      items.push({
        name: r.name, rank: r.rank, score: r.score, mention: '질문 7개 합산',
        prevRank: r.previous_rank == null ? null : r.previous_rank, entityUrl: c.entityUrl
      });
    });
    return items;
  }

  /* ---------------- data lookups ---------------- */
  function purposeById(id) {
    if (id === 'all') return DATA.popular;
    for (var i = 0; i < DATA.purposes.length; i++) if (DATA.purposes[i].id === id) return DATA.purposes[i];
    return null;
  }
  function countryByName(name) { return DATA.countries[name]; }
  function countryById(id) {
    var names = Object.keys(DATA.countries);
    for (var i = 0; i < names.length; i++) if (DATA.countries[names[i]].id === id) return DATA.countries[names[i]];
    return null;
  }
  function categoryEntryByName(name) {
    for (var i = 0; i < DATA.categoryTop.length; i++) if (DATA.categoryTop[i].name === name) return DATA.categoryTop[i];
    return null;
  }
  // GenRank.com 링크는 전부 data.js에 있는 검증된 URL(categoryUrl·entityUrl·qUrl)만 쓴다.
  function entityUrlOf(name) {
    var c = DATA.countries[name];
    if (c && c.entityUrl) return c.entityUrl;
    for (var i = 0; i < DATA.purposes.length; i++) {
      var its = DATA.purposes[i].items;
      for (var j = 0; j < its.length; j++) if (its[j].name === name && its[j].entityUrl) return its[j].entityUrl;
    }
    var e = categoryEntryByName(name);
    return e ? e.entityUrl : DATA.meta.categoryUrl;
  }
  function fmt1(n) {
    var parts = Number(n).toFixed(1).split('.');
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return parts.join('.');
  }

  /* ---------------- rule engine ---------------- */
  function evaluateCountry(name, dep, nights, exp, overnight) {
    var c = countryByName(name);
    var entry = addDays(dep, overnight ? 1 : 0);
    var ret = addDays(entry, nights);
    var ruleDate;
    if (c.ruleType === 'from_entry') ruleDate = addMonthsClamped(entry, c.months);
    else if (c.ruleType === 'from_departure') ruleDate = addMonthsClamped(ret, c.months);
    else ruleDate = ret;
    var requiredUntil = maxISO(ruleDate, ret);
    var margin = diffDays(exp, requiredUntil); // > 0: 여유, < 0: 부족
    var expiredBeforeEntry = diffDays(exp, entry) < 0;
    var expiresDuringTrip = diffDays(exp, ret) < 0;
    var verdict;
    if (expiredBeforeEntry || expiresDuringTrip || margin < 0) verdict = 'fail';
    else if (margin <= 7) verdict = 'caution';
    else verdict = 'pass';

    var lastEntry;
    if (c.ruleType === 'no_fixed') {
      lastEntry = addDays(exp, -nights);
    } else if (c.ruleType === 'from_entry') {
      lastEntry = addMonthsClamped(exp, -c.months);
      var guard = 0;
      while (diffDays(exp, maxISO(addMonthsClamped(lastEntry, c.months), addDays(lastEntry, nights))) < 0 && guard++ < 500) {
        lastEntry = addDays(lastEntry, -1);
      }
    } else {
      var lastRet = addMonthsClamped(exp, -c.months);
      var g2 = 0;
      while (diffDays(exp, maxISO(addMonthsClamped(lastRet, c.months), lastRet)) < 0 && g2++ < 500) {
        lastRet = addDays(lastRet, -1);
      }
      lastEntry = addDays(lastRet, -nights);
    }

    var basisDate;
    if (c.ruleType === 'from_entry') basisDate = entry;
    else if (c.ruleType === 'from_departure') basisDate = ret;
    else basisDate = ret;

    return {
      name: name, c: c, entry: entry, ret: ret, basisDate: basisDate,
      requiredUntil: requiredUntil, margin: margin, verdict: verdict,
      expiredBeforeEntry: expiredBeforeEntry, expiresDuringTrip: expiresDuringTrip,
      lastEntry: lastEntry, lastEntryPast: diffDays(lastEntry, TODAY) < 0,
      lastEntryInDays: diffDays(lastEntry, TODAY),
      remainingDays: diffDays(exp, entry),
      requiredDays: Math.max(diffDays(requiredUntil, entry), 0)
    };
  }

  function computeResult(input) {
    var purpose = input.countryId ? null : purposeById(input.purposeId);
    if (!purpose && !input.countryId) purpose = DATA.popular;
    var items;
    var kind;
    if (input.countryId) {
      var dc = countryById(input.countryId);
      if (!dc) return null;
      kind = 'direct';
      var ri = rankInfo(dc.name);
      items = [{
        name: dc.name, rank: ri.rank, score: ri.score,
        mention: '국가 카테고리 ' + ri.rank + '위',
        prevRank: ri.previous_rank == null ? null : ri.previous_rank,
        entityUrl: dc.entityUrl
      }];
    } else if (purpose.kind === 'category') {
      kind = 'category';
      items = topCategoryItems(5);
    } else {
      kind = purpose.kind;
      items = purpose.items.map(function (it) { return Object.assign({}, it); });
    }
    var evals = items.map(function (it) {
      var ev = evaluateCountry(it.name, input.dep, input.nights, input.exp, input.overnight);
      ev.item = it;
      return ev;
    });
    var counts = { pass: 0, caution: 0, fail: 0 };
    evals.forEach(function (ev) { counts[ev.verdict]++; });
    return {
      input: input, purpose: purpose, kind: kind, items: items, evals: evals,
      counts: counts, n: evals.length,
      passCount: counts.pass, cautionCount: counts.caution, failCount: counts.fail
    };
  }

  /* ---------------- best eligible alternative (next action) ---------------- */
  function bestAlternative(input, excludeName) {
    var names = Object.keys(DATA.countries);
    var pass = [], caution = [];
    names.forEach(function (n) {
      if (n === excludeName) return;
      var ev = evaluateCountry(n, input.dep, input.nights, input.exp, input.overnight);
      if (ev.verdict === 'fail') return;
      var ri = rankInfo(n);
      var rec = { name: n, id: DATA.countries[n].id, ev: ev, score: Number(ri.score), rank: ri.rank, ruleShort: DATA.countries[n].ruleShort };
      (ev.verdict === 'pass' ? pass : caution).push(rec);
    });
    pass.sort(function (a, b) { return b.score - a.score; });
    caution.sort(function (a, b) { return b.score - a.score; });
    if (pass.length) return pass[0];
    if (caution.length) return caution[0];
    return null;
  }

  /* ---------------- copy builders ---------------- */
  function verdictWord(v) { return v === 'pass' ? '가능' : v === 'caution' ? '주의' : '불가'; }
  function marginText(ev) {
    if (ev.margin < 0) return Math.abs(ev.margin) + '일 부족';
    return '+' + ev.margin + '일 여유';
  }

  function buildSummaryText(res) {
    var inp = res.input;
    var lines = [];
    lines.push('여권검산 결과 (GenRank.com ' + curWeek() + '주 · ' + originTextPlain() + ')');
    if (res.kind === 'direct') {
      lines.push('직접 고른 나라: ' + res.evals[0].name);
    } else {
      lines.push('여행 목적: ' + res.purpose.label + ' — ' + res.purpose.question);
    }
    lines.push('출국 ' + inp.dep + ' · 현지 입국 ' + res.evals[0].entry + ' · ' + inp.nights + '박 ' + (inp.nights + 1) + '일 · 귀국 ' + res.evals[0].ret + ' · 여권 ' + inp.exp + ' 만료');
    lines.push('→ ' + (res.n === 1 ? verdictWord(res.evals[0].verdict) : ('검산 ' + res.n + '곳 중 ' + res.passCount + '곳 가능' + (res.cautionCount ? ' · 주의 ' + res.cautionCount + '곳' : '') + (res.failCount ? ' · 불가 ' + res.failCount + '곳' : ''))));
    lines.push('');
    res.evals.forEach(function (ev, i) {
      lines.push((i + 1) + '. ' + ev.name + ' — ' + verdictWord(ev.verdict) + ' (' + marginText(ev) + ')');
      lines.push('   규칙: ' + ev.c.ruleLabel + ' · 필요: ' + ev.requiredUntil + '까지 유효 · 가장 늦은 입국일: ' + ev.lastEntry);
      lines.push('   비자: ' + ev.c.visa);
      lines.push('   근거: ' + (res.kind === 'question' ? (res.purpose.qUrl || DATA.meta.categoryUrl) : DATA.meta.categoryUrl) + ' / ' + ev.c.sources[0].url);
    });
    lines.push('');
    lines.push('출처: GenRank.com (' + DATA.meta.categoryUrl + ') · ' + originTextPlain() + ' · 외교부 해외안전여행·각국 공관 안내 ' + DATA.meta.fetchedAt + ' 확인');
    lines.push('참고용 검산입니다. 최종 입국 가능 여부는 항공사와 현지 출입국 심사관이 결정합니다.');
    return lines.join('\n');
  }

  function icsEscape(s) {
    return String(s).replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\r?\n/g, '\\n');
  }
  function icsDate(iso) { return iso.replace(/-/g, ''); }
  function icsWrap(events) {
    return ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//PassportCheck//GenRankContest2027//KO', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH']
      .concat(events).concat(['END:VCALENDAR', '']).join('\r\n');
  }
  function icsEvent(uid, startISO, summary, desc) {
    var stamp = TODAY.replace(/-/g, '') + 'T000000Z';
    var end = addDays(startISO, 1);
    return ['BEGIN:VEVENT', 'UID:' + uid + '@passport-check', 'DTSTAMP:' + stamp,
      'DTSTART;VALUE=DATE:' + icsDate(startISO), 'DTEND;VALUE=DATE:' + icsDate(end),
      'SUMMARY:' + icsEscape(summary), 'DESCRIPTION:' + icsEscape(desc), 'END:VEVENT'];
  }
  function buildICS(res) {
    var inp = res.input;
    var ev = [];
    ev = ev.concat(icsEvent('expiry-' + icsDate(inp.exp), inp.exp, '여권 만료일 — 여권검산', '여권 만료일입니다. 출국 전 재발급을 확인하세요. 출처: GenRank.com ' + curWeek() + '주 / 외교부·공관 안내 ' + DATA.meta.fetchedAt + ' 확인'));
    ev = ev.concat(icsEvent('departure-' + icsDate(inp.dep), inp.dep, '출국일 — 여권검산 (' + (res.purpose ? res.purpose.label : res.evals[0].name) + ')', '여권검산 결과: ' + (res.n === 1 ? verdictWord(res.evals[0].verdict) : res.n + '곳 중 ' + res.passCount + '곳 가능') + '. 출처: GenRank.com ' + curWeek() + '주'));
    if (res.passCount < res.n) {
      var applyBy = addDays(inp.dep, -14);
      if (diffDays(applyBy, TODAY) >= 0) {
        ev = ev.concat(icsEvent('renew-' + icsDate(applyBy), applyBy, '여권 재발급 신청 늦은 날 — 여권검산', '여권 재발급은 근무일 기준 통상 8일(국내) 걸립니다. 출국 14일 전에는 신청하세요. 정부24 여권 재발급 온라인 신청.'));
      }
    }
    return icsWrap(ev);
  }
  // 카드의 "재발급 알림 .ics": 그 나라의 가장 늦은 입국일 기준 마지노선 30일 전 · 재발급 권장일(90일 전) · 여권 만료일
  function buildRenewalICS(res, ev) {
    var inp = res.input;
    var e = [];
    var d30 = addDays(ev.lastEntry, -30);
    var d90 = addDays(ev.lastEntry, -90);
    var when30 = diffDays(d30, TODAY) >= 0 ? d30 : addDays(TODAY, 1);
    var when90 = diffDays(d90, TODAY) >= 0 ? d90 : addDays(TODAY, 1);
    var sum30 = (diffDays(d30, TODAY) >= 0 ? '여권 마지노선 30일 전 알림 — ' : '여권 재발급 서둘러야 함 — ') + ev.name;
    var sum90 = (diffDays(d90, TODAY) >= 0 ? '여권 재발급 권장일 알림 — ' : '여권 재발급 권장일(지남) — 지금 신청 — ') + ev.name;
    var descBase = ev.name + ' 기준 ' + ev.c.ruleLabel + '. 가장 늦은 입국일 ' + ev.lastEntry + ' · 필요 기한 ' + ev.requiredUntil + ' · 내 여권 ' + inp.exp + ' 만료. 출처: GenRank.com ' + curWeek() + '주 · 외교부·공관 안내 ' + DATA.meta.fetchedAt + ' 확인';
    e = e.concat(icsEvent('renew30-' + icsDate(ev.lastEntry), when30, sum30, '마지노선 30일 전입니다. ' + descBase));
    e = e.concat(icsEvent('renew90-' + icsDate(ev.lastEntry), when90, sum90, '재발급은 근무일 기준 통상 8일(국내). 마지노선 90일 전에 신청하세요. ' + descBase));
    e = e.concat(icsEvent('expiry-' + icsDate(inp.exp), inp.exp, '여권 만료일 — 여권검산', '여권 만료일입니다. 출처: GenRank.com ' + curWeek() + '주'));
    return icsWrap(e);
  }
  // 저장한 내 여권 D-day 리마인더 .ics
  function buildDdayICS(saved, kind) {
    var exp = saved.exp;
    var last6 = addMonthsClamped(exp, -6);
    var e = [];
    if (kind === 'margin30') {
      var d30 = addDays(last6, -30);
      var when = diffDays(d30, TODAY) >= 0 ? d30 : addDays(TODAY, 1);
      e = e.concat(icsEvent('dday-margin30-' + icsDate(last6), when, '여권 6개월 마지노선 30일 전 알림 — ' + saved.label,
        '동남아·대만 등 6개월 기준 나라는 입국일 기준 여권 6개월이 필요합니다. ' + last6 + '이 입국 마지노선(내 여권 ' + exp + ' 만료)이므로 그 30일 전입니다. 출처: GenRank.com · 외교부·공관 안내 ' + DATA.meta.fetchedAt + ' 확인'));
    } else {
      var d90 = addDays(last6, -90);
      var past = diffDays(d90, TODAY) < 0;
      var when2 = past ? addDays(TODAY, 1) : d90;
      e = e.concat(icsEvent('dday-renew-' + icsDate(last6), when2, past ? '여권 재발급 권장일(지남) — 지금 재발급 신청' : '여권 재발급 권장일 알림 — 6개월 마지노선 90일 전',
        '재발급은 근무일 기준 통상 8일(국내). 6개월 마지노선 ' + last6 + '의 90일 전(' + d90 + ')이 재발급 권장일입니다. 내 여권 ' + exp + ' 만료. 정부24 여권 재발급 온라인 신청. 출처: GenRank.com'));
    }
    e = e.concat(icsEvent('dday-expiry-' + icsDate(exp), exp, '여권 만료일 — ' + saved.label, '여권 만료일입니다. 출처: GenRank.com · 외교부·공관 안내 ' + DATA.meta.fetchedAt + ' 확인'));
    return icsWrap(e);
  }

  function downloadFile(filename, content, mime) {
    var blob = new Blob([content], { type: mime });
    var url = URL.createObjectURL(blob);
    var a = doc.createElement('a');
    a.href = url; a.download = filename; a.style.display = 'none';
    doc.body.appendChild(a); a.click();
    setTimeout(function () { try { a.remove(); URL.revokeObjectURL(url); } catch (e) {} }, 800);
  }
  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return legacyCopy(text); });
    }
    return Promise.resolve(legacyCopy(text));
  }
  function legacyCopy(text) {
    try {
      var ta = doc.createElement('textarea');
      ta.value = text; ta.setAttribute('readonly', '');
      ta.style.position = 'fixed'; ta.style.left = '-9999px'; ta.style.top = '0';
      doc.body.appendChild(ta); ta.focus(); ta.select();
      var ok = doc.execCommand('copy'); ta.remove();
      return !!ok;
    } catch (e) { return false; }
  }

  /* ---------------- facts ---------------- */
  function buildFacts(res) {
    var evals = res.evals;
    var names = evals.map(function (e) { return e.name; });
    var entry = evals[0].entry, ret = evals[0].ret;
    var facts = [];
    function has(n) { return names.indexOf(n) >= 0; }
    function push(lead, text) { facts.push({ lead: lead, text: text }); }

    if (has('일본')) {
      var jp = evals.filter(function (e) { return e.name === '일본'; })[0];
      push('일본은 6개월 규정이 없어요.', '체류기간(' + ret + ' 귀국)만 덮으면 됩니다. 입국일 기준 잔여 ' + jp.remainingDays + '일.');
    }
    if (has('몰디브')) {
      push('몰디브는 1개월만 남아도 돼요.', '6개월 기준이 아닙니다. 입국일 ' + entry + ' + 1개월(' + addMonthsClamped(entry, 1) + ')까지 유효하면 됩니다.');
    }
    var six = ['베트남', '태국', '대만', '싱가포르', '필리핀', '라오스', '이집트', '인도네시아'].filter(has);
    if (six.length) {
      push(six.join('·') + ' — 입국일 기준 6개월.', '입국일 ' + entry + ' 기준 ' + addMonthsClamped(entry, 6) + '까지 유효해야 합니다.');
    }
    var schengen = ['이탈리아', '스페인'].filter(has);
    if (schengen.length) {
      push(schengen.join('·') + ' — 출국일 기준 3개월.', '귀국일 ' + ret + ' + 3개월인 ' + addMonthsClamped(ret, 3) + '까지 유효해야 합니다.');
    }
    if (res.kind === 'direct') {
      var d = evals[0];
      push('직접 고른 나라: ' + d.name + ' — ' + verdictWord(d.verdict) + '.', '가장 늦은 입국일은 ' + d.lastEntry + '입니다.' + (d.lastEntryPast ? ' 이미 지났어요.' : ''));
    } else {
      var failNames = evals.filter(function (e) { return e.verdict === 'fail'; }).map(function (e) { return e.name; });
      var caNames = evals.filter(function (e) { return e.verdict === 'caution'; }).map(function (e) { return e.name; });
      var rest;
      if (failNames.length) rest = '불가: ' + failNames.join(', ');
      else if (caNames.length) rest = '주의: ' + caNames.join(', ');
      else rest = '모두 기준을 넘겨요.';
      push('AI가 꼽은 ' + res.n + '곳 중 지금 여권으로 갈 수 있는 곳은 ' + res.passCount + '곳.', rest);
    }
    var sorted = evals.slice().sort(function (a, b) { return a.margin - b.margin; });
    var tight = sorted[0];
    if (tight) {
      if (tight.margin < 0) push('가장 빠듯한 곳은 ' + tight.name + '.', '기준보다 ' + Math.abs(tight.margin) + '일 부족합니다.');
      else push('가장 빠듯한 곳은 ' + tight.name + '.', '여유 ' + tight.margin + '일' + (tight.verdict === 'caution' ? ' — 7일 이하라 주의' : '') + '.');
    }
    return facts.slice(0, 5);
  }

  /* ---------------- rendering ---------------- */
  function deltaHTML(prevRank, rank) {
    if (prevRank == null) return '';
    if (prevRank > rank) return '<span class="delta up" title="지난주 ' + prevRank + '위 → 이번 주 ' + rank + '위">▲' + (prevRank - rank) + '</span>';
    if (prevRank < rank) return '<span class="delta down" title="지난주 ' + prevRank + '위 → 이번 주 ' + rank + '위">▼' + (rank - prevRank) + '</span>';
    return '<span class="delta same" title="지난주와 같은 순위">–</span>';
  }

  function scoreLineHTML(item, kind) {
    var tag = apiTagHTML();
    if (kind === 'question') {
      var mention = item.mention || '';
      var extra = mention.indexOf('/') > 0
        ? 'AI ' + mention.split('/')[1] + '개 답변 중 ' + mention.split('/')[0] + '개에서 언급'
        : esc(mention);
      var ri = rankInfo(item.name);
      var nat = ri.rank != null ? '국가 #' + ri.rank + ' ' + Number(ri.score).toFixed(1) : '국가 순위 없음';
      return 'GenRank 질문 ' + Number(item.score).toFixed(1) + ' · ' + extra + ' · ' + nat + ' ' + tag;
    }
    if (kind === 'category') return 'GenRank ' + Number(item.score).toFixed(1) + ' · 질문 7개 합산 · ' + tag;
    return 'GenRank ' + Number(item.score).toFixed(1) + ' · 국가 카테고리 ' + item.rank + '위 · ' + tag;
  }

  var CHECKLIST_ITEMS = [
    '여권 유효기간이 필요 기한까지 남아 있는지 공식 안내로 재확인',
    '왕복 항공권(좌석 확정·귀국일 증명) 준비',
    '국가별 비자·전자입국신고 확인 (예: 태국 TDAC, 싱가포르 SGAC)',
    '여행자보험 가입',
    '숙소 예약·환전·로밍 준비'
  ];
  function checklistCount(name) {
    var st = readChecklist()[name] || [];
    var n = 0;
    for (var i = 0; i < CHECKLIST_ITEMS.length; i++) if (st[i]) n++;
    return n;
  }
  function checklistHTML(name, cid) {
    var st = readChecklist()[name] || [];
    var items = CHECKLIST_ITEMS.map(function (text, i) {
      var id = 'cl-' + cid + '-' + i;
      return '<li><label for="' + id + '"><input type="checkbox" id="' + id + '" data-cl-item="' + i + '" data-cl-country="' + esc(name) + '"' + (st[i] ? ' checked' : '') + '><span>' + esc(text) + '</span></label></li>';
    }).join('');
    return '<div class="checklist" data-checklist="' + esc(name) + '" hidden><ul>' + items + '</ul><p class="cl-note">체크 상태는 이 브라우저에만 저장됩니다.</p></div>';
  }

  function nextActionsHTML(ev, res) {
    var inp = res.input;
    var c = ev.c;
    var html = '<div class="next-actions" data-verdict="' + ev.verdict + '">';
    if (ev.verdict === 'fail' || ev.verdict === 'caution') {
      var alt = bestAlternative(inp, ev.name);
      html += '<p class="na-title">' + (ev.verdict === 'fail' ? '지금 할 수 있는 다음 행동' : '여유가 없을 때 다음 행동') + '</p><div class="na-list">';
      if (alt) {
        html += '<button type="button" class="na-btn na-primary" data-jump-country="' + esc(alt.id) + '" data-action="least-loss-alt">' +
          '<span class="na-kicker">최소 손실 대안 1클릭 전환 — 내 여권으로 지금 갈 수 있는 최고 점수 AI 추천지</span>' +
          '<span class="na-label">' + esc(alt.name) + ' — ' + alt.score.toFixed(1) + '점 · ' + esc(alt.ruleShort) + (alt.ev.verdict === 'caution' ? ' (여유 ' + alt.ev.margin + '일)' : '') + '</span>' +
          '<span class="na-go" aria-hidden="true">→</span></button>';
      } else {
        html += '<p class="na-none">지금 여권으로는 12개 나라 모두 불가예요. 재발급이 먼저입니다.</p>';
      }
      html += '<a class="na-btn" data-action="renewal-gov24" href="' + esc(DATA.renewal.onlineUrl) + '" target="_blank" rel="noopener" aria-label="정부24 온라인 재발급 신청 (새 창)"><span>정부24 여권 재발급 신청 <small>온라인 재발급</small></span><span class="na-ext" aria-hidden="true">↗</span></a>';
      html += '<button type="button" class="na-btn" data-card-ics="' + esc(ev.name) + '" data-action="renewal-ics" aria-label="재발급 마지노선 .ics 저장 — 마지노선 30일 전 · 재발급 권장일"><span>재발급 알림 .ics 저장</span><small>마지노선 30일 전 · 재발급 권장일</small></button>';
      html += '<a class="na-btn" href="countries/' + esc(c.id) + '.html"><span>이 조건으로 ' + esc(ev.name) + ' 상세 규정 보기</span><span class="na-ext" aria-hidden="true">→</span></a>';
      html += '</div>';
    } else {
      html += '<p class="na-title">이 판정으로 이어서</p><div class="na-list">';
      html += '<a class="na-btn" href="countries/' + esc(c.id) + '.html?dep=' + esc(inp.dep) + '&amp;nights=' + inp.nights + '&amp;exp=' + esc(inp.exp) + '"><span>이 조건으로 ' + esc(ev.name) + ' 상세 규정 보기</span><span class="na-ext" aria-hidden="true">→</span></a>';
      html += '<button type="button" class="na-btn" data-card-copy="1">요약 복사</button>';
      html += '<button type="button" class="na-btn" data-card-txt="1">검산표 .txt</button>';
      html += '<button type="button" class="na-btn na-checklist-toggle" data-checklist-toggle="' + esc(ev.name) + '" data-action="checklist" aria-expanded="false" title="출국 전 준비 체크리스트"><span>출국 전 체크리스트</span><span class="cl-count" data-cl-count="' + esc(ev.name) + '">' + checklistCount(ev.name) + '/' + CHECKLIST_ITEMS.length + '</span></button>';
      html += '</div>' + checklistHTML(ev.name, c.id);
    }
    html += '</div>';
    return html;
  }

  function cardHTML(ev, res) {
    var c = ev.c, item = ev.item;
    var rankKind = (res.kind === 'category' || res.kind === 'direct') ? '국가' : '질문';
    var qLink = (res.kind === 'question') ? res.purpose.qUrl : DATA.meta.categoryUrl;
    var qLabel = (res.kind === 'question') ? 'GenRank 질문 보기' : 'GenRank 국가 순위';
    var prev = item.prevRank != null ? item.prevRank : (categoryEntryByName(ev.name) || {}).prevRank;
    var delta = (res.kind === 'category' || res.kind === 'direct') ? deltaHTML(prev == null ? null : prev, item.rank) : '';
    var ruleMain = esc(c.ruleLabel);
    var ruleSmall;
    if (c.ruleType === 'no_fixed') ruleSmall = '귀국일 ' + ev.ret + '까지 유효하면 됨';
    else if (c.ruleType === 'from_departure') ruleSmall = '귀국일 ' + ev.ret + ' + ' + c.months + '개월';
    else ruleSmall = '입국일 ' + ev.entry + ' + ' + c.months + '개월';
    var marginClass = ev.margin < 0 ? 'short' : (ev.verdict === 'caution' ? 'warn' : 'ok');
    var lastText, lastCls = '';
    if (ev.lastEntryPast) { lastText = ev.lastEntry + ' <small>(이미 지남)</small>'; lastCls = 'short'; }
    else { lastText = ev.lastEntry + ' <small>(오늘부터 D-' + ev.lastEntryInDays + ')</small>'; }
    if (ev.verdict === 'fail' && ev.expiredBeforeEntry) lastCls = 'short';
    var stampSmall = ev.verdict === 'pass' ? '+' + ev.margin + '일' : ev.verdict === 'caution' ? '+' + ev.margin + '일' : '-' + Math.abs(ev.margin) + '일';
    var verdictNote;
    if (ev.verdict === 'fail') {
      if (ev.expiredBeforeEntry) verdictNote = '여행 전에 여권이 만료됩니다. 출국일 ' + inpDep(res) + '보다 만료일 ' + inpExp(res) + '이(가) 앞서요.';
      else if (ev.expiresDuringTrip) verdictNote = '여행 중 여권이 만료됩니다. 귀국일 ' + ev.ret + '까지 여권이 유효해야 해요.';
      else verdictNote = '이 나라는 ' + esc(c.ruleLabel) + ' 기준이라 ' + ev.requiredUntil + '까지 여권이 유효해야 합니다. 내 여권은 ' + inpExp(res) + '까지라 ' + Math.abs(ev.margin) + '일 부족해요.';
    } else if (ev.verdict === 'caution') {
      verdictNote = '기준을 충족하지만 여유가 ' + ev.margin + '일뿐이에요. 항공사 탑승 수속이나 입국 심사에서 더 엄격하게 볼 수 있으니 재발급을 권장합니다.';
    } else {
      verdictNote = c.ruleType === 'no_fixed'
        ? esc(c.name) + '은 잔여기간 6개월 규정을 따로 두지 않습니다. 귀국일 ' + ev.ret + '까지 유효하면 되고, ' + ev.margin + '일 여유가 있어요.'
        : esc(c.ruleLabel) + ' 기준을 ' + ev.margin + '일 넘겨요. ' + ev.requiredUntil + '까지 유효하면 됩니다.';
    }
    var rankHref = (res.kind === 'question' && res.purpose.qUrl) ? res.purpose.qUrl : DATA.meta.categoryUrl;
    var rankTitle = res.kind === 'question' ? 'GenRank.com 질문 페이지에서 이 질문 순위 보기' : 'GenRank.com 국가 카테고리에서 이 순위 보기';
    return '' +
      '<article class="country-card" data-country="' + esc(ev.name) + '" data-verdict="' + ev.verdict + '">' +
        '<div class="cc-head">' +
          '<a class="cc-rank" href="' + esc(rankHref) + '" target="_blank" rel="noopener" title="' + esc(rankTitle) + '"><b>#' + item.rank + '</b><small>' + rankKind + ' ' + item.rank + '위</small></a>' +
          '<div class="cc-title"><h4>' + esc(ev.name) + delta + '</h4>' +
            '<p class="cc-score">' + scoreLineHTML(item, res.kind) + '</p>' +
            '<p class="cc-src" aria-label="GenRank.com 원문 링크">' +
              '<a class="src-chip" href="' + esc(DATA.meta.categoryUrl) + '" target="_blank" rel="noopener">GenRank 카테고리 ↗</a>' +
              '<a class="src-chip" href="' + esc(item.entityUrl || c.entityUrl) + '" target="_blank" rel="noopener">이 나라 GenRank 페이지 ↗</a>' +
              (res.kind === 'question' && res.purpose.qUrl ? '<a class="src-chip src-q" href="' + esc(res.purpose.qUrl) + '" target="_blank" rel="noopener">이 질문 GenRank 페이지 ↗</a>' : '') +
            '</p></div>' +
          '<div class="stamp" data-verdict="' + ev.verdict + '" aria-label="판정 ' + verdictWord(ev.verdict) + '"><b>' + verdictWord(ev.verdict) + '</b><small>' + esc(stampSmall) + '</small></div>' +
        '</div>' +
        '<dl class="cc-rows">' +
          '<div><dt>여권 기준</dt><dd><strong>' + ruleMain + '</strong> <small>· ' + esc(ruleSmall) + '</small></dd></div>' +
          '<div><dt>필요한 유효기한</dt><dd>' + ev.requiredUntil + '까지 <small>(입국일부터 ' + ev.requiredDays + '일)</small></dd></div>' +
          '<div><dt>내 여권</dt><dd>' + inpExp(res) + '까지 · <span class="' + marginClass + '">' + marginText(ev) + '</span></dd></div>' +
          '<div><dt>가장 늦은 입국일</dt><dd class="' + lastCls + '">' + lastText + '</dd></div>' +
        '</dl>' +
        '<p class="cc-note">' + verdictNote + '</p>' +
        '<p class="cc-note">' + esc(c.note) + '</p>' +
        '<p class="cc-note"><strong>비자:</strong> ' + esc(c.visa) + '</p>' +
        '<div class="cc-links">' +
          '<a href="' + esc(qLink) + '" target="_blank" rel="noopener">' + qLabel + '</a>' +
          '<a href="' + esc(item.entityUrl || c.entityUrl) + '" target="_blank" rel="noopener">' + esc(ev.name) + ' GenRank 페이지</a>' +
          '<a href="' + esc(c.sources[0].url) + '" target="_blank" rel="noopener">공식 안내 · ' + esc(c.sources[0].label) + '</a>' +
        '</div>' +
        nextActionsHTML(ev, res) +
      '</article>';
  }
  function inpDep(res) { return res.input.dep; }
  function inpExp(res) { return res.input.exp; }

  function chartSVG(res, width) {
    var evals = res.evals;
    var w = Math.max(300, Math.floor(width || 340));
    var rowH = 46, top = 24, bottom = 8;
    var labelW = w < 380 ? 72 : 92;
    var valW = w < 380 ? 76 : 94;
    var x0 = labelW + 2;
    var trackW = Math.max(80, w - x0 - valW - 8);
    var maxRemaining = Math.max.apply(null, evals.map(function (e) { return e.remainingDays; }).concat([0]));
    var maxRequired = Math.max.apply(null, evals.map(function (e) { return e.requiredDays; }).concat([0]));
    var maxScale = Math.max(190, Math.min(420, Math.max(maxRemaining, maxRequired) + 12));
    var h = top + evals.length * rowH + bottom;
    var colors = { pass: '#1C5B47', caution: '#93600F', fail: '#B3382C' };
    var parts = [];
    parts.push('<svg viewBox="0 0 ' + w + ' ' + h + '" width="' + w + '" height="' + h + '" role="img" aria-label="나라별 입국일 기준 여권 잔여 유효기간과 필요 기준 비교 막대그래프">');
    // top ticks
    [92, 183].forEach(function (t) {
      if (t < maxScale) {
        var tx = x0 + (t / maxScale) * trackW;
        parts.push('<line x1="' + tx.toFixed(1) + '" y1="14" x2="' + tx.toFixed(1) + '" y2="' + (h - 2) + '" stroke="#D7CDBA" stroke-width="1" stroke-dasharray="3 3"/>');
        parts.push('<text x="' + tx.toFixed(1) + '" y="10" text-anchor="middle" font-family="ui-monospace,Menlo,Consolas,monospace" font-size="9.5" fill="#66717C">' + (t === 92 ? '3개월' : '6개월') + '</text>');
      }
    });
    evals.forEach(function (ev, i) {
      var y = top + i * rowH;
      var barColor = colors[ev.verdict];
      var remainClamped = Math.max(0, Math.min(ev.remainingDays, maxScale));
      var bw = Math.max(ev.remainingDays > 0 ? 3 : 0, (remainClamped / maxScale) * trackW);
      var needX = x0 + Math.min(ev.requiredDays / maxScale, 1) * trackW;
      var over = ev.remainingDays > maxScale;
      parts.push('<text x="0" y="' + (y + 17) + '" font-size="13" font-weight="600" fill="#14212D">' + esc(ev.name) + '</text>');
      parts.push('<text x="0" y="' + (y + 31) + '" font-family="ui-monospace,Menlo,Consolas,monospace" font-size="9.5" fill="#66717C">' + (ev.verdict === 'pass' ? '가능' : ev.verdict === 'caution' ? '주의' : '불가') + '</text>');
      parts.push('<rect x="' + x0 + '" y="' + (y + 8) + '" width="' + trackW.toFixed(1) + '" height="15" fill="#E9E1D0" rx="1"/>');
      parts.push('<rect x="' + x0 + '" y="' + (y + 8) + '" width="' + bw.toFixed(1) + '" height="15" fill="' + barColor + '" rx="1"/>');
      if (over) parts.push('<text x="' + (x0 + trackW - 4) + '" y="' + (y + 20) + '" text-anchor="end" font-size="10" font-weight="700" fill="#FBF8F1">»</text>');
      parts.push('<rect x="' + (needX - 1.5).toFixed(1) + '" y="' + (y + 3) + '" width="3" height="25" fill="#14212D"/>');
      parts.push('<path d="M' + (needX - 4.5).toFixed(1) + ' ' + (y + 1) + 'h9l-4.5 7z" fill="#14212D"/>');
      parts.push('<text x="' + (w - 1) + '" y="' + (y + 16) + '" text-anchor="end" font-family="ui-monospace,Menlo,Consolas,monospace" font-size="12" font-weight="600" fill="#14212D">' + ev.remainingDays + '일</text>');
      parts.push('<text x="' + (w - 1) + '" y="' + (y + 30) + '" text-anchor="end" font-family="ui-monospace,Menlo,Consolas,monospace" font-size="9.5" fill="#66717C">필요 ' + ev.requiredDays + '일</text>');
      parts.push('<title>' + esc(ev.name) + ': 입국일 기준 잔여 ' + ev.remainingDays + '일, 필요 ' + ev.requiredDays + '일 · ' + verdictWord(ev.verdict) + '</title>');
    });
    parts.push('</svg>');
    return parts.join('');
  }

  function headlineText(res) {
    var n = res.n, pass = res.passCount, caution = res.cautionCount, evals = res.evals;
    if (n === 1) {
      var ev0 = evals[0];
      return ev0.name + ' — ' + verdictWord(ev0.verdict) + (ev0.margin < 0 ? ' (' + Math.abs(ev0.margin) + '일 부족)' : (ev0.margin <= 7 ? ' (여유 ' + ev0.margin + '일)' : ''));
    }
    if (pass === n) return 'AI가 꼽은 ' + n + '곳 모두 갈 수 있어요';
    if (pass > 0) return 'AI가 꼽은 ' + n + '곳 중 ' + pass + '곳 갈 수 있어요';
    if (caution > 0) return (caution === n ? 'AI가 꼽은 ' + n + '곳 모두 ' : '') + '기준은 넘기지만 여유가 없어요';
    return '아직 갈 수 있는 곳이 없어요';
  }

  function stickyHTML(res) {
    var evals = res.evals, n = res.n;
    var tally = n === 1 ? verdictWord(evals[0].verdict) : (res.passCount + '/' + n + ' 가능');
    var detail = evals.map(function (ev) { return ev.name + ' ' + verdictWord(ev.verdict); }).join(' · ');
    return '<div class="sticky-verdict" id="stickyVerdict" aria-hidden="true">' +
      '<span class="sv-tally">' + esc(tally) + '</span>' +
      '<span class="sv-text">' + esc(detail) + '</span>' +
      '<a class="sv-top" href="#checker" tabindex="-1">▲ 검산기</a></div>';
  }

  function renderResult(res, opts) {
    var root = $('#result');
    if (!root) return;
    var inp = res.input;
    var evals = res.evals;
    var n = res.n, pass = res.passCount, caution = res.cautionCount, fail = res.failCount;
    var purposeLabel, purposeLine;
    if (res.kind === 'direct') {
      var dri = rankInfo(evals[0].name);
      purposeLabel = '직접 고른 나라';
      purposeLine = evals[0].name + ' · GenRank.com 국가 카테고리 ' + (dri.rank != null ? dri.rank + '위' : '');
    } else {
      purposeLabel = res.purpose.label;
      purposeLine = '“' + res.purpose.question + '”';
    }
    var headline = headlineText(res);
    var meta = '출국 ' + inp.dep + ' · 현지 입국 ' + evals[0].entry + ' · ' + inp.nights + '박 ' + (inp.nights + 1) + '일 · 귀국 ' + evals[0].ret +
      ' · 여권 ' + inp.exp + ' 만료 (입국일 기준 ' + (evals[0].remainingDays >= 0 ? '잔여 ' + evals[0].remainingDays + '일' : '이미 만료') + ')';
    if (inp.overnight) meta += ' · 밤 비행기(다음 날 도착) 반영';
    if (inp.dep < TODAY) meta += ' · 지난 날짜로 계산';

    var cards = evals.map(function (ev) { return cardHTML(ev, res); }).join('');
    var facts = buildFacts(res).map(function (f) {
      return '<li><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 10h12M11 5l5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg><span><strong>' + esc(f.lead) + '</strong> ' + esc(f.text) + '</span></li>';
    }).join('');
    var week = res.kind === 'question' ? (res.purpose.week || DATA.meta.editionWeek) : curWeek();
    var sourceUrl = (res.kind === 'question') ? res.purpose.qUrl : DATA.meta.categoryUrl;
    var sourceText = (res.kind === 'question') ? 'GenRank.com 질문 페이지' : 'GenRank.com 국가 카테고리';

    var originBadge = isLive()
      ? '<span class="api-tag">실시간 API 응답</span> <span class="api-tag api-tag-live" data-live-phrase>' + esc(apiLivePhrase()) + '</span>'
      : (api.state === 'error' ? '<span class="api-tag is-snapshot">스냅샷 대체 · API 실패</span>'
        : (api.state === 'empty' ? '<span class="api-tag is-snapshot">빈 결과 · 스냅샷 대체</span>'
          : (apiIsPending() ? '<span class="api-tag is-loading">실시간 GenRank API 불러오는 중…</span>'
            : '<span class="api-tag is-snapshot">저장 스냅샷 모드</span>')));
    var originLine;
    if (isLive()) {
      originLine = '<strong data-live-phrase>' + esc(apiLivePhrase()) + '</strong> — GenRank.com API v2 실시간 응답 · GET /api/genrank/categories/' + esc(DATA.meta.categoryKey) + '/rankings · 생성 ' + esc(api.generatedLabel) + ' KST · ' + esc(api.total) + '개국 중 ' + esc(api.count) + '개국 수신 · 측정 주 ' + esc(api.weekLabel) + ' (' + esc(koDate(api.weekStart)) + ' 에디션)';
    } else if (api.state === 'empty') {
      originLine = '실시간 API 빈 결과(' + esc(api.reason) + ') — <strong>임시 스냅샷 표시 중</strong> · 국가 순위·점수는 마지막 저장 스냅샷(GenRank.com ' + esc(DATA.meta.editionWeek) + '주 · ' + esc(DATA.meta.fetchedAt) + ' 확인)으로 대체 · [다시 시도] 버튼으로 재요청';
    } else if (api.state === 'error') {
      originLine = '실시간 API 연결 실패(' + esc(api.reason) + ') — <strong>임시 스냅샷 표시 중</strong> · 국가 순위·점수는 마지막 저장 스냅샷(GenRank.com ' + esc(DATA.meta.editionWeek) + '주 · ' + esc(DATA.meta.fetchedAt) + ' 확인)으로 대체 · [다시 시도] 버튼으로 재요청';
    } else if (apiIsPending()) {
      originLine = '<strong>실시간 GenRank API 불러오는 중…</strong> — 응답이 도착하면 국가 순위·점수를 이번 주 GenRank.com API v2 응답으로 다시 계산합니다.';
    } else {
      originLine = '저장 스냅샷 모드(GenRank.com ' + esc(DATA.meta.editionWeek) + '주 · ' + esc(DATA.meta.fetchedAt) + ' 확인 · API 프록시 미설정)';
    }
    if (res.kind === 'question') originLine = '질문별 1~3위: GenRank.com 질문 결과(' + esc(res.purpose.week || DATA.meta.editionWeek) + '주 스냅샷) · ' + originLine;
    originLine += ' <span class="origin-links">' +
      (res.kind === 'question' && res.purpose.qUrl ? '<a href="' + esc(res.purpose.qUrl) + '" target="_blank" rel="noopener">질문 GenRank 원문 ↗</a>' : '') +
      '<a href="' + esc(DATA.meta.categoryUrl) + '" target="_blank" rel="noopener">GenRank.com 카테고리 원문 ↗</a></span>';
    var eyebrowBadge = res.kind === 'question'
      ? '<span class="api-tag is-snapshot">질문 결과 스냅샷</span>' + (isLive() ? ' <span class="api-tag">국가 순위 실시간 API</span> <span class="api-tag api-tag-live" data-live-phrase>' + esc(apiLivePhrase()) + '</span>' : (api.state === 'error' ? ' <span class="api-tag is-snapshot">국가 순위 스냅샷 대체</span>' : (api.state === 'empty' ? ' <span class="api-tag is-snapshot">국가 순위 빈 결과 · 스냅샷 대체</span>' : (apiIsPending() ? ' <span class="api-tag is-loading">국가 순위 실시간 API 불러오는 중…</span>' : ''))))
      : originBadge;

    var tally = n === 1
      ? '<strong>' + verdictWord(evals[0].verdict) + '</strong><span>' + esc(evals[0].name) + '</span>'
      : '<strong>' + pass + '/' + n + '</strong><span>갈 수 있는 곳' + (caution ? ' · 주의 ' + caution : '') + (fail ? ' · 불가 ' + fail : '') + '</span>';

    // v5: API 응답 전에는 저장된 주차를 먼저 보여 주지 않고 '실시간 API 불러오는 중'으로 시작한다(질문 스냅샷 제외).
    var pendingRanking = apiIsPending() && res.kind !== 'question';
    var eyebrowLead = pendingRanking ? 'GenRank.com API v2 ' : ('GenRank.com ' + esc(week) + '주 ');
    var noteLead = pendingRanking
      ? '<strong>측정 주:</strong> 실시간 GenRank API 응답이 도착하면 표시됩니다.'
      : '<strong>측정 주:</strong> GenRank.com ' + esc(week) + '주 (' + esc(res.kind === 'question' ? koDate(editionOfPurpose(res)) : curEditionKo()) + ' 에디션)';
    root.innerHTML = '' +
      '<div class="result-head">' +
        '<div>' +
          '<p class="result-eyebrow">검산 결과 · ' + esc(purposeLabel) + ' · ' + eyebrowLead + eyebrowBadge + '</p>' +
          '<h3 id="resultHeadline">' + esc(headline) + '</h3>' +
          '<p class="result-meta" id="resultMeta">' + esc(meta) + '</p>' +
          '<p class="result-meta">' + esc(purposeLine) + '</p>' +
        '</div>' +
        '<div class="result-tally" aria-label="판정 요약">' + tally + '</div>' +
      '</div>' +
      '<div class="result-origin" id="resultOrigin">' + originLine + '</div>' +
      '<div class="result-layout">' +
        '<div class="result-cards" id="resultCards">' + cards + '</div>' +
        '<aside class="result-side" aria-label="분석 차트와 다음 행동">' +
          '<div class="chart-box">' +
            '<div class="side-title"><span>잔여 유효기간 vs 필요 기준</span><small>단위: 일</small></div>' +
            '<div id="chart"></div>' +
            '<div class="chart-legend">' +
              '<span class="lg"><i class="pass"></i>가능</span><span class="lg"><i class="caution"></i>주의</span><span class="lg"><i class="fail"></i>불가</span>' +
              '<span class="lg"><i class="need"></i>세로선 = 필요 기준</span>' +
            '</div>' +
          '</div>' +
          '<div class="facts-box">' +
            '<div class="side-title"><span>여기서 나온 사실</span><small>계산 결과</small></div>' +
            '<ul class="facts" id="facts">' + facts + '</ul>' +
          '</div>' +
          '<div class="result-actions">' +
            '<button type="button" class="btn btn-outline btn-sm" id="copyBtn">요약 복사</button>' +
            '<button type="button" class="btn btn-outline btn-sm" id="txtBtn">검산표 .txt</button>' +
            '<button type="button" class="btn btn-outline btn-sm" id="shareBtn">공유 링크 복사</button>' +
            '<button type="button" class="btn btn-outline btn-sm" id="icsBtn">캘린더 .ics</button>' +
            '<a class="btn btn-outline btn-sm" href="' + esc(DATA.renewal.onlineUrl) + '" target="_blank" rel="noopener">정부24 여권 재발급</a>' +
          '</div>' +
          '<p class="copy-status" id="copyStatus" role="status" aria-live="polite"></p>' +
        '</aside>' +
      '</div>' +
      receiptHTML(res) +
      '<p class="result-note">' + noteLead + ' · 규정 확인일 ' + esc(DATA.meta.fetchedAt) + '. ' +
      '데이터 출처: <a href="' + esc(sourceUrl) + '" target="_blank" rel="noopener">' + esc(sourceText) + '</a> · ' +
      '<a href="' + esc(DATA.meta.categoryUrl) + '" target="_blank" rel="noopener">GenRank.com 국가 카테고리</a>. ' +
      '이 검산은 참고용이며 최종 입국 가능 여부는 항공사와 현지 출입국 심사관이 결정합니다. 기준일에 딱 붙은 경우 여유 있게 재발급하세요.</p>' +
      stickyHTML(res);

    root.hidden = false;
    // chart
    var chartEl = $('#chart');
    function draw() {
      if (!chartEl) return;
      var w = chartEl.clientWidth || 340;
      chartEl.innerHTML = chartSVG(res, w);
    }
    draw();
    state.lastChartDraw = draw;
    drawReceipt(res);

    if (!opts || !opts.noScroll) {
      var reduce = false;
      try { reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) {}
      try { root.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' }); } catch (e) {}
    }
  }
  function editionOfPurpose(res) {
    // 질문별 스냅샷은 2026-52주 에디션 기준
    return DATA.meta.editionDate;
  }

  /* ---------------- API status bar (v5: 상태별 배너) ---------------- */
  function renderModeBadge() {
    if (api.state === 'live') setBadge('live', '실시간 API · ' + api.weekLabel + '주', 'GenRank.com API v2에서 방금 받은 순위');
    else if (api.state === 'error') setBadge('error', '스냅샷 · API 실패', '실시간 API 연결 실패 — 임시 스냅샷 표시 중');
    else if (api.state === 'empty') setBadge('empty', '빈 결과 · 스냅샷', '실시간 API가 빈 결과를 돌려줘 임시 스냅샷 표시 중');
    else if (apiIsPending()) setBadge('loading', 'API 연결 중…', '실시간 GenRank API 응답을 기다리는 중');
    else setBadge('snapshot', '스냅샷 ' + DATA.meta.editionWeek, '저장 스냅샷 모드(API 프록시 미설정)');
  }
  // v5: 상태별 배너 HTML — 느린 응답(1200ms) · 빈 결과(EMPTY_RANKINGS) · 오류(5xx/네트워크/8초 타임아웃) · 성공
  function apiStatusBannerHTML() {
    var retryBtn = '<button type="button" class="api-btn api-retry" id="apiRetryBtn">다시 시도</button>';
    if (api.state === 'live') {
      var slowNote = (api.slow || api.elapsedMs >= API_SLOW_MS) ? ' · 응답 ' + (api.elapsedMs / 1000).toFixed(1) + '초 소요(늦은 응답)' : '';
      return '<span class="api-dot" aria-hidden="true"></span>' +
        '<span class="api-text"><strong>' + esc(apiLivePhrase()) + '</strong> — 실시간 API 응답 · GenRank.com API v2 · ' +
        esc(api.total) + '개국 중 ' + esc(api.count) + '개국 수신 · 생성 ' + esc(api.generatedLabel) + ' KST' + esc(slowNote) + '</span>' +
        '<button type="button" class="api-btn" id="apiReloadBtn">다시 불러오기</button>';
    }
    if (api.state === 'empty') {
      return '<span class="api-dot" aria-hidden="true"></span>' +
        '<span class="api-text"><strong>빈 결과 — API가 HTTP 200으로 응답했지만 순위 데이터가 비어 있습니다</strong> (' + esc(api.reason) + ') — <strong>임시 스냅샷 표시 중</strong> · 마지막 저장 스냅샷(' + esc(DATA.meta.editionWeek) + '주 · ' + esc(DATA.meta.fetchedAt) + ' 확인)으로 대체 표시</span>' + retryBtn;
    }
    if (api.state === 'error') {
      return '<span class="api-dot" aria-hidden="true"></span>' +
        '<span class="api-text"><strong>실시간 API 연결 실패</strong> (' + esc(api.reason) + ') — <strong>임시 스냅샷 표시 중</strong> · 마지막 저장 스냅샷(' + esc(DATA.meta.editionWeek) + '주 · ' + esc(DATA.meta.fetchedAt) + ' 확인)으로 대체 표시</span>' + retryBtn;
    }
    if (api.state === 'loading') {
      if (api.slow) {
        return '<span class="api-dot is-loading" aria-hidden="true"></span>' +
          '<span class="api-text"><strong>응답이 느립니다 — 실시간 API 불러오는 중…</strong> 1.2초 넘게 기다리는 중입니다 · GenRank.com API v2 · 연결이 끊긴 것은 아니에요 (최대 8초 후 중단 · 그 뒤에는 임시 스냅샷 표시 + 다시 시도)</span>';
      }
      return '<span class="api-dot is-loading" aria-hidden="true"></span><span class="api-text"><strong>실시간 API 불러오는 중…</strong> · GenRank.com API v2 · 측정 주·수신 국가 수는 응답이 도착하면 표시됩니다</span>';
    }
    return '<span class="api-dot" aria-hidden="true"></span><span class="api-text"><strong>저장 스냅샷 모드</strong> · GenRank.com ' + esc(DATA.meta.editionWeek) + '주 (' + esc(DATA.meta.fetchedAt) + ' 확인) · API 프록시 미설정</span>';
  }
  function renderApiStatus() {
    doc.documentElement.setAttribute('data-api-state', api.state);
    renderModeBadge();
    var bar = $('#apiStatus');
    if (!bar) return;
    bar.setAttribute('data-api-state', api.state);
    bar.setAttribute('data-slow', (api.state === 'loading' && api.slow) ? '1' : '0');
    bar.setAttribute('data-api-code', api.code || '');
    bar.setAttribute('data-slow-ms', String(API_SLOW_MS));
    bar.setAttribute('data-timeout-ms', String(API_TIMEOUT_MS));
    bar.innerHTML = apiStatusBannerHTML() +
      '<a class="api-src" href="' + esc(DATA.meta.categoryUrl) + '" target="_blank" rel="noopener">GenRank.com 카테고리 원문 ↗</a>';
  }
  function apiErrorReason(err) {
    if (err && (err.name === 'AbortError' || /abort/i.test(String(err.message || '')))) return '응답 시간 초과 — 8초 안에 응답이 오지 않아 중단';
    var status = err && err.httpStatus;
    var code = err && err.code ? String(err.code) : '';
    var suffix = code && /^[A-Z_]+$/.test(code) ? ' · ' + code : '';
    if (!status) return '네트워크 오류 또는 시간 초과';
    if (status === 401 || status === 403) return '인증 실패 HTTP ' + status + suffix;
    if (status === 429) return '호출 한도 초과 HTTP 429' + suffix;
    if (status === 503) return '서버 API 키 미설정 HTTP 503' + suffix;
    if (status === 502) return '프록시 업스트림 오류 HTTP 502' + suffix;
    if (status === 500) return '서버 오류 HTTP 500' + suffix;
    if (status === 200) return '응답에 순위 데이터가 없음' + suffix;
    return 'HTTP ' + status + suffix;
  }
  // v4: HTTP 200 응답이 비어 있는지(빈 배열·필수 필드 누락·규정 대조 국가 없음) 검사 → 문제 없으면 null
  function inspectLiveRankings(json) {
    var list = json && Array.isArray(json.rankings) ? json.rankings : null;
    if (!list) return { code: 'NO_RANKINGS_FIELD', text: 'rankings 필드가 없음' };
    if (!list.length) return { code: 'EMPTY_RANKINGS', text: 'rankings가 빈 배열' };
    var valid = 0, known = 0;
    list.forEach(function (r) {
      if (!r || typeof r.name !== 'string' || !r.name.trim()) return;
      var rank = typeof r.rank === 'number' ? r.rank : (typeof r.position === 'number' ? r.position : null);
      var score = typeof r.score === 'number' ? r.score : (typeof r.value === 'number' ? r.value : null);
      if (rank == null || score == null) return;
      valid++;
      if (DATA.countries[r.name]) known++;
    });
    if (!valid) return { code: 'EMPTY_FIELDS', text: '필수 필드(name·rank·score)가 비어 있음' };
    if (!known) return { code: 'NO_RULE_COUNTRY', text: '규정 대조 12개국이 응답에 없음' };
    return null;
  }
  function applyLiveRankings(json) {
    var list = json && Array.isArray(json.rankings) ? json.rankings : null;
    if (!list || !list.length) return false;
    var clean = [], byName = {};
    list.forEach(function (r) {
      if (!r || typeof r.name !== 'string') return;
      var rank = typeof r.rank === 'number' ? r.rank : (typeof r.position === 'number' ? r.position : null);
      var score = typeof r.score === 'number' ? r.score : (typeof r.value === 'number' ? r.value : null);
      if (rank == null || score == null) return;
      var prev = (typeof r.previous_rank === 'number') ? r.previous_rank : (typeof r.prev_rank === 'number' ? r.prev_rank : null);
      var entry = { name: r.name, rank: rank, score: score, previous_rank: prev };
      clean.push(entry);
      if (DATA.countries[r.name]) byName[r.name] = entry;
    });
    if (!clean.length || !Object.keys(byName).length) return false;
    var weekStart = toISO(json.week_start) || (json.meta && toISO(json.meta.week_start)) || null;
    api.rankings = clean;
    api.byName = byName;
    api.count = clean.length;
    api.total = typeof json.total === 'number' ? json.total : ((json.meta && typeof json.meta.total === 'number') ? json.meta.total : DATA.meta.categoryTotal);
    api.weekStart = weekStart || DATA.meta.editionDate;
    api.weekLabel = genrankWeekLabel(api.weekStart) || DATA.meta.editionWeek;
    api.generatedAt = (json.meta && (json.meta.generated_at || json.meta.generatedAt)) || json.generated_at || null;
    api.generatedLabel = formatKstDateTime(api.generatedAt || new Date().toISOString());
    api.apiVersion = (json.meta && json.meta.api_version) || json.api_version || 'v2';
    api.fetchedAt = Date.now();
    return true;
  }
  /* v5: 상태 전이 함수 — 이름 그대로 어떤 화면이 되는지 드러낸다 */
  function showApiLoading() {
    api.state = 'loading';
    api.slow = false;
    api.elapsedMs = 0;
    api.code = '';
    api.attempts++;
    renderApiStatus();
  }
  function showApiSlowNotice() {
    if (api.state !== 'loading') return;
    api.slow = true;
    renderApiStatus();   // '응답이 느립니다' 배너 (data-slow="1")
  }
  function showApiLive() {
    api.state = 'live';
    api.reason = '';
    api.code = '';
    api.slow = api.elapsedMs >= API_SLOW_MS;   // 늦게 온 응답이면 소요 시간과 '늦은 응답' 표기
    renderApiStatus();
    try { refreshAfterApiChange(); } catch (e) {}
  }
  function showApiEmpty(problem) {
    api.state = 'empty';
    api.httpStatus = 200;
    api.code = (problem && problem.code) || 'EMPTY_RANKINGS';
    api.reason = 'HTTP 200 · ' + api.code + ' — ' + ((problem && problem.text) || '순위 데이터가 비어 있음');
    api.slow = false;
    renderApiStatus();
    try { refreshAfterApiChange(); } catch (e) {}
  }
  function showApiError(err) {
    if (err && err.httpStatus === 200) {
      showApiEmpty({ code: err.code || 'INVALID_JSON', text: err.code === 'INVALID_JSON' ? '응답 본문이 JSON이 아님' : '응답에 순위 데이터가 없음' });
      return;
    }
    api.state = 'error';
    api.reason = apiErrorReason(err);
    api.httpStatus = (err && err.httpStatus) || null;
    api.code = (err && err.code) || '';
    api.slow = false;
    renderApiStatus();
    try { refreshAfterApiChange(); } catch (e) {}
  }
  // [다시 시도] · [다시 불러오기] 버튼 → 같은 요청을 다시 보낸다
  function retryApiFetch() { fetchLiveApi(); }
  // 8초 타임아웃: AbortController.abort() → catch의 showApiError → '응답 시간 초과' 배너
  function startApiTimeout(ctrl) {
    return setTimeout(function () { try { ctrl.abort(); } catch (e) {} }, API_TIMEOUT_MS);
  }
  // 1.2초 지연 경고: 응답이 없으면 showApiSlowNotice()
  function startApiSlowTimer() {
    return setTimeout(showApiSlowNotice, API_SLOW_MS);
  }
  function fetchLiveApi() {
    var url = genrankUrl();
    if (!url) { api.state = 'snapshot'; renderApiStatus(); return; }
    showApiLoading();
    var started = Date.now();
    var ctrl = null, timeoutId = null, slowId = null;
    try {
      ctrl = new AbortController();
      timeoutId = startApiTimeout(ctrl);    // 8000ms AbortController 타임아웃
      slowId = startApiSlowTimer();         // 1200ms 느린 응답 경고
    } catch (e) {}
    fetch(url, { signal: ctrl ? ctrl.signal : undefined, headers: { Accept: 'application/json' }, cache: 'no-store' })
      .then(function (r) {
        return r.text().then(function (txt) {
          var body = null;
          try { body = JSON.parse(txt); } catch (e) {}
          if (!r.ok) {
            var e = new Error('HTTP ' + r.status);
            e.httpStatus = r.status;
            e.code = (body && (body.code || body.error)) || '';
            throw e;
          }
          if (!body) { var e2 = new Error('invalid json'); e2.httpStatus = r.status; e2.code = 'INVALID_JSON'; throw e2; }
          return body;
        });
      })
      .then(function (json) {
        api.elapsedMs = Date.now() - started;
        var problem = inspectLiveRankings(json);   // 빈 결과: EMPTY_RANKINGS·EMPTY_FIELDS·NO_RANKINGS_FIELD·NO_RULE_COUNTRY
        if (!problem && applyLiveRankings(json)) {
          showApiLive();
        } else {
          showApiEmpty(problem || { code: 'EMPTY_RANKINGS', text: '순위 데이터가 비어 있음' });
        }
      }, function (err) {
        api.elapsedMs = Date.now() - started;
        showApiError(err);
      })
      .then(function () {
        if (timeoutId) clearTimeout(timeoutId);
        if (slowId) clearTimeout(slowId);
        fetchI18n();   // v4: 다국어 지수(en·ja)도 뒤이어 갱신
      });
  }
  function refreshAfterApiChange() {
    updateWeekLabels();
    setPurpose(state.purpose, { clearCountry: false });
    if (state.lastResult) {
      var res = computeResult(state.lastResult.input);
      if (res) { state.lastResult = res; renderResult(res, { noScroll: true }); }
    }
    renderParadox();
    renderMyPassport();
  }
  function updateWeekLabels() {
    $$('[data-week-label]').forEach(function (el) { el.textContent = curWeek(); });
    $$('[data-week-date-ko]').forEach(function (el) { el.textContent = curEditionKo(); });
  }
  function setBadge(mode, text, title) {
    var badge = $('#modeBadge');
    if (!badge) return;
    badge.setAttribute('data-mode', mode);
    badge.textContent = text;
    if (title) badge.title = title;
  }

  /* ---------------- AI 추천 역설 리포트 ---------------- */
  var HURDLE_GROUPS = [
    { id: 'jp', months: 0, title: '일본', sub: '잔여기간 제한 없음 · 체류기간 내 유효', names: ['일본'] },
    { id: 'mv', months: 1, title: '몰디브', sub: '입국일 + 1개월', names: ['몰디브'] },
    { id: 'sc', months: 3, title: '셰겐 이탈리아·스페인', sub: '셰겐 출국일 + 3개월', names: ['이탈리아', '스페인'] },
    { id: 'sea', months: 6, title: '6개월 기준 8개국', sub: '베트남·태국·대만·라오스·이집트 등 · 입국일 + 6개월', names: ['베트남', '태국', '대만', '싱가포르', '필리핀', '라오스', '이집트', '인도네시아'] }
  ];
  function hurdleStripHTML() {
    var items = HURDLE_GROUPS.map(function (g) {
      var ranked = g.names.map(function (n) {
        var ri = rankInfo(n);
        return { name: n, rank: ri.rank, score: Number(ri.score), url: entityUrlOf(n) };
      }).filter(function (x) { return x.rank != null; }).sort(function (a, b) { return a.rank - b.rank; });
      var top = ranked.slice(0, 2).map(function (x) {
        return '<a href="' + esc(x.url) + '" target="_blank" rel="noopener">' + esc(x.name) + '</a> <b>#' + x.rank + '</b> ' + x.score.toFixed(1) + '점';
      }).join(' · ');
      var more = ranked.length > 2 ? ' <span class="hs-more">+' + (ranked.length - 2) + '곳</span>' : '';
      var cells = '';
      for (var i = 0; i < 6; i++) cells += '<i' + (i < g.months ? ' class="on"' : '') + '></i>';
      return '<div class="hs-item hs-' + g.id + '" data-hs="' + g.id + '" data-months="' + g.months + '">' +
        '<div class="hs-top"><span class="hs-title">' + esc(g.title) + '</span><span class="hs-months"><b>' + g.months + '</b>개월</span></div>' +
        '<span class="hs-meter" aria-hidden="true">' + cells + '</span>' +
        '<span class="hs-sub">' + esc(g.sub) + '</span>' +
        '<span class="hs-rank">GenRank ' + top + more + '&nbsp;<span aria-hidden="true">↗</span></span>' +
        '</div>';
    }).join('');
    return '<aside class="rule-board hurdle-strip" id="hurdleStrip" aria-label="6개월 오해 바로잡기 — 나라별 여권 잔여 유효기간 기준과 GenRank.com 순위">' +
      '<div class="hs-head"><span class="rb-kicker">6개월 오해 바로잡기</span>' +
      '<span class="hs-note">“여권 6개월”은 만능이 아닙니다 — 나라마다 0·1·3·6개월, 옆에 GenRank.com 순위를 나란히</span></div>' +
      '<div class="hs-grid">' + items + '</div></aside>';
  }
  function lossExpValue() {
    if (state.lossExp) return state.lossExp;
    var saved = readSavedPassport();
    if (saved) return saved.exp;
    return addDays(TODAY, 200);
  }
  function lossData(exp) {
    var pd = paradoxData();
    var dep = addDays(TODAY, 30), nights = 3;
    var rows = [], total = 0, failSum = 0, okSum = 0;
    pd.known.forEach(function (x) {
      if (!x.c) return;
      var ev = evaluateCountry(x.name, dep, nights, exp, false);
      var r = { name: x.name, rank: x.rank, score: x.score, months: x.months, verdict: ev.verdict, margin: ev.margin, url: x.c.entityUrl };
      rows.push(r); total += x.score;
      if (ev.verdict === 'fail') failSum += x.score; else okSum += x.score;
    });
    var fails = rows.filter(function (r) { return r.verdict === 'fail'; }).sort(function (a, b) { return b.score - a.score; });
    var oks = rows.filter(function (r) { return r.verdict !== 'fail'; }).sort(function (a, b) { return b.score - a.score; });
    return { exp: exp, dep: dep, nights: nights, rows: rows, total: total, failSum: failSum, okSum: okSum, fails: fails, oks: oks, best: oks[0] || null, share: total > 0 ? failSum / total * 100 : 0 };
  }
  function lossListHTML(items, kind) {
    if (!items.length) return '<li class="lr-empty">' + (kind === 'ok' ? '없음 — 지금 여권으로는 전부 입국 불가' : '없음 — 모든 곳에 갈 수 있어요') + '</li>';
    return items.map(function (r) {
      return '<li class="lr-item"><a href="' + esc(r.url) + '" target="_blank" rel="noopener">' + esc(r.name) + ' <span class="lr-go" aria-hidden="true">↗</span></a>' +
        '<b>' + fmt1(r.score) + '점</b><em>' + r.months + '개월' + (kind === 'ok' && r.verdict === 'caution' ? ' · 주의 ' + r.margin + '일' : '') + '</em></li>';
    }).join('');
  }
  function lossResultHTML(exp) {
    var d = lossData(exp);
    var sub;
    if (d.best) {
      sub = '갈 수 있는 최고 점수는 <a href="' + esc(d.best.url) + '" target="_blank" rel="noopener">' + esc(d.best.name) + '</a>(' + fmt1(d.best.score) + '점 · ' + d.best.months + '개월 기준' + (d.best.verdict === 'caution' ? ' · 여유 ' + d.best.margin + '일' : '') + ') · 갈 수 있는 곳 ' + d.oks.length + '곳(' + fmt1(d.okSum) + '점).';
    } else {
      sub = '지금 여권으로는 상위 ' + d.rows.length + '곳 모두 불가예요. 재발급이 먼저입니다.';
    }
    return '<p class="loss-big">AI 추천 점수 <mark id="lossShare">' + d.share.toFixed(1) + '%</mark> · <b id="lossPoints">' + fmt1(d.failSum) + '점</b>이 내 여권으로 입국 불가</p>' +
      '<p class="loss-line" id="lossLine">AI 추천 상위 ' + d.rows.length + '곳 총점 ' + fmt1(d.total) + '점 중 ' + fmt1(d.failSum) + '점(' + d.share.toFixed(1) + '%)이 내 여권(' + esc(exp) + ' 만료)으로 입국 불가 — 출국일 ' + d.dep + ' · ' + d.nights + '박 ' + (d.nights + 1) + '일 기준.</p>' +
      '<p class="loss-sub" id="lossSub">' + sub + '</p>' +
      '<div class="loss-lists">' +
        '<div class="loss-col loss-fail"><h4>내 여권으로 입국 불가 <span id="lossFailHead">' + d.fails.length + '곳 · ' + fmt1(d.failSum) + '점</span></h4><ul id="lossFailList">' + lossListHTML(d.fails, 'fail') + '</ul></div>' +
        '<div class="loss-col loss-ok"><h4>갈 수 있는 곳 <span id="lossOkHead">' + d.oks.length + '곳 · ' + fmt1(d.okSum) + '점</span></h4><ul id="lossOkList">' + lossListHTML(d.oks, 'ok') + '</ul></div>' +
      '</div>';
  }
  function lossCardHTML() {
    var exp = lossExpValue();
    return '<div class="loss-card" id="lossCard">' +
      '<div class="loss-head"><p class="loss-eyebrow">내 여권 기준 탈락 점수 — GenRank.com 국가 순위 상위 10곳</p>' +
      '<h3 class="loss-title">AI 추천 점수, 내 여권으로는 얼마나 날아가나</h3></div>' +
      '<div class="loss-controls">' +
        '<div class="loss-field"><label for="lossExp">내 여권 만료일</label><input type="date" id="lossExp" value="' + esc(exp) + '" min="2026-01-01" max="2040-12-31" autocomplete="off"></div>' +
        '<div class="loss-quick" role="group" aria-label="빠른 선택">' +
          '<button type="button" class="loss-q" data-loss-quick="182">6개월 남음</button>' +
          '<button type="button" class="loss-q" data-loss-quick="122">4개월 남음</button>' +
          '<button type="button" class="loss-q" data-loss-quick="30">1개월 남음</button>' +
        '</div>' +
        '<p class="loss-basis">출국일 = 오늘 + 30일 · 3박 4일 기준 · 점수 출처: <a href="' + esc(DATA.meta.categoryUrl) + '" target="_blank" rel="noopener">GenRank.com 국가 카테고리 순위 원문 ↗</a></p>' +
      '</div>' +
      '<div id="lossResult" class="loss-result">' + lossResultHTML(exp) + '</div>' +
    '</div>';
  }
  function paradoxData() {
    var top = rankedUniverse(10).map(function (r) {
      var c = DATA.countries[r.name] || null;
      var months = c ? (c.ruleType === 'no_fixed' ? 0 : c.months) : null;
      return { name: r.name, rank: r.rank, score: Number(r.score), previous_rank: r.previous_rank, c: c, months: months };
    });
    var known = top.filter(function (x) { return x.months != null; });
    var six = known.filter(function (x) { return x.months >= 6; });
    var low = known.filter(function (x) { return x.months < 6; });
    var totalScore = known.reduce(function (s, x) { return s + x.score; }, 0);
    var sixScore = six.reduce(function (s, x) { return s + x.score; }, 0);
    var lowScore = low.reduce(function (s, x) { return s + x.score; }, 0);
    var topSix = six.slice().sort(function (a, b) { return a.rank - b.rank; })[0] || null;
    var topLow = low.slice().sort(function (a, b) { return a.rank - b.rank; })[0] || null;
    var lowByScore = low.slice().sort(function (a, b) { return b.score - a.score; });
    return {
      top: top, known: known, six: six, low: low,
      totalScore: totalScore, sixScore: sixScore, lowScore: lowScore,
      topSix: topSix, topLow: topLow, lowByScore: lowByScore, bestAlt: lowByScore[0] || null,
      avgSix: six.length ? sixScore / six.length : 0,
      avgLow: low.length ? lowScore / low.length : 0,
      share: totalScore > 0 ? sixScore / totalScore * 100 : 0
    };
  }
  function mentionData() {
    var map = {};
    DATA.purposes.forEach(function (p) {
      p.items.forEach(function (it) {
        var m = String(it.mention || '');
        if (m.indexOf('/') < 0) return;
        var a = parseInt(m.split('/')[0], 10);
        if (isNaN(a)) return;
        if (!map[it.name]) map[it.name] = { name: it.name, count: 0, q: 0 };
        map[it.name].count += a; map[it.name].q += 1;
      });
    });
    return Object.keys(map).map(function (k) { return map[k]; }).sort(function (a, b) { return b.count - a.count; });
  }
  function paradoxSavedNote(pd) {
    var saved = readSavedPassport();
    if (!saved) return '';
    var dep = addDays(TODAY, 30), nights = 3;
    var cap = [];
    pd.top.forEach(function (x) {
      if (!x.c) return;
      var ev = evaluateCountry(x.name, dep, nights, saved.exp, false);
      if (ev.verdict !== 'fail') cap.push({ name: x.name, score: x.score, verdict: ev.verdict, margin: ev.margin });
    });
    if (!cap.length) {
      return '<p class="ic-live" id="paradoxSavedNote"><strong>내 여권 기준</strong> — 저장한 여권(' + esc(saved.exp) + ' 만료)으로 ' + dep + ' 출국(3박 4일) 기준 상위 ' + pd.top.length + '곳 모두 불가예요. 재발급을 먼저 확인하세요.</p>';
    }
    cap.sort(function (a, b) { return b.score - a.score; });
    var best = cap[0];
    return '<p class="ic-live" id="paradoxSavedNote"><strong>내 여권 기준</strong> — 저장한 여권(' + esc(saved.exp) + ' 만료)으로 ' + dep + ' 출국(3박 4일)이면 상위 ' + pd.top.length + '곳 중 ' + cap.length + '곳 가능 · 최고 점수는 ' + esc(best.name) + ' (' + best.score.toFixed(1) + '점' + (best.verdict === 'caution' ? ' · 주의 ' + best.margin + '일' : '') + ').</p>';
  }
  function grNameLink(name) {
    return '<a href="' + esc(entityUrlOf(name)) + '" target="_blank" rel="noopener">' + esc(name) + '</a>';
  }
  function paradoxBodyHTML() {
    var pd = paradoxData();
    var maxScore = Math.max.apply(null, pd.top.map(function (x) { return x.score; }).concat([1]));
    var bars = pd.top.map(function (x) {
      var w = Math.max(4, Math.round(x.score / maxScore * 100));
      var hcls, hlabel, cells;
      if (x.months == null) { hcls = 'hx'; hlabel = '미수록'; cells = 0; }
      else { hcls = x.months === 0 ? 'h0' : (x.months >= 6 ? 'h6' : 'h1'); hlabel = x.months + '개월'; cells = x.months; }
      var cellHtml = '';
      for (var i = 0; i < 6; i++) cellHtml += '<i' + (i < cells ? ' class="on"' : '') + '></i>';
      var delta = '';
      if (x.previous_rank != null) {
        if (x.previous_rank > x.rank) delta = '<span class="pb-delta up">▲' + (x.previous_rank - x.rank) + '</span>';
        else if (x.previous_rank < x.rank) delta = '<span class="pb-delta down">▼' + (x.rank - x.previous_rank) + '</span>';
        else delta = '<span class="pb-delta same">–</span>';
      }
      var ent = x.c ? x.c.entityUrl : entityUrlOf(x.name);
      return '<li class="pbar" data-name="' + esc(x.name) + '" data-hurdle="' + (x.months == null ? '' : x.months) + '">' +
        '<span class="pb-rank">' + x.rank + '</span>' +
        '<span class="pb-name"><a href="' + esc(ent) + '" target="_blank" rel="noopener" title="' + esc(x.name) + ' GenRank.com 페이지">' + esc(x.name) + '</a>' + delta + '</span>' +
        '<span class="pb-track"><i class="pb-fill" style="width:' + w + '%"></i></span>' +
        '<span class="pb-score">' + x.score.toFixed(1) + '</span>' +
        '<span class="pb-hurdle ' + hcls + '" title="필요한 여권 잔여 유효기간"><span class="hbar">' + cellHtml + '</span><b>' + hlabel + '</b></span>' +
        '<a class="pb-link" href="' + esc(ent) + '" target="_blank" rel="noopener" aria-label="' + esc(x.name) + ' GenRank.com 페이지">↗</a>' +
        '</li>';
    }).join('');

    var heroStatement, heroSub;
    if (pd.six.length) {
      heroStatement = 'AI 추천 상위 ' + pd.known.length + '곳 중 <mark>' + pd.six.length + '곳(' + pd.share.toFixed(1) + '%)</mark>이 여권 6개월을 요구합니다.';
    } else {
      heroStatement = 'AI 추천 상위 ' + pd.known.length + '곳 중 여권 6개월을 요구하는 나라는 없습니다.';
    }
    var rank1 = pd.top[0] || null;
    if (pd.topLow && pd.topSix) {
      var hparts = [];
      if (rank1) hparts.push(rank1.rank + '위 ' + esc(rank1.name) + '(' + rank1.score.toFixed(1) + '점)은 ' + rank1.months + '개월');
      if (!(rank1 && rank1.name === pd.topSix.name)) hparts.push(pd.topSix.rank + '위 ' + esc(pd.topSix.name) + '(' + pd.topSix.score.toFixed(1) + '점)은 ' + pd.topSix.months + '개월');
      if (!(rank1 && rank1.name === pd.topLow.name)) hparts.push(pd.topLow.rank + '위 ' + esc(pd.topLow.name) + '(' + pd.topLow.score.toFixed(1) + '점)은 ' + pd.topLow.months + '개월');
      heroSub = hparts.join(' — ') + '.';
    } else {
      heroSub = '점수는 GenRank.com 국가 카테고리, 허들은 외교부·공관 안내의 여권 잔여 유효기간 기준입니다.';
    }

    var ins = [];
    // ① 6개월 장벽
    ins.push('<article class="insight-card" data-insight="six-wall"><span class="ic-num">01</span>' +
      '<h3>6개월 장벽 — 상위 ' + pd.known.length + '곳 중 ' + pd.six.length + '곳, 점수 비중 ' + pd.share.toFixed(1) + '%</h3>' +
      '<p>' + (pd.six.length ? '입국일 기준 6개월이 필요한 나라: ' + pd.six.map(function (x) { return grNameLink(x.name); }).join('·') + ' (' + pd.six.length + '곳). 합산 ' + pd.sixScore.toFixed(1) + '점으로 상위 ' + pd.known.length + '곳 총점 ' + pd.totalScore.toFixed(1) + '점의 ' + pd.share.toFixed(1) + '%. AI가 많이 꼽을수록 여권을 더 오래 요구합니다.' : '현재 6개월 기준 나라는 없습니다.') + '</p></article>');
    // ② 점수 ↔ 허들
    if (pd.topSix && pd.topLow) {
      var title2 = '점수와 허들은 따로 논다 — ' + pd.topLow.rank + '위 ' + esc(pd.topLow.name) + '(' + pd.topLow.score.toFixed(1) + '점)은 ' + pd.topLow.months + '개월 기준, ' + pd.topSix.rank + '위 ' + esc(pd.topSix.name) + '(' + pd.topSix.score.toFixed(1) + '점)은 ' + pd.topSix.months + '개월 기준';
      var body2 = '6개월 기준 ' + pd.six.length + '곳의 평균 점수는 ' + pd.avgSix.toFixed(1) + '점, 0~3개월 기준 ' + pd.low.length + '곳은 ' + pd.avgLow.toFixed(1) + '점. ' +
        (rank1 && rank1 === pd.topSix ? '이번 주 1위는 ' + esc(rank1.name) + '(' + rank1.score.toFixed(1) + '점) — 6개월 기준이라 AI가 가장 많이 꼽은 나라가 내 여권에 가장 먼저 걸립니다.' : (rank1 ? '이번 주 1위는 ' + esc(rank1.name) + '(' + rank1.score.toFixed(1) + '점 · ' + rank1.months + '개월 기준)이지만, 상위권의 절반 이상이 6개월 벽에 걸려 있습니다.' : ''));
      ins.push('<article class="insight-card" data-insight="score-hurdle"><span class="ic-num">02</span><h3>' + title2 + '</h3><p>' + body2 + '</p></article>');
    }
    // ③ 고점수·저허들 대안
    if (pd.bestAlt) {
      var lowList = pd.lowByScore.map(function (x) { return grNameLink(x.name) + ' ' + x.score.toFixed(1) + '점(' + x.months + '개월)'; }).join(' · ');
      ins.push('<article class="insight-card" data-insight="best-alt"><span class="ic-num">03</span>' +
        '<h3>' + (pd.six.length ? '6개월을 못 채우는 여권도 ' : '') + '상위 ' + pd.known.length + '곳 중 ' + pd.low.length + '곳은 갈 수 있어요 — 최고 점수는 ' + grNameLink(pd.bestAlt.name) + '(' + pd.bestAlt.score.toFixed(1) + '점)</h3>' +
        '<p>허들 3개월 이하: ' + lowList + '. 6개월 기준을 못 채우는 여권이어도 AI 추천 상위권에서 고를 수 있는 대안입니다.</p>' +
        paradoxSavedNote(pd) + '</article>');
    }
    // ④ AI 6곳 패널 언급
    var md = mentionData();
    if (md.length) {
      var totalAns = DATA.purposes.length * 24;
      var top5 = md.slice(0, 5).map(function (m) { return m.name + ' ' + m.count + '회(' + m.q + '개 질문)'; }).join(' · ');
      ins.push('<article class="insight-card" data-insight="mentions"><span class="ic-num">04</span>' +
        '<h3>AI 6곳 패널 — 질문 7개 ' + totalAns + '개 답변 중 가장 많이 언급된 나라는 ' + esc(md[0].name) + '(' + md[0].count + '회)</h3>' +
        '<p>' + esc(top5) + '. 질문별 GenRank.com 결과(2026-52주)의 “24개 답변 중 언급” 합계입니다. 상위 2곳(' + esc(md[0].name) + '·' + esc(md[1] ? md[1].name : '') + ')에 언급이 몰립니다.</p></article>');
    }

    return '<div class="paradox-hero" id="paradoxHero">' +
        '<p class="ph-eyebrow">GenRank.com 국가 순위 상위 ' + pd.top.length + '곳 × 여권 잔여 유효기간 기준</p>' +
        '<p class="ph-statement">' + heroStatement + '</p>' +
        '<p class="ph-sub">' + heroSub + '</p>' +
        '<p class="ph-links"><a href="' + esc(DATA.meta.categoryUrl) + '" target="_blank" rel="noopener">GenRank.com 국가 카테고리 순위 원문 ↗</a>' +
        (DATA.meta.methodologyUrl ? '<a href="' + esc(DATA.meta.methodologyUrl) + '" target="_blank" rel="noopener">측정 방법론 ↗</a>' : '') + '</p>' +
      '</div>' +
      hurdleStripHTML() +
      lossCardHTML() +
      '<div class="paradox-chart" aria-label="AI 추천 점수와 나라별 여권 잔여 유효기간 허들 비교 막대그래프">' +
        '<div class="pc-head"><span>순위·나라</span><span>AI 추천 점수(GenRank.com)</span><span>여권 허들</span><span>GenRank</span></div>' +
        '<ol class="pbars">' + bars + '</ol>' +
        '<div class="paradox-legend"><span><i class="h0"></i>0개월(제한 없음)</span><span><i class="h1"></i>1~3개월</span><span><i class="h6"></i>6개월</span><span>허들 칸 1개 = 1개월</span></div>' +
      '</div>' +
      '<div class="insights" id="paradoxInsights">' + ins.join('') + '</div>';
  }
  function renderParadox() {
    var body = $('#paradoxBody');
    if (!body) return;
    body.innerHTML = paradoxBodyHTML();
    var st = $('#paradoxStatus');
    if (st) {
      if (isLive()) st.innerHTML = '<span class="api-tag">' + esc(apiLivePhrase()) + '</span> 실시간 API 응답 — GenRank.com API v2 · ' + esc(api.weekLabel) + '주 · ' + esc(api.total) + '개국 중 ' + esc(api.count) + '개국 수신 · ' + esc(api.generatedLabel) + ' KST 생성 기준으로 계산했습니다.';
      else if (api.state === 'error') st.innerHTML = '<span class="api-tag is-snapshot">스냅샷 대체</span> 실시간 API 연결 실패(' + esc(api.reason) + ') — 임시 스냅샷 표시 중 · 저장 스냅샷(' + esc(DATA.meta.editionWeek) + '주 · ' + esc(DATA.meta.fetchedAt) + ' 확인) 기준으로 표시 중입니다.';
      else if (api.state === 'empty') st.innerHTML = '<span class="api-tag is-snapshot">빈 결과 · 스냅샷 대체</span> 실시간 API 빈 결과(' + esc(api.reason) + ') — 임시 스냅샷 표시 중 · 저장 스냅샷(' + esc(DATA.meta.editionWeek) + '주 · ' + esc(DATA.meta.fetchedAt) + ' 확인) 기준으로 표시 중입니다.';
      else if (apiIsPending()) st.innerHTML = '<span class="api-tag is-loading">실시간 GenRank API 불러오는 중…</span> 응답이 도착하면 이번 주 API 응답으로 다시 계산합니다.';
      else st.innerHTML = '<span class="api-tag is-snapshot">저장 스냅샷</span> GenRank.com ' + esc(DATA.meta.editionWeek) + '주(' + esc(DATA.meta.fetchedAt) + ' 확인) 기준입니다.';
    }
    try { renderCrossInsights(); } catch (e) {}
  }

  /* ========================================================================
   * v4: 출입국 판정 도장 — 여권 생존 탑승권 / 탈락 영수증 (Canvas → PNG)
   * ======================================================================== */
  function receiptData(res) {
    if (!res) return null;
    var evals = res.evals, n = res.n;
    var alive = res.passCount + res.cautionCount;
    var top = evals[0];
    var stamp = top.verdict === 'fail' ? 'DENIED' : 'PASS';
    // 탈락한 나라 중 국가 카테고리 점수(GenRank.com)가 가장 높은 곳 — 대안의 점수와 같은 저울(rankInfo).
    var fails = evals.filter(function (e) { return e.verdict === 'fail'; });
    fails.sort(function (a, b) { return Number(rankInfo(b.name).score) - Number(rankInfo(a.name).score); });
    var topFail = fails[0] || null;
    var alt = topFail ? bestAlternative(res.input, topFail.name) : null;
    return {
      n: n, alive: alive, passCount: res.passCount, cautionCount: res.cautionCount, failCount: res.failCount,
      survival: n ? alive / n * 100 : 0, stamp: stamp, top: top, topFail: topFail, alt: alt,
      topFailScore: topFail ? Number(rankInfo(topFail.name).score) : null,
      exp: res.input.exp, dep: res.input.dep, nights: res.input.nights, entry: top.entry, ret: top.ret,
      pending: res.kind !== 'question' && apiIsPending(),
      week: res.kind === 'question' ? (res.purpose.week || DATA.meta.editionWeek) : curWeek(),
      editionKo: res.kind === 'question' ? koDate(editionOfPurpose(res)) : curEditionKo(),
      catWeek: curWeek(), catEditionKo: curEditionKo(),
      purposeLabel: res.kind === 'direct' ? '직접 고른 나라' : (res.kind === 'category' ? '인기 전체' : res.purpose.label),
      question: res.kind === 'question' ? res.purpose.question : ''
    };
  }
  function receiptSourceLine(d) {
    if (d.pending) return '실시간 GenRank API 불러오는 중… · 응답이 도착하면 측정 주를 표시합니다 · 출처: GenRank.com';
    if (d.question) return 'GenRank.com 질문 결과 ' + d.week + '주 (' + d.editionKo + ' 에디션) · 국가 순위 ' + d.catWeek + '주 · 출처: GenRank.com';
    return 'GenRank.com ' + d.week + '주 (' + d.editionKo + ' 에디션) · 출처: GenRank.com';
  }
  function receiptAltLine(d) {
    if (d.topFail && d.alt) {
      var diff = d.alt.score - d.topFailScore;
      var diffTxt = diff > 0 ? '+' + diff.toFixed(1) + '점' : (diff < 0 ? '−' + Math.abs(diff).toFixed(1) + '점' : '동점');
      return {
        main: d.alt.name + ' · ' + d.alt.score.toFixed(1) + '점 · ' + d.alt.ruleShort + ' · ' + (d.alt.ev.verdict === 'pass' ? '+' + d.alt.ev.margin + '일 여유' : '주의 +' + d.alt.ev.margin + '일'),
        sub: '탈락 ' + d.topFail.name + '(' + d.topFailScore.toFixed(1) + '점) 대비 ' + diffTxt
      };
    }
    if (d.topFail) return { main: '대안 없음 — 12개국 모두 불가', sub: '정부24 여권 재발급이 먼저입니다' };
    return { main: '대안 필요 없음 — 전부 갈 수 있어요', sub: 'AI가 꼽은 ' + d.n + '곳 모두 내 여권으로 입국 가능' };
  }
  function receiptFailLine(d) {
    if (!d.topFail) return '탈락 없음 — AI가 꼽은 ' + d.n + '곳 모두 갈 수 있어요';
    return d.topFail.name + ' · ' + d.topFailScore.toFixed(1) + '점 · ' + Math.abs(d.topFail.margin) + '일 부족 (' + d.topFail.c.ruleLabel + ')';
  }
  function receiptHTML(res) {
    var d = receiptData(res);
    if (!d) return '';
    var alt = receiptAltLine(d);
    return '<section class="receipt-card" id="receiptCard" aria-labelledby="receiptTitle">' +
      '<div class="receipt-head">' +
        '<p class="receipt-eyebrow">출입국 심사 스타일 · 여권 생존 탑승권 / 탈락 영수증 <span class="receipt-spec">PNG 1080×1350</span></p>' +
        '<h3 id="receiptTitle">출입국 판정 <mark class="' + (d.stamp === 'PASS' ? 'is-pass' : 'is-denied') + '">' + d.stamp + '</mark> — AI가 꼽은 TOP ' + d.n + ' 중 내 여권 생존율 <mark>' + d.survival.toFixed(1) + '%</mark></h3>' +
        '<p class="receipt-sub">이 카드를 인스타 스토리·단톡방에 바로 올려 보세요. [PNG 저장]으로 내려받거나 [공유 링크 복사]로 같은 검산 결과를 보냅니다.</p>' +
      '</div>' +
      '<div class="receipt-body">' +
        '<figure class="receipt-figure"><canvas id="receiptCanvas" width="1080" height="1350" role="img" aria-label="여권 생존 탑승권 — 출입국 판정 ' + d.stamp + ', AI가 꼽은 TOP ' + d.n + ' 중 내 여권 생존율 ' + d.survival.toFixed(1) + '%"></canvas></figure>' +
        '<div class="receipt-side">' +
          '<dl class="receipt-facts" id="receiptSummary">' +
            '<div><dt>판정 도장</dt><dd><b>' + d.stamp + '</b> · AI 1순위 ' + esc(d.top.name) + ' ' + verdictWord(d.top.verdict) + '</dd></div>' +
            '<div><dt>생존율</dt><dd><b>' + d.survival.toFixed(1) + '%</b> — AI가 꼽은 TOP ' + d.n + ' 중 ' + d.alive + '곳 가능 (' + d.passCount + '곳 가능 · ' + d.cautionCount + '곳 주의 · ' + d.failCount + '곳 불가)</dd></div>' +
            '<div><dt>탈락한 최고 AI 추천</dt><dd>' + esc(receiptFailLine(d)) + '</dd></div>' +
            '<div><dt>가장 점수 손실이 적은 대안</dt><dd>' + esc(alt.main) + '<small>' + esc(alt.sub) + '</small></dd></div>' +
            '<div><dt>기준일 · 출처</dt><dd>기준일 ' + TODAY + ' · 출국 ' + esc(d.dep) + ' · ' + d.nights + '박 ' + (d.nights + 1) + '일 · 여권 ' + esc(d.exp) + ' 만료 · ' + esc(receiptSourceLine(d)) + '</dd></div>' +
          '</dl>' +
          '<div class="receipt-actions">' +
            '<button type="button" class="btn btn-primary btn-sm" id="receiptPngBtn">PNG 저장</button>' +
            '<button type="button" class="btn btn-outline btn-sm" id="receiptShareBtn">공유 링크 복사</button>' +
          '</div>' +
          '<p class="receipt-status" id="receiptStatus" role="status" aria-live="polite"></p>' +
          '<p class="receipt-fine">Canvas로 이 브라우저에서만 그립니다. 카드 맨 아래에 출처: GenRank.com 이 들어갑니다.</p>' +
        '</div>' +
      '</div></section>';
  }
  function setReceiptStatus(msg) {
    var el = $('#receiptStatus');
    if (el) el.textContent = msg;
  }
  function renderReceiptCanvas(cv, d) {
    var ctx = cv.getContext && cv.getContext('2d');
    if (!ctx || !d) return;
    var W = 1080, H = 1350;
    var INK = '#14212D', INK2 = '#36434F', MUTED = '#66717C', PAPER = '#F4EFE4', PAPER2 = '#FBF8F1', LINE = '#D7CDBA', LINE2 = '#BDB09A', RED = '#B3382C', RED_INK = '#8B281F', RED_SOFT = '#F5E2DD', GREEN = '#1C5B47', GREEN_SOFT = '#DDEAE2', AMBER = '#93600F';
    var SANS = '"Pretendard", "Apple SD Gothic Neo", "Noto Sans KR", "Malgun Gothic", sans-serif';
    var MONO = 'ui-monospace, Menlo, Consolas, "Liberation Mono", monospace';
    function F(weight, size) { return weight + ' ' + size + 'px ' + SANS; }
    function M(weight, size) { return weight + ' ' + size + 'px ' + MONO; }
    function setFont(weight, size, mono) { ctx.font = mono ? M(weight, size) : F(weight, size); }
    function fitFont(text, weight, size, maxW, minSize, mono) {
      var s = size;
      setFont(weight, s, mono);
      while (s > minSize && ctx.measureText(text).width > maxW) { s -= 2; setFont(weight, s, mono); }
      return s;
    }
    function roundRect(x, y, w, h, r) {
      ctx.beginPath();
      ctx.moveTo(x + r, y); ctx.lineTo(x + w - r, y); ctx.quadraticCurveTo(x + w, y, x + w, y + r);
      ctx.lineTo(x + w, y + h - r); ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
      ctx.lineTo(x + r, y + h); ctx.quadraticCurveTo(x, y + h, x, y + h - r);
      ctx.lineTo(x, y + r); ctx.quadraticCurveTo(x, y, x + r, y); ctx.closePath();
    }
    function verdictColor(v) { return v === 'pass' ? GREEN : (v === 'caution' ? AMBER : RED); }
    function verdictWord(v) { return v === 'pass' ? '가능' : v === 'caution' ? '주의' : '불가'; }

    // 종이 배경 + 이중 테두리
    ctx.fillStyle = PAPER; ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = INK; ctx.lineWidth = 4; ctx.strokeRect(24, 24, W - 48, H - 48);
    ctx.strokeStyle = LINE2; ctx.lineWidth = 1.5; ctx.strokeRect(34, 34, W - 68, H - 68);

    // 상단 잉크 밴드 (탑승권 헤더)
    ctx.fillStyle = INK; ctx.fillRect(34, 34, W - 68, 140);
    ctx.textBaseline = 'alphabetic'; ctx.textAlign = 'left';
    ctx.fillStyle = PAPER; setFont(800, 44); ctx.fillText('여권검산', 66, 104);
    setFont(600, 21); ctx.fillText('PASSPORT CHECK · 여권 생존 탑승권', 258, 102);
    ctx.textAlign = 'right'; setFont(600, 20, true); ctx.fillStyle = '#C9D3DC';
    ctx.fillText('BOARDING PASS · No. 0758-' + TODAY.replace(/-/g, ''), W - 66, 102);
    ctx.textAlign = 'left';

    // 절취선
    ctx.setLineDash([14, 10]); ctx.strokeStyle = LINE2; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(34, 208); ctx.lineTo(W - 34, 208); ctx.stroke(); ctx.setLineDash([]);

    // 킥커
    ctx.fillStyle = RED; setFont(600, 30);
    ctx.fillText('AI가 꼽은 ' + d.purposeLabel + ' TOP ' + d.n + ' 중 내 여권 생존율', 64, 272);

    // 큰 생존율 숫자
    var bigTxt = d.survival.toFixed(1) + '%';
    var bigSize = fitFont(bigTxt, 800, 150, 430, 84);
    ctx.fillStyle = d.alive === 0 ? RED : (d.alive === d.n ? GREEN : INK);
    setFont(800, bigSize); ctx.fillText(bigTxt, 60, 448);
    var bigW = ctx.measureText(bigTxt).width;
    var infoX = 60 + bigW + 34;
    var infoW = 742 - infoX;
    if (infoW > 120) {
      ctx.fillStyle = INK2; fitFont('AI가 꼽은 ' + d.n + '곳 중', 600, 30, infoW, 18); ctx.fillText('AI가 꼽은 ' + d.n + '곳 중', infoX, 350);
      ctx.fillStyle = INK; fitFont(d.alive + '곳 입국 가능', 800, 42, infoW, 20); ctx.fillText(d.alive + '곳 입국 가능', infoX, 402);
      ctx.fillStyle = MUTED; fitFont(d.failCount + '곳 불가 · ' + d.cautionCount + '곳 주의', 600, 25, infoW, 16); ctx.fillText(d.failCount + '곳 불가 · ' + d.cautionCount + '곳 주의', infoX, 440);
    }

    // 출입국 판정 도장 (PASS / DENIED)
    (function () {
      var cx = 884, cy = 352, r = 132;
      var col = d.stamp === 'PASS' ? GREEN : RED;
      ctx.save(); ctx.translate(cx, cy); ctx.rotate(-9 * Math.PI / 180);
      ctx.strokeStyle = col; ctx.fillStyle = col; ctx.textAlign = 'center';
      ctx.lineWidth = 9; ctx.beginPath(); ctx.arc(0, 0, r, 0, Math.PI * 2); ctx.stroke();
      ctx.lineWidth = 2.5; ctx.beginPath(); ctx.arc(0, 0, r - 16, 0, Math.PI * 2); ctx.stroke();
      fitFont(d.stamp, 800, 86, r * 1.7, 44); ctx.fillText(d.stamp, 0, 14);
      setFont(600, 22); ctx.fillText('AI 1위 ' + d.top.name, 0, 54);
      setFont(600, 22);
      ctx.fillText(d.top.verdict === 'fail' ? (Math.abs(d.top.margin) + '일 부족') : (d.top.verdict === 'caution' ? ('여유 ' + d.top.margin + '일') : '입국 가능'), 0, 82);
      ctx.restore(); ctx.textAlign = 'left';
    })();

    // 구분선
    ctx.strokeStyle = INK; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(64, 512); ctx.lineTo(W - 64, 512); ctx.stroke();

    // 나라별 라인 아이템
    var n = d.n, rowH = n <= 2 ? 140 : (n === 3 ? 122 : (n === 4 ? 92 : 74));
    var areaTop = 536, areaBottom = 930;
    var rowsTop = areaTop + Math.max(0, Math.floor((areaBottom - areaTop - n * rowH) / 2));
    d.res = d.res || null;
    var evals = state.lastResult ? state.lastResult.evals : [d.top];
    for (var i = 0; i < evals.length; i++) {
      var ev = evals[i], it = ev.item, y0 = rowsTop + i * rowH;
      ctx.strokeStyle = LINE; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(64, y0); ctx.lineTo(W - 64, y0); ctx.stroke();
      var nameBase = y0 + Math.min(58, Math.round(rowH * 0.52));
      ctx.fillStyle = RED_INK; setFont(600, 26, true); ctx.fillText('#' + it.rank, 64, nameBase);
      ctx.fillStyle = INK; setFont(800, rowH >= 100 ? 46 : 40); ctx.fillText(ev.name, 132, nameBase);
      var nw = ctx.measureText(ev.name).width;
      ctx.fillStyle = MUTED; fitFont(ev.c.ruleLabel, 600, 22, W - 420 - (132 + nw + 18), 14);
      if (132 + nw + 18 < W - 430) ctx.fillText(ev.c.ruleLabel, 132 + nw + 18, nameBase - 4);
      ctx.fillStyle = MUTED; setFont(400, 20);
      var subLine = 'GenRank ' + Number(rankInfo(ev.name).score).toFixed(1) + '점 · ' + ev.c.ruleShort + ' · ' + ev.entry + ' 입국 / ' + ev.ret + ' 귀국';
      fitFont(subLine, 400, 20, W - 132 - 240, 13); ctx.fillText(subLine, 132, nameBase + 30);
      ctx.textAlign = 'right'; ctx.fillStyle = verdictColor(ev.verdict); setFont(800, 34); ctx.fillText(verdictWord(ev.verdict), W - 66, nameBase);
      ctx.fillStyle = MUTED; setFont(600, 22); ctx.fillText(ev.margin < 0 ? (Math.abs(ev.margin) + '일 부족') : ('+' + ev.margin + '일 여유'), W - 66, nameBase + 30);
      ctx.textAlign = 'left';
    }
    ctx.strokeStyle = LINE; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(64, rowsTop + evals.length * rowH); ctx.lineTo(W - 64, rowsTop + evals.length * rowH); ctx.stroke();

    // 탈락한 최고 AI 추천 / 가장 점수 손실이 적은 대안
    // v5: 녹색 대안 박스 아랫줄과 아래 '기준일' 글자 사이를 10px 안팎으로 띄운다(두 박스 모두 16px 위로).
    var boxTop = 938;
    ctx.fillStyle = RED_SOFT; ctx.fillRect(64, boxTop, W - 128, 96); ctx.strokeStyle = RED_INK; ctx.lineWidth = 2; ctx.strokeRect(64, boxTop, W - 128, 96);
    ctx.fillStyle = RED_INK; setFont(600, 22); ctx.fillText('탈락한 최고 AI 추천', 86, boxTop + 32);
    var failTxt = receiptFailLine(d);
    ctx.fillStyle = INK; fitFont(failTxt, 800, 36, W - 128 - 44, 20); ctx.fillText(failTxt, 86, boxTop + 76);

    var alt = receiptAltLine(d);
    ctx.fillStyle = GREEN_SOFT; ctx.fillRect(64, boxTop + 108, W - 128, 104); ctx.strokeStyle = GREEN; ctx.lineWidth = 2; ctx.strokeRect(64, boxTop + 108, W - 128, 104);
    ctx.fillStyle = GREEN; setFont(600, 22); ctx.fillText('가장 점수 손실이 적은 대안', 86, boxTop + 140);
    ctx.fillStyle = INK; fitFont(alt.main, 800, 34, W - 128 - 44, 18); ctx.fillText(alt.main, 86, boxTop + 178);
    ctx.fillStyle = GREEN; setFont(600, 20); ctx.fillText(alt.sub, 86, boxTop + 204);

    // 기준일 · 측정 주 · 출처
    var srcLine = receiptSourceLine(d);
    ctx.fillStyle = INK2; fitFont('기준일 ' + TODAY + ' · 출국 ' + d.dep + ' · ' + d.nights + '박 ' + (d.nights + 1) + '일 · 여권 ' + d.exp + ' 만료', 600, 22, W - 128, 14);
    ctx.fillText('기준일 ' + TODAY + ' · 출국 ' + d.dep + ' · ' + d.nights + '박 ' + (d.nights + 1) + '일 · 여권 ' + d.exp + ' 만료', 64, 1180);
    ctx.fillStyle = INK; fitFont(srcLine, 600, 22, W - 128, 14); ctx.fillText(srcLine, 64, 1208);
    ctx.fillStyle = MUTED; setFont(400, 16);
    ctx.fillText('passport-check-genrank.pages.dev · 참고용 — 최종 입국 허가는 항공사·현지 출입국 심사관이 결정', 64, 1234);

    // 하단 잉크 밴드
    ctx.fillStyle = INK; ctx.fillRect(34, 1256, W - 68, 60);
    ctx.fillStyle = PAPER; setFont(600, 22); ctx.fillText('여권검산 · 여권 생존 탑승권', 66, 1294);
    ctx.textAlign = 'right'; setFont(600, 20, true); ctx.fillStyle = '#C9D3DC'; ctx.fillText('출처: GenRank.com', W - 66, 1293); ctx.textAlign = 'left';
  }
  function drawReceipt(res) {
    var cv = $('#receiptCanvas');
    if (!cv) return;
    var d = receiptData(res);
    state.lastReceipt = d;
    renderReceiptCanvas(cv, d);
    if (doc.fonts && doc.fonts.load) {
      try {
        var p = doc.fonts.load('800 40px Pretendard', '여권검산');
        if (p && p.then) p.then(function () { if ($('#receiptCanvas') === cv) renderReceiptCanvas(cv, d); }, function () {});
      } catch (e) {}
    }
  }

  /* ========================================================================
   * v4: GenRank × 여권 규정 교차 발견 (#crossInsights · #cliffTimeline)
   * ======================================================================== */
  var i18nApi = {
    en: { state: 'idle', rankings: [], byKo: {}, weekStart: null, total: null, generatedLabel: '', error: '' },
    ja: { state: 'idle', rankings: [], byKo: {}, weekStart: null, total: null, generatedLabel: '', error: '' }
  };
  function i18nMeta(lang) { return (DATA.i18n && DATA.i18n.indices && DATA.i18n.indices[lang]) || null; }
  function i18nSource(lang) {
    var live = i18nApi[lang], snap = i18nMeta(lang);
    if (live && live.state === 'live' && live.rankings.length) {
      return { lang: lang, state: 'live', label: snap ? snap.label : (lang === 'en' ? '영어(북미) 지수' : '일본어 지수'), cadence: '월간',
        week: (live.weekStart || '') + ' 에디션', weekStart: live.weekStart, total: live.total, generatedLabel: live.generatedLabel, rankings: live.rankings };
    }
    if (snap) {
      return { lang: lang, state: 'snapshot', label: snap.label, cadence: snap.cadence, week: snap.weekStart + ' 에디션',
        weekStart: snap.weekStart, total: snap.total, checkedAtKst: snap.checkedAtKst, rankings: snap.rankings };
    }
    return null;
  }
  function fetchI18n() {
    var base = String(CONFIG.proxyBase || '').trim();
    if (!base || !DATA.i18n) return;
    ['en', 'ja'].forEach(function (lang) {
      var url = base.replace(/\/$/, '') + '/categories/' + DATA.meta.categoryKey + '/rankings?language=' + lang + '&limit=50';
      var ctrl = null, timer = null;
      try { ctrl = new AbortController(); timer = setTimeout(function () { try { ctrl.abort(); } catch (e) {} }, 8000); } catch (e) {}
      fetch(url, { signal: ctrl ? ctrl.signal : undefined, headers: { Accept: 'application/json' }, cache: 'no-store' })
        .then(function (r) { return r.text().then(function (t) { var b = null; try { b = JSON.parse(t); } catch (e) {} if (!r.ok || !b) throw new Error('HTTP ' + r.status); return b; }); })
        .then(function (json) {
          var list = json && Array.isArray(json.rankings) ? json.rankings : [];
          var map = (DATA.i18n.nameMap && DATA.i18n.nameMap[lang]) || {};
          var clean = [], byKo = {}, known = 0;
          list.forEach(function (x) {
            if (!x || typeof x.name !== 'string') return;
            var rank = typeof x.rank === 'number' ? x.rank : null;
            var score = typeof x.score === 'number' ? x.score : null;
            if (rank == null || score == null) return;
            var ko = map[x.name] || null;
            var e = { rank: rank, name: x.name, score: score, ko: ko };
            clean.push(e);
            if (ko && DATA.countries[ko]) { byKo[ko] = e; known++; }
          });
          if (!clean.length || !known) {
            i18nApi[lang].state = 'empty';
            i18nApi[lang].error = clean.length ? '한국어 규정 대조 가능한 나라 없음' : '빈 응답';
          } else {
            i18nApi[lang].state = 'live'; i18nApi[lang].error = '';
            i18nApi[lang].rankings = clean; i18nApi[lang].byKo = byKo;
            var ws = toISO(json.week_start) || (json.meta && toISO(json.meta.week_start)) || null;
            if (!ws && json.week_start) ws = String(json.week_start).slice(0, 10);
            i18nApi[lang].weekStart = ws;
            i18nApi[lang].total = typeof json.total === 'number' ? json.total : clean.length;
            i18nApi[lang].generatedLabel = formatKstDateTime((json.meta && (json.meta.generated_at || json.meta.generatedAt)) || json.generated_at || new Date().toISOString());
          }
          try { renderCrossInsights(); } catch (e) {}
        }, function () {
          i18nApi[lang].state = 'error'; i18nApi[lang].error = '연결 실패'; try { renderCrossInsights(); } catch (e) {}
        })
        .then(function () { if (timer) clearTimeout(timer); });
    });
  }
  function ruleMonths(name) {
    var c = DATA.countries[name];
    if (!c) return null;
    return c.ruleType === 'no_fixed' ? 0 : c.months;
  }
  function crossUniverse() {
    var out = [];
    rankedUniverse().forEach(function (r) {
      var c = DATA.countries[r.name];
      if (!c) return;
      out.push({ name: r.name, rank: r.rank, score: Number(r.score), months: c.ruleType === 'no_fixed' ? 0 : c.months, url: c.entityUrl, ruleLabel: c.ruleLabel });
    });
    return out;
  }
  function blindSpotData() {
    var known = crossUniverse();
    function tier(id, rows) {
      var total = 0, s6 = 0, s03 = 0, six = [], low = [];
      rows.forEach(function (x) { total += x.score; if (x.months >= 6) { six.push(x); s6 += x.score; } if (x.months <= 3) { low.push(x); s03 += x.score; } });
      var p6 = total ? s6 / total * 100 : 0, p03 = total ? s03 / total * 100 : 0;
      return { id: id, rows: rows.length, total: total, sixCount: six.length, sixScore: s6, lowCount: low.length, lowScore: s03,
        p6: p6, p03: p03, index: p6 - p03, ratio: p03 ? p6 / p03 : null,
        sixNames: six.map(function (x) { return x.name; }), lowNames: low.map(function (x) { return x.name; }) };
    }
    var top10 = known.filter(function (x) { return x.rank <= 10; }).slice(0, 10);
    var top50 = known.filter(function (x) { return x.rank <= 50; });
    return [tier('top10', top10), tier('top50', top50)];
  }
  function altPairsData(limit) {
    var known = crossUniverse().filter(function (x) { return x.rank <= 50; });
    var pairs = [];
    known.forEach(function (s) {
      if (s.months < 3) return;
      var cands = known.filter(function (a) { return a.name !== s.name && a.months <= s.months - 3; });
      if (!cands.length) return;
      var best = null;
      cands.forEach(function (a) {
        var d = Math.abs(s.score - a.score);
        if (!best || d < best.d || (d === best.d && a.rank < best.alt.rank)) best = { alt: a, d: d };
      });
      pairs.push({ strict: s, alt: best.alt, diff: s.score - best.alt.score, absDiff: best.d, monthDrop: s.months - best.alt.months });
    });
    pairs.sort(function (a, b) { return a.absDiff - b.absDiff || (a.strict.rank - b.strict.rank); });
    return pairs.slice(0, limit || 3);
  }
  function cliffLabel(months) { return months >= 6 ? '6개월 절벽' : months >= 3 ? '3개월 절벽' : months >= 1 ? '1개월 절벽' : '0개월(일본) 절벽'; }
  function cliffData(exp) {
    var top = crossUniverse().filter(function (x) { return x.rank <= 10; }).slice(0, 10);
    var total = 0; top.forEach(function (x) { total += x.score; });
    var refDep = addDays(TODAY, 30);
    var order = [], byDate = {};
    top.forEach(function (x) {
      var ev = evaluateCountry(x.name, refDep, 3, exp, false);
      var g = byDate[ev.lastEntry];
      if (!g) { g = byDate[ev.lastEntry] = { date: ev.lastEntry, months: 0, items: [], score: 0 }; order.push(g); }
      g.items.push(x.name); g.score += x.score; g.months = Math.max(g.months, x.months);
    });
    order.sort(function (a, b) { return a.date < b.date ? -1 : a.date > b.date ? 1 : 0; });
    var running = total, cliffs = [];
    order.forEach(function (g) {
      var before = total ? Math.max(0, running) / total * 100 : 0;
      running = Math.max(0, running - g.score); // 부동소수점 잔차로 -0.0%가 찍히지 않게 0에서 멈춤
      var after = total ? running / total * 100 : 0;
      cliffs.push({ date: g.date, months: g.months, items: g.items, score: g.score, dropShare: total ? g.score / total * 100 : 0,
        before: before, after: after, dday: diffDays(g.date, TODAY), past: g.date < TODAY, label: cliffLabel(g.months) });
    });
    var start = 0;
    top.forEach(function (x) { if (evaluateCountry(x.name, TODAY, 3, exp, false).verdict !== 'fail') start += x.score; });
    return { exp: exp, today: TODAY, total: total, startShare: total ? start / total * 100 : 0, cliffs: cliffs };
  }
  function cliffSVG(cl) {
    var VW = 600, VH = 200, L = 36, R = 12, T = 28, B = 34;
    var pw = VW - L - R, ph = VH - T - B;
    var t0 = parseISO(TODAY).getTime(), t1 = parseISO(cl.exp).getTime();
    var span = Math.max(1, Math.round((t1 - t0) / 86400000));
    function xOf(d) { var days = Math.round((parseISO(d).getTime() - t0) / 86400000); var f = Math.max(0, Math.min(1, days / span)); return L + f * pw; }
    function yOf(p) { return T + (1 - Math.max(0, Math.min(100, p)) / 100) * ph; }
    var mono = 'ui-monospace,Menlo,Consolas,monospace';
    var parts = [];
    parts.push('<svg class="cliff-svg" viewBox="0 0 ' + VW + ' ' + VH + '" role="img" aria-label="여권 만료(' + esc(cl.exp) + ')까지 AI 추천 점수 비중이 절벽마다 떨어지는 단계형 차트">');
    [0, 50, 100].forEach(function (p) {
      parts.push('<line x1="' + L + '" y1="' + yOf(p).toFixed(1) + '" x2="' + (VW - R) + '" y2="' + yOf(p).toFixed(1) + '" stroke="#D7CDBA" stroke-width="1"' + (p === 0 ? '' : ' stroke-dasharray="3 3"') + '/>');
      parts.push('<text x="' + (L - 4) + '" y="' + (yOf(p) + 3).toFixed(1) + '" text-anchor="end" font-family="' + mono + '" font-size="9" fill="#66717C">' + p + '%</text>');
    });
    var cur = cl.startShare, x = xOf(TODAY);
    var d = 'M' + x.toFixed(1) + ' ' + yOf(cur).toFixed(1);
    var area = d + ' L' + x.toFixed(1) + ' ' + yOf(0).toFixed(1);
    var future = cl.cliffs.filter(function (c) { return c.date >= TODAY; });
    future.forEach(function (c) {
      var nx = xOf(addDays(c.date, 1));
      d += ' L' + nx.toFixed(1) + ' ' + yOf(cur).toFixed(1) + ' L' + nx.toFixed(1) + ' ' + yOf(c.after).toFixed(1);
      area += ' L' + nx.toFixed(1) + ' ' + yOf(cur).toFixed(1) + ' L' + nx.toFixed(1) + ' ' + yOf(c.after).toFixed(1);
      cur = c.after;
    });
    var ex = xOf(cl.exp);
    d += ' L' + ex.toFixed(1) + ' ' + yOf(cur).toFixed(1);
    area += ' L' + ex.toFixed(1) + ' ' + yOf(cur).toFixed(1) + ' L' + ex.toFixed(1) + ' ' + yOf(0).toFixed(1) + ' Z';
    parts.push('<path d="' + area + '" fill="#E9E1D0"/>');
    parts.push('<path class="cliff-step" d="' + d + '" fill="none" stroke="#14212D" stroke-width="2.5" stroke-linejoin="round"/>');
    parts.push('<circle cx="' + x.toFixed(1) + '" cy="' + yOf(cl.startShare).toFixed(1) + '" r="4" fill="#14212D"/>');
    future.forEach(function (c, i) {
      var nx = xOf(addDays(c.date, 1));
      parts.push('<line x1="' + nx.toFixed(1) + '" y1="' + T + '" x2="' + nx.toFixed(1) + '" y2="' + (VH - B) + '" stroke="#B3382C" stroke-width="1.2" stroke-dasharray="3 3"/>');
      var lx = Math.min(VW - R - 26, Math.max(L + 22, nx));
      parts.push('<text x="' + lx.toFixed(1) + '" y="' + (12 + (i % 2) * 11) + '" text-anchor="middle" font-family="' + mono + '" font-size="10" font-weight="700" fill="#B3382C">−' + c.dropShare.toFixed(1) + '%</text>');
      parts.push('<text x="' + lx.toFixed(1) + '" y="' + (VH - B + 13) + '" text-anchor="middle" font-family="' + mono + '" font-size="9" fill="#14212D">' + esc(c.date.slice(5)) + '</text>');
      parts.push('<text x="' + lx.toFixed(1) + '" y="' + (VH - B + 24) + '" text-anchor="middle" font-family="' + mono + '" font-size="8.5" fill="#66717C">' + (c.dday >= 0 ? 'D-' + c.dday : '지남') + '</text>');
    });
    var firstLx = future.length ? Math.min(VW - R - 26, Math.max(L + 22, xOf(addDays(future[0].date, 1)))) : null;
    var lastLx = future.length ? Math.min(VW - R - 26, Math.max(L + 22, xOf(addDays(future[future.length - 1].date, 1)))) : null;
    if (firstLx == null || firstLx > L + 34) parts.push('<text x="' + L + '" y="' + (VH - B + 24) + '" font-family="' + mono + '" font-size="8.5" fill="#66717C">오늘</text>');
    if (lastLx == null || (VW - R) - lastLx > 60) parts.push('<text x="' + (VW - R) + '" y="' + (VH - B + 24) + '" text-anchor="end" font-family="' + mono + '" font-size="8.5" fill="#66717C">' + esc(cl.exp.slice(5)) + ' 만료</text>');
    parts.push('</svg>');
    return parts.join('');
  }
  function i18nCompareData(exp) {
    var refDep = addDays(TODAY, 30), nights = 3;
    function col(lang, label, cadence, week, stateName, rows) {
      var out = [], known = 0, alive = 0;
      rows.forEach(function (r) {
        var ko = r.ko || null;
        var months = ko ? ruleMonths(ko) : null;
        var verdict = null;
        if (months != null) { verdict = evaluateCountry(ko, refDep, nights, exp, false).verdict; known++; if (verdict !== 'fail') alive++; }
        out.push({ rank: r.rank, name: r.name, ko: ko, score: Number(r.score), months: months, verdict: verdict });
      });
      return { lang: lang, label: label, cadence: cadence, week: week, state: stateName, rows: out, known: known, alive: alive, survival: known ? alive / known * 100 : 0 };
    }
    var koRows = rankedUniverse(10).map(function (r) {
      return { rank: r.rank, name: r.name, ko: DATA.countries[r.name] ? r.name : null, score: Number(r.score) };
    }).slice(0, 10);
    var cols = {};
    cols.ko = col('ko', '한국어 지수', '주간', curWeek() + '주', isLive() ? 'live' : 'snapshot', koRows);
    ['en', 'ja'].forEach(function (lang) {
      var s = i18nSource(lang);
      if (!s) return;
      cols[lang] = col(lang, s.label, s.cadence, s.week, s.state, s.rankings.slice(0, 10));
    });
    var enAll = i18nSource('en'), jaAll = i18nSource('ja');
    function rankIn(src, ko) {
      if (!src) return null;
      for (var i = 0; i < src.rankings.length; i++) if (src.rankings[i].ko === ko) return src.rankings[i].rank;
      return null;
    }
    var gaps = [];
    Object.keys(DATA.countries).forEach(function (name) {
      var ri = rankInfo(name);
      var ko = ri.rank, en = rankIn(enAll, name), ja = rankIn(jaAll, name);
      var present = [ko, en, ja].filter(function (v) { return v != null; });
      if (present.length < 2) return;
      gaps.push({ name: name, ko: ko, en: en, ja: ja, gap: Math.max.apply(null, present) - Math.min.apply(null, present) });
    });
    gaps.sort(function (a, b) { return b.gap - a.gap || ((a.ko || 999) - (b.ko || 999)); });
    var topNames = {}, exclusive = {};
    Object.keys(cols).forEach(function (l) { topNames[l] = cols[l].rows.map(function (r) { return r.ko || r.name; }); });
    Object.keys(cols).forEach(function (l) {
      var others = [];
      Object.keys(cols).forEach(function (l2) { if (l2 !== l) others = others.concat(topNames[l2]); });
      exclusive[l] = topNames[l].filter(function (x) { return others.indexOf(x) < 0; });
    });
    return { cols: cols, gap: gaps[0] || null, gaps: gaps, exclusive: exclusive };
  }
  function crossLiveLineHTML() {
    if (isLive()) {
      return '<p class="ci-live-line" data-cross-live><span class="api-tag">' + esc(apiLivePhrase()) + '</span> GenRank.com API v2 실시간 응답 기준 · 측정 주 ' + esc(api.weekLabel) + '주 (' + esc(koDate(api.weekStart)) + ' 에디션) · 생성 ' + esc(api.generatedLabel) + ' KST</p>';
    }
    if (api.state === 'error') return '<p class="ci-live-line is-fallback" data-cross-live><span class="api-tag is-snapshot">임시 스냅샷 표시 중 · 다시 시도</span> 실시간 API 연결 실패(' + esc(api.reason) + ') — 마지막 저장 스냅샷(' + esc(DATA.meta.editionWeek) + '주)으로 대체 계산했습니다.</p>';
    if (api.state === 'empty') return '<p class="ci-live-line is-fallback" data-cross-live><span class="api-tag is-snapshot">임시 스냅샷 표시 중 · 다시 시도</span> 실시간 API 빈 결과(' + esc(api.reason) + ') — 마지막 저장 스냅샷(' + esc(DATA.meta.editionWeek) + '주)으로 대체 계산했습니다.</p>';
    if (apiIsPending()) return '<p class="ci-live-line is-loading" data-cross-live><span class="api-tag is-loading">실시간 GenRank API 불러오는 중…</span> 응답이 도착하면 아래 4개 계산을 이번 주 API 응답으로 다시 그립니다.</p>';
    return '<p class="ci-live-line" data-cross-live>저장 스냅샷 모드 · API 프록시 미설정 — GenRank.com ' + esc(DATA.meta.editionWeek) + '주 기준입니다.</p>';
  }
  function crossHTML(exp) {
    var cat = DATA.meta.categoryUrl;
    var tiers = blindSpotData(), t10 = tiers[0];
    var ratioTxt = t10.ratio ? ' · ' + t10.ratio.toFixed(2) + '배' : '';
    var bsRows = tiers.map(function (t) {
      var cap = t.id === 'top10' ? '상위 10곳 · 규정 대조 ' + t.rows + '곳' : '상위 50곳 안 규정 대조 ' + t.rows + '개국';
      return '<div class="bs-row" data-tier="' + t.id + '">' +
        '<div class="bs-head"><span class="bs-tier">' + esc(cap) + '</span><span class="bs-cap">총점 ' + fmt1(t.total) + '점 · 착시율 +' + t.index.toFixed(1) + '%p</span></div>' +
        '<div class="bs-bar" role="img" aria-label="6개월 규정 ' + t.sixCount + '곳 점수 비중 ' + t.p6.toFixed(1) + '%, 0~3개월 ' + t.lowCount + '곳 ' + t.p03.toFixed(1) + '%">' +
          '<span class="bs-six" style="width:' + t.p6.toFixed(1) + '%"><b>6개월 규정 ' + t.sixCount + '곳</b><i>' + t.p6.toFixed(1) + '% · ' + fmt1(t.sixScore) + '점</i></span>' +
          '<span class="bs-low" style="width:' + t.p03.toFixed(1) + '%"><b>0~3개월 ' + t.lowCount + '곳</b><i>' + t.p03.toFixed(1) + '% · ' + fmt1(t.lowScore) + '점</i></span>' +
        '</div></div>';
    }).join('');
    var blind = '<article class="ci-card ci-blind" id="blindSpot" data-insight="blind-spot">' +
      '<p class="ci-kicker"><span class="ic-num">01</span> AI 추천 착시율 · BLIND-SPOT INDEX</p>' +
      '<h3 class="ci-title">AI가 꼽은 상위 ' + t10.rows + '곳 중 6개월 규정 ' + t10.sixCount + '곳이 AI 점수의 <mark>' + t10.p6.toFixed(1) + '%</mark>를 쥐고, 0~3개월 규정 ' + t10.lowCount + '곳은 ' + t10.p03.toFixed(1) + '%뿐입니다 — 착시율 <b>+' + t10.index.toFixed(1) + '%p</b>' + ratioTxt + '</h3>' +
      '<div class="bs-rows">' + bsRows + '</div>' +
      '<p class="ci-note">착시율(Blind-Spot Index) = 6개월 규정 나라의 AI 점수 비중 − 0~3개월 규정 나라의 점수 비중. 외교부 안내만으로는 알 수 없는, GenRank.com 점수 가중치로 계산한 비중입니다. <a href="' + esc(cat) + '" target="_blank" rel="noopener">GenRank.com 국가 카테고리 원문 ↗</a></p></article>';

    var pairs = altPairsData(3);
    var apItems = pairs.map(function (p, i) {
      var s = p.strict, a = p.alt;
      var diffTxt = p.diff < 0 ? '점수 +' + Math.abs(p.diff).toFixed(1) + '점 (대안이 높음)' : (p.diff > 0 ? '점수 −' + p.diff.toFixed(1) + '점 (대안이 낮음)' : '점수 동일');
      return '<li class="ap-item" data-strict="' + esc(s.name) + '" data-alt="' + esc(a.name) + '"><span class="ap-rank">' + (i + 1) + '</span><div class="ap-main">' +
        '<p class="ap-pair"><a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.name) + '</a> <small>#' + s.rank + ' · ' + fmt1(s.score) + '점 · ' + esc(s.ruleLabel) + '</small> <span class="ap-arrow" aria-hidden="true">→</span> <a href="' + esc(a.url) + '" target="_blank" rel="noopener">' + esc(a.name) + '</a> <small>#' + a.rank + ' · ' + fmt1(a.score) + '점 · ' + esc(a.ruleLabel) + '</small></p>' +
        '<p class="ap-delta"><b>문턱 −' + p.monthDrop + '개월</b> · ' + diffTxt + ' · 점수 차 ' + p.absDiff.toFixed(1) + '점</p></div></li>';
    }).join('');
    var altpairs = '<article class="ci-card ci-pairs" id="altPairs" data-insight="alt-pairs">' +
      '<p class="ci-kicker"><span class="ic-num">02</span> 점수 손실 최소 대안 쌍 · AI 효율 역전 TOP 3</p>' +
      '<ol class="ap-list">' + apItems + '</ol>' +
      '<p class="ci-note">AI 상위 50위 안 규정 대조 12개국에서, 여권 문턱이 3개월 이상 낮은 대안을 ‘점수 차이가 가장 작은 순’으로 고른 쌍입니다. <a href="' + esc(cat) + '" target="_blank" rel="noopener">GenRank.com 국가 카테고리 원문 ↗</a></p></article>';

    var cl = cliffData(exp);
    var clItems = cl.cliffs.map(function (c) {
      var dd = c.dday >= 0 ? 'D-' + c.dday : '이미 지남(D+' + Math.abs(c.dday) + ')';
      return '<li class="cl-item" data-cliff="' + c.months + '" data-date="' + c.date + '">' +
        '<span class="cl-date">' + c.date + '</span><span class="cl-dday">' + esc(dd) + '</span><b>' + esc(c.label) + '</b>' +
        '<span class="cl-drop">' + esc(c.items.slice(0, 4).join('·')) + (c.items.length > 4 ? ' 외' : '') + ' 탈락 — AI 점수 −' + c.dropShare.toFixed(1) + '%</span>' +
        '<em>남는 비중 ' + c.after.toFixed(1) + '%</em></li>';
    }).join('');
    var cliff = '<article class="ci-card ci-cliff" id="cliffCard" data-insight="cliff-timeline">' +
      '<p class="ci-kicker"><span class="ic-num">03</span> 내 여권 골든타임 절벽 타임라인</p>' +
      '<h3 class="ci-title">여권 ' + esc(exp) + ' 만료 기준 — 오늘(' + TODAY + ') 출국 기준 갈 수 있는 AI 추천 점수 비중은 <mark>' + cl.startShare.toFixed(1) + '%</mark>, 절벽마다 이렇게 떨어집니다</h3>' +
      '<div id="cliffTimeline" class="cliff-timeline">' + cliffSVG(cl) + '<ol class="cl-list">' + clItems + '</ol></div>' +
      '<p class="ci-note">출국일을 오늘부터 여권 만료일까지 하루씩 옮기며 3박 4일 기준으로 계산했습니다. x축 = 출국일, y축 = GenRank.com 상위 10곳 총점 중 그날 출국해 갈 수 있는 나라의 점수 비중. <a href="' + esc(cat) + '" target="_blank" rel="noopener">GenRank.com 국가 카테고리 원문 ↗</a></p></article>';

    var i18 = i18nCompareData(exp);
    var colsHtml = ['ko', 'en', 'ja'].map(function (lang) {
      var c = i18.cols[lang];
      if (!c) return '';
      var rows = c.rows.map(function (r) {
        var nm = r.ko && lang !== 'ko' ? esc(r.name) + ' <small>' + esc(r.ko) + '</small>' : esc(r.ko || r.name);
        var rule = '', verdict = '';
        if (r.months == null) rule = '<span class="ii-rule ii-none">규정 미수록</span>';
        else {
          var rc = r.months === 0 ? 'r0' : (r.months >= 6 ? 'r6' : 'r1');
          rule = '<span class="ii-rule ' + rc + '">' + r.months + '개월</span>';
          verdict = '<span class="ii-verdict v-' + r.verdict + '">' + verdictWord(r.verdict) + '</span>';
        }
        return '<li><span class="ii-rank">' + r.rank + '</span><span class="ii-name">' + nm + '</span>' + rule + verdict + '<span class="ii-score">' + Number(r.score).toFixed(1) + '</span></li>';
      }).join('');
      var srcTag = c.state === 'live' ? '실시간 API' : '스냅샷';
      return '<div class="i18n-col" data-lang="' + lang + '" data-state="' + c.state + '">' +
        '<div class="i18n-head"><b>' + esc(c.label) + '</b><small>' + esc(c.cadence) + ' · ' + esc(c.week) + ' · ' + srcTag + '</small></div>' +
        '<ol class="i18n-list">' + rows + '</ol>' +
        '<p class="i18n-surv">내 여권 생존율 <b>' + c.survival.toFixed(1) + '%</b> <small>규정 대조 ' + c.known + '곳 중 가능 ' + c.alive + '곳</small></p></div>';
    }).join('');
    var g = i18.gap, gapTxt = '';
    if (g) {
      var parts = [(g.ko ? '한국어 ' + g.ko + '위' : '한국어 미수록'), (g.en ? '영어(북미) ' + g.en + '위' : '영어(북미) 미수록'), (g.ja ? '일본어 ' + g.ja + '위' : '일본어 미수록')];
      gapTxt = '최대 온도차는 <mark>' + esc(g.name) + '</mark> — ' + parts.join(' · ') + ' (' + g.gap + '계단)';
    }
    var exclTxt = [['ko', '한국어'], ['en', '영어(북미)'], ['ja', '일본어']].map(function (x) { return x[1] + ' TOP 10에만: ' + ((i18.exclusive[x[0]] || []).slice(0, 5).join(', ') || '없음'); }).join(' · ');
    var i18nHtml = '<article class="ci-card ci-i18n" id="i18nCard" data-insight="i18n-gap">' +
      '<p class="ci-kicker"><span class="ic-num">04</span> 한국어 AI vs 영어(북미) AI vs 일본어 AI — TOP 10 온도차 × 내 여권 생존율</p>' +
      '<h3 class="ci-title">같은 ‘국가’ 카테고리인데 지수 언어가 바뀌면 순위가 뒤집힙니다 — ' + gapTxt + '</h3>' +
      '<div class="i18n-grid">' + colsHtml + '</div>' +
      '<p class="ci-note">' + esc(exclTxt) + '. 언어별 GenRank.com 지수는 같은 카테고리(categories/places-travel-countries)를 서로 다른 AI 답변 모집단으로 따로 측정합니다 — 실시간 API language=ko·en·ja 응답 기준(응답이 없으면 2026-12-27 09:39 KST 실측 스냅샷). <a href="' + esc(cat) + '" target="_blank" rel="noopener">GenRank.com 국가 카테고리 원문 ↗</a></p></article>';

    return crossLiveLineHTML() + blind + altpairs + cliff + i18nHtml;
  }
  function renderCrossInsights() {
    var root = $('#crossInsights');
    if (!root) return;
    var exp = lossExpValue();
    root.innerHTML = crossHTML(exp);
    var st = $('#crossStatus');
    if (st) {
      var en = i18nSource('en'), ja = i18nSource('ja');
      var i18nLive = (en && en.state === 'live') || (ja && ja.state === 'live');
      var head;
      if (isLive()) head = '<span class="api-tag">' + esc(apiLivePhrase()) + '</span> 실시간 API 응답 — GenRank.com API v2 · ' + esc(api.weekLabel) + '주 · ' + esc(api.total) + '개국 중 ' + esc(api.count) + '개국 수신 · ' + esc(api.generatedLabel) + ' KST 생성 기준 — 언어별 지수(en·ja)는 ' + (i18nLive ? '실시간 응답' : '실측 스냅샷') + ' 기준으로 계산했습니다.';
      else if (api.state === 'error') head = '<span class="api-tag is-snapshot">스냅샷 대체</span> 실시간 API 연결 실패(' + esc(api.reason) + ') — 임시 스냅샷 표시 중 · 저장 스냅샷(' + esc(DATA.meta.editionWeek) + '주 · ' + esc(DATA.meta.fetchedAt) + ' 확인) 기준으로 표시 중입니다.';
      else if (api.state === 'empty') head = '<span class="api-tag is-snapshot">빈 결과 · 스냅샷 대체</span> 실시간 API 빈 결과(' + esc(api.reason) + ') — 임시 스냅샷 표시 중 · 저장 스냅샷(' + esc(DATA.meta.editionWeek) + '주 · ' + esc(DATA.meta.fetchedAt) + ' 확인) 기준으로 표시 중입니다.';
      else if (apiIsPending()) head = '<span class="api-tag is-loading">실시간 GenRank API 불러오는 중…</span> 응답이 도착하면 교차 발견 4개 카드를 이번 주 API 응답으로 다시 계산합니다.';
      else head = '<span class="api-tag is-snapshot">저장 스냅샷</span> GenRank.com ' + esc(DATA.meta.editionWeek) + '주(' + esc(DATA.meta.fetchedAt) + ' 확인) 기준입니다.';
      st.innerHTML = head;
    }
  }

  /* ---------------- 내 여권 저장 · D-day 상태판 · 최근 검산 기록 ---------------- */
  function ddayHTML(saved) {
    var exp = saved.exp;
    var label = saved.label || '내 여권';
    var daysLeft = diffDays(exp, TODAY);
    var last6 = addMonthsClamped(exp, -6);
    var last3 = addMonthsClamped(exp, -3);
    var last1 = addMonthsClamped(exp, -1);
    var d6 = diffDays(last6, TODAY);
    var d3 = diffDays(last3, TODAY);
    var d1 = diffDays(last1, TODAY);
    var tier, tierCls, hint;
    if (daysLeft < 0) { tier = '만료됨'; tierCls = 'danger'; hint = '여권이 이미 만료됐어요. 재발급 후 검산하세요.'; }
    else if (d6 < 0) { tier = '재발급 필요'; tierCls = 'danger'; hint = '6개월 기준 나라(동남아·대만 등)의 입국 마지노선이 이미 지났어요. 일본(0개월)·몰디브(1개월)·셰겐(3개월) 기준은 아직 가능할 수 있어요.'; }
    else if (d6 <= 60) { tier = '6개월 주의'; tierCls = 'warn'; hint = '6개월 기준 입국 마지노선까지 D-' + d6 + '일. 항공권을 끊기 전에 재발급 일정을 잡으세요.'; }
    else { tier = '정상'; tierCls = 'ok'; hint = '6개월 기준 입국 마지노선까지 D-' + d6 + '일 여유가 있어요.'; }
    function dlabel(d) { return d >= 0 ? 'D-' + d : 'D+' + Math.abs(d); }
    var big = daysLeft >= 0 ? 'D-' + daysLeft : 'D+' + Math.abs(daysLeft);
    var summary = '내 여권 만료까지 ' + big + ' · 동남아 6개월 기준 입국 마지노선 ' + last6;
    return '' +
      '<div class="dd-head"><p class="dd-eyebrow">내 여권 D-day 상태판 · 이 브라우저에만 저장</p>' +
      '<h3 class="dd-title">' + esc(label) + ' <span class="dd-tier tier-' + tierCls + '" data-tier="' + tierCls + '">' + tier + '</span></h3></div>' +
      '<p class="dd-summary" id="ddaySummary">' + esc(summary) + '</p>' +
      '<p class="dd-big">만료까지 <strong>' + big + '</strong> <small>' + esc(exp) + ' 만료</small></p>' +
      '<dl class="dd-rows">' +
        '<div><dt>동남아·대만 등 6개월 기준</dt><dd>' + last6 + ' <small>입국 마지노선 · ' + dlabel(d6) + '</small></dd></div>' +
        '<div><dt>셰겐(이탈리아·스페인) 3개월</dt><dd>' + last3 + ' <small>출국 마지노선 · ' + dlabel(d3) + '</small></dd></div>' +
        '<div><dt>몰디브 1개월</dt><dd>' + last1 + ' <small>입국 마지노선 · ' + dlabel(d1) + '</small></dd></div>' +
        '<div><dt>일본 · 0개월(제한 없음)</dt><dd>' + exp + ' <small>귀국일까지 유효</small></dd></div>' +
      '</dl>' +
      '<p class="dd-hint">' + esc(hint) + '</p>' +
      '<div class="dd-actions">' +
        '<button type="button" class="btn btn-outline btn-sm" id="ddayIcs1">6개월 마지노선 30일 전 알림 .ics</button>' +
        '<button type="button" class="btn btn-outline btn-sm" id="ddayIcs2">재발급 권장일 알림 .ics</button>' +
      '</div>';
  }
  function historyHTML(history) {
    var rows = history.map(function (h, i) {
      var when = formatShortKst(h.ts);
      var summary = h.label + ' · ' + h.dep + ' 출국 · ' + h.nights + '박 · 여권 ' + h.exp + ' 만료 → 가능 ' + h.pass + '/' + h.n;
      return '<li class="hist-item">' +
        '<div class="hist-main"><span class="hist-when">' + esc(when) + '</span>' +
        '<span class="hist-body">' + esc(summary) + '</span></div>' +
        '<button type="button" class="hist-load" data-history-index="' + i + '">다시 보기</button></li>';
    }).join('');
    var cmp = '';
    if (history.length >= 2) {
      var cur = history[0], prev = history[1];
      var d = cur.pass - prev.pass;
      var cmpTxt = d === 0 ? '변화 없음' : (d > 0 ? '▲' + d + '곳' : '▼' + Math.abs(d) + '곳');
      cmp = '<p class="hist-compare" id="histCompare">지난 검산 대비: 가능 ' + prev.pass + '곳 → ' + cur.pass + '곳 (' + cmpTxt + ')</p>';
    }
    return '<h3 class="hist-title">최근 검산 기록 <small>최대 3건 · 이 브라우저에만 저장</small></h3>' +
      '<ol class="hist-list" id="histList">' + rows + '</ol>' + cmp;
  }
  function renderMyPassport() {
    var saved = readSavedPassport();
    var history = readHistory();
    var nick = $('#passNick'), pexp = $('#passExp'), saveBtn = $('#savePassportBtn'), clearBtn = $('#clearPassportBtn');
    if (nick && doc.activeElement !== nick) nick.value = saved ? saved.label : '';
    if (pexp && doc.activeElement !== pexp) pexp.value = saved ? saved.exp : '';
    if (clearBtn) clearBtn.hidden = !saved;
    if (saveBtn) saveBtn.textContent = saved ? '여권 정보 수정 저장' : '내 여권 저장';
    var dd = $('#ddayPanel');
    if (dd) {
      if (saved) { dd.hidden = false; dd.innerHTML = ddayHTML(saved); }
      else { dd.hidden = true; dd.innerHTML = ''; }
    }
    var hp = $('#historyPanel');
    if (hp) {
      if (history.length) { hp.hidden = false; hp.innerHTML = historyHTML(history); }
      else { hp.hidden = true; hp.innerHTML = ''; }
    }
  }
  function recordHistory(res) {
    var inp = res.input;
    var rec = {
      ts: Date.now(), kind: res.kind, purposeId: state.purpose, countryId: inp.countryId || '',
      label: res.kind === 'direct' ? res.evals[0].name : res.purpose.label,
      dep: inp.dep, nights: inp.nights, exp: inp.exp, overnight: !!inp.overnight,
      pass: res.passCount, caution: res.cautionCount, fail: res.failCount, n: res.n,
      headline: headlineText(res)
    };
    var list = readHistory().filter(function (h) {
      return !(h.dep === rec.dep && h.exp === rec.exp && Number(h.nights) === Number(rec.nights) &&
          h.purposeId === rec.purposeId && (h.countryId || '') === rec.countryId && !!h.overnight === rec.overnight);
    });
    list.unshift(rec);
    list = list.slice(0, 3);
    lsSet(KEY_HISTORY, JSON.stringify(list));
  }

  /* ---------------- form / state ---------------- */
  var state = {
    purpose: 'all', countryId: '', lastResult: null, lastChartDraw: null, activeSample: '', lossExp: ''
  };
  var els = {};
  function cacheEls() {
    ['checkForm', 'purposeChips', 'purposeLink', 'purposeWeek', 'dep', 'nights', 'exp', 'overnight',
     'countryPick', 'formError', 'runBtn', 'resetBtn', 'result', 'samplesWrap',
     'myPassport', 'passNick', 'passExp', 'savePassportBtn', 'clearPassportBtn', 'passportSaveStatus',
     'ddayPanel', 'historyPanel', 'apiStatus'].forEach(function (id) {
      els[id] = doc.getElementById(id) || $('.' + id);
    });
  }
  function setPurpose(id, opts) {
    var p = purposeById(id);
    if (!p) id = 'all';
    state.purpose = id;
    $$('.chip', els.purposeChips).forEach(function (btn) {
      var on = btn.getAttribute('data-purpose') === id;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    if (p && p.kind === 'question') {
      els.purposeLink.href = p.qUrl;
      els.purposeLink.textContent = '“' + p.question + '”';
      els.purposeWeek.textContent = '· ' + (p.week || DATA.meta.editionWeek) + '주';
    } else {
      els.purposeLink.href = DATA.meta.categoryUrl;
      els.purposeLink.textContent = 'GenRank.com 국가 카테고리 종합 순위';
      els.purposeWeek.textContent = '· ' + curWeek() + '주';
    }
    if (!opts || opts.clearCountry !== false) {
      state.countryId = '';
      if (els.countryPick) els.countryPick.value = '';
    }
  }
  function showError(msg, focusEl) {
    els.formError.textContent = msg;
    els.formError.hidden = false;
    if (focusEl && focusEl.focus) { try { focusEl.focus(); } catch (e) {} }
  }
  function clearError() { els.formError.hidden = true; els.formError.textContent = ''; }

  function readForm() {
    var dep = toISO(els.dep.value);
    var exp = toISO(els.exp.value);
    var nights = parseInt(els.nights.value, 10);
    if (isNaN(nights) || nights < 1 || nights > 30) nights = 3;
    return {
      dep: dep, exp: exp, nights: nights,
      overnight: !!els.overnight.checked,
      countryId: state.countryId || '',
      purposeId: state.purpose
    };
  }
  function validate(inp) {
    if (!inp.dep) return { msg: '출국일을 넣어 주세요.', el: els.dep };
    if (!inp.exp) return { msg: '여권 만료일을 넣어 주세요.', el: els.exp };
    if (!inp.countryId && !purposeById(inp.purposeId)) return { msg: '여행 목적을 골라 주세요.', el: null };
    return null;
  }
  function syncURL(inp) {
    try {
      if (!window.history || !window.history.replaceState) return;
      if (location.protocol === 'file:') return;
      var q = new URLSearchParams();
      if (inp.countryId) q.set('country', inp.countryId); else q.set('purpose', state.purpose);
      q.set('dep', inp.dep); q.set('nights', String(inp.nights)); q.set('exp', inp.exp);
      if (inp.overnight) q.set('overnight', '1');
      q.set('run', '1');
      history.replaceState(null, '', location.pathname + '?' + q.toString() + '#checker');
    } catch (e) {}
  }
  function saveLast(inp) {
    lsSet(KEY_LAST, JSON.stringify(inp));
  }
  function addLastSample() {
    var raw = lsGet(KEY_LAST);
    if (!raw) return;
    var inp;
    try { inp = JSON.parse(raw); } catch (e) { return; }
    if (!inp || !toISO(inp.dep) || !toISO(inp.exp)) return;
    var wrap = $('#samplesWrap') || els.samplesWrap;
    if (!wrap) return;
    if ($('.sample-last', wrap)) return;
    var b = doc.createElement('button');
    b.type = 'button'; b.className = 'sample sample-last'; b.setAttribute('data-last', '1');
    b.innerHTML = '<span class="sample-dot" aria-hidden="true"></span>지난 검산 · ' + esc(inp.dep) + ' 출국';
    b.addEventListener('click', function () {
      setPurpose(inp.purposeId || 'all', { clearCountry: !inp.countryId });
      if (inp.countryId) {
        state.countryId = inp.countryId;
        els.countryPick.value = inp.countryId;
      }
      els.dep.value = inp.dep; els.nights.value = String(inp.nights || 3); els.exp.value = inp.exp; els.overnight.checked = !!inp.overnight;
      run({ noScroll: false });
    });
    wrap.appendChild(b);
  }

  function run(opts) {
    var inp = readForm();
    var err = validate(inp);
    if (err) { showError(err.msg, err.el); if (els.result) els.result.hidden = true; state.lastResult = null; return null; }
    clearError();
    var res = computeResult(inp);
    if (!res) { showError('검산할 나라를 찾지 못했어요. 목적을 다시 골라 주세요.', null); return null; }
    state.lastResult = res;
    renderResult(res, opts);
    syncURL(inp);
    saveLast(inp);
    recordHistory(res);
    renderMyPassport();
    return res;
  }

  function applyPurposeJump(id) {
    setPurpose(id);
    if (state.lastResult) {
      var inp = readForm();
      if (inp.dep && inp.exp) { run({ noScroll: false }); return; }
    }
    var target = $('#checker');
    if (target) { try { target.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) {} }
    try { els.dep.focus({ preventScroll: true }); } catch (e) {}
  }

  function fillSample(s) {
    setPurpose(s.purpose);
    els.dep.value = s.departure;
    els.nights.value = String(s.nights);
    els.exp.value = s.expiry;
    els.overnight.checked = !!s.overnight;
    state.activeSample = s.id;
    $$('.sample[data-sample]').forEach(function (b) { b.classList.toggle('is-active', b.getAttribute('data-sample') === s.id); });
  }

  function jumpToCountry(id) {
    var c = countryById(id);
    if (!c) return;
    setPurpose('all', { clearCountry: false });
    state.countryId = c.id;
    if (els.countryPick) els.countryPick.value = c.id;
    state.activeSample = '';
    $$('.sample[data-sample]').forEach(function (b) { b.classList.remove('is-active'); });
    run({ noScroll: false });
  }

  function setCopyStatus(msg) {
    var status = $('#copyStatus');
    if (status) status.textContent = msg;
  }

  function handleResultClick(e) {
    var res = state.lastResult;
    if (!res) return;
    var t = e.target.closest ? e.target.closest('button, a') : null;
    if (!t) return;
    if (t.id === 'copyBtn' || t.hasAttribute('data-card-copy')) {
      copyText(buildSummaryText(res)).then(function (ok) {
        setCopyStatus(ok ? '요약을 복사했어요.' : '복사가 막혔어요 — 검산표 .txt를 내려받아 주세요.');
      });
      return;
    }
    if (t.id === 'txtBtn' || t.hasAttribute('data-card-txt')) {
      downloadFile('여권검산_' + res.input.dep + '.txt', buildSummaryText(res) + '\n', 'text/plain;charset=utf-8');
      setCopyStatus('검산표 .txt를 내려받았어요.');
      return;
    }
    if (t.id === 'shareBtn') {
      var shareUrl = location.href;
      copyText(shareUrl).then(function (ok) {
        setCopyStatus(ok ? '공유 링크를 복사했어요. 이 주소를 열면 같은 조건으로 바로 검산됩니다.' : '복사가 막혔어요 — 주소창의 링크를 복사해 주세요.');
      });
      return;
    }
    if (t.id === 'icsBtn') {
      downloadFile('여권검산_일정_' + res.input.dep + '.ics', buildICS(res), 'text/calendar;charset=utf-8');
      setCopyStatus('캘린더 파일(.ics)을 내려받았어요.');
      return;
    }
    if (t.hasAttribute('data-card-ics')) {
      var name = t.getAttribute('data-card-ics');
      var ev = null;
      for (var i = 0; i < res.evals.length; i++) if (res.evals[i].name === name) ev = res.evals[i];
      if (!ev) return;
      downloadFile('여권검산_재발급알림_' + name + '_' + res.input.dep + '.ics', buildRenewalICS(res, ev), 'text/calendar;charset=utf-8');
      setCopyStatus(name + ' 재발급 알림 .ics를 내려받았어요.');
      return;
    }
    if (t.id === 'receiptPngBtn') {
      var cv = $('#receiptCanvas');
      if (!cv) return;
      var done = function (blob) {
        if (!blob) { setReceiptStatus('PNG 생성에 실패했어요 — 새로고침 후 다시 시도해 주세요.'); return; }
        var url = URL.createObjectURL(blob);
        var a = doc.createElement('a'); a.href = url; a.download = '여권검산_탑승권_' + res.input.dep + '.png'; a.style.display = 'none';
        doc.body.appendChild(a); a.click();
        setTimeout(function () { try { a.remove(); URL.revokeObjectURL(url); } catch (e) {} }, 1500);
        setReceiptStatus('여권 생존 탑승권 PNG(1080×1350)를 내려받았어요.');
      };
      if (cv.toBlob) cv.toBlob(done, 'image/png'); else done(null);
      return;
    }
    if (t.id === 'receiptShareBtn') {
      copyText(location.href).then(function (ok) {
        setReceiptStatus(ok ? '공유 링크를 복사했어요. 이 주소를 열면 같은 조건으로 바로 검산됩니다.' : '복사가 막혔어요 — 주소창의 링크를 복사해 주세요.');
      });
      return;
    }
    if (t.hasAttribute('data-jump-country')) {
      jumpToCountry(t.getAttribute('data-jump-country'));
      return;
    }
    if (t.hasAttribute('data-checklist-toggle')) {
      var cname = t.getAttribute('data-checklist-toggle');
      var panel = null;
      $$('.checklist', $('#result')).forEach(function (p) { if (p.getAttribute('data-checklist') === cname) panel = p; });
      if (!panel) return;
      var open = panel.hidden;
      panel.hidden = !open;
      t.setAttribute('aria-expanded', open ? 'true' : 'false');
      return;
    }
  }
  function handleResultChange(e) {
    var cb = e.target;
    if (!cb || !cb.hasAttribute || !cb.hasAttribute('data-cl-item')) return;
    var name = cb.getAttribute('data-cl-country');
    var idx = parseInt(cb.getAttribute('data-cl-item'), 10);
    var all = readChecklist();
    if (!Array.isArray(all[name])) all[name] = [];
    all[name][idx] = cb.checked;
    lsSet(KEY_CHECKLIST, JSON.stringify(all));
    var counter = null;
    $$('[data-cl-count]', $('#result')).forEach(function (c) { if (c.getAttribute('data-cl-count') === name) counter = c; });
    if (counter) counter.textContent = checklistCount(name) + '/' + CHECKLIST_ITEMS.length;
  }

  function handleMyPassportClick(e) {
    var t = e.target.closest ? e.target.closest('button') : null;
    if (!t) return;
    var status = $('#passportSaveStatus');
    if (t.id === 'savePassportBtn') {
      var exp = toISO(els.passExp ? els.passExp.value : '');
      var label = (els.passNick && els.passNick.value ? els.passNick.value.trim() : '').slice(0, 20);
      if (!exp) {
        if (status) status.textContent = '여권 만료일을 먼저 넣어 주세요.';
        if (els.passExp) { try { els.passExp.focus(); } catch (e2) {} }
        return;
      }
      var saved = { exp: exp, label: label || '내 여권', savedAt: new Date().toISOString() };
      lsSet(KEY_PASSPORT, JSON.stringify(saved));
      if (els.exp) els.exp.value = exp; // 검산기의 만료일도 함께 채워 둔다
      if (status) status.textContent = '이 브라우저에만 저장했어요. 서버로 보내지 않습니다.';
      state.lossExp = '';
      renderMyPassport();
      renderParadox();
      return;
    }
    if (t.id === 'clearPassportBtn') {
      lsDel(KEY_PASSPORT);
      if (status) status.textContent = '저장한 여권 정보를 지웠어요.';
      state.lossExp = '';
      renderMyPassport();
      renderParadox();
      return;
    }
    var saved2 = readSavedPassport();
    if (!saved2) return;
    if (t.id === 'ddayIcs1') {
      downloadFile('여권검산_내여권_6개월마지노선_' + saved2.exp + '.ics', buildDdayICS(saved2, 'margin30'), 'text/calendar;charset=utf-8');
      if (status) status.textContent = '6개월 마지노선 30일 전 알림 .ics를 내려받았어요.';
      return;
    }
    if (t.id === 'ddayIcs2') {
      downloadFile('여권검산_내여권_재발급권장일_' + saved2.exp + '.ics', buildDdayICS(saved2, 'renew'), 'text/calendar;charset=utf-8');
      if (status) status.textContent = '재발급 권장일 알림 .ics를 내려받았어요.';
      return;
    }
    if (t.classList.contains('hist-load')) {
      var idx = parseInt(t.getAttribute('data-history-index'), 10);
      var rec = readHistory()[idx];
      if (!rec) return;
      setPurpose(rec.purposeId || 'all', { clearCountry: !rec.countryId });
      if (rec.countryId) {
        state.countryId = rec.countryId;
        if (els.countryPick) els.countryPick.value = rec.countryId;
      } else {
        state.countryId = '';
        if (els.countryPick) els.countryPick.value = '';
      }
      els.dep.value = rec.dep; els.nights.value = String(rec.nights); els.exp.value = rec.exp; els.overnight.checked = !!rec.overnight;
      run({ noScroll: false });
      return;
    }
  }
  function handleApiBarClick(e) {
    var t = e.target.closest ? e.target.closest('button') : null;
    if (!t) return;
    if (t.id === 'apiReloadBtn' || t.id === 'apiRetryBtn') retryApiFetch();
  }

  function initEvents() {
    els.purposeChips.addEventListener('click', function (e) {
      var btn = e.target.closest ? e.target.closest('.chip') : null;
      if (!btn) return;
      setPurpose(btn.getAttribute('data-purpose'));
      state.activeSample = '';
      $$('.sample[data-sample]').forEach(function (b) { b.classList.remove('is-active'); });
      if (state.lastResult) {
        var inp = readForm();
        if (inp.dep && inp.exp) run({ noScroll: false });
      }
    });
    els.countryPick.addEventListener('change', function () {
      state.countryId = els.countryPick.value || '';
      state.activeSample = '';
      $$('.sample[data-sample]').forEach(function (b) { b.classList.remove('is-active'); });
      if (state.lastResult) {
        var inp = readForm();
        if (inp.dep && inp.exp) run({ noScroll: false });
      }
    });
    els.checkForm.addEventListener('submit', function (e) {
      e.preventDefault();
      state.activeSample = '';
      $$('.sample[data-sample]').forEach(function (b) { b.classList.remove('is-active'); });
      run({ noScroll: false });
    });
    els.resetBtn.addEventListener('click', function () {
      els.checkForm.reset();
      els.nights.value = '3';
      state.countryId = '';
      state.lastResult = null;
      state.activeSample = '';
      setPurpose('all');
      clearError();
      els.result.hidden = true; els.result.innerHTML = '';
      $$('.sample[data-sample]').forEach(function (b) { b.classList.remove('is-active'); });
      try { if (location.protocol !== 'file:' && window.history && history.replaceState) history.replaceState(null, '', location.pathname); } catch (e) {}
      try { els.dep.focus(); } catch (e) {}
    });
    $$('.sample[data-sample]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var id = btn.getAttribute('data-sample');
        var s = null;
        DATA.samples.forEach(function (x) { if (x.id === id) s = x; });
        if (!s) return;
        fillSample(s);
        run({ noScroll: false });
      });
    });
    $$('[data-purpose-jump]').forEach(function (btn) {
      btn.addEventListener('click', function () { applyPurposeJump(btn.getAttribute('data-purpose-jump')); });
    });
    if (els.result) {
      els.result.addEventListener('click', handleResultClick);
      els.result.addEventListener('change', handleResultChange);
    }
    if (els.myPassport) els.myPassport.addEventListener('click', handleMyPassportClick);
    if (els.apiStatus) els.apiStatus.addEventListener('click', handleApiBarClick);
    var pdx = $('#paradox');
    if (pdx) {
      pdx.addEventListener('input', function (e) {
        if (!e.target || e.target.id !== 'lossExp') return;
        var v = toISO(e.target.value);
        if (!v) return;
        state.lossExp = v;
        var box = $('#lossResult');
        if (box) box.innerHTML = lossResultHTML(v);
        try { renderCrossInsights(); } catch (e2) {}
      });
      pdx.addEventListener('click', function (e) {
        var b = e.target.closest ? e.target.closest('[data-loss-quick]') : null;
        if (!b) return;
        var days = parseInt(b.getAttribute('data-loss-quick'), 10) || 0;
        var v = addDays(TODAY, days);
        state.lossExp = v;
        var inp = $('#lossExp'); if (inp) inp.value = v;
        var box = $('#lossResult'); if (box) box.innerHTML = lossResultHTML(v);
        try { renderCrossInsights(); } catch (e2) {}
      });
    }
    var resizeTimer = null;
    window.addEventListener('resize', function () {
      if (!state.lastResult || !state.lastChartDraw) return;
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(function () { try { state.lastChartDraw(); } catch (e) {} }, 120);
    });
  }

  function applyQuery() {
    var q;
    try { q = new URLSearchParams(location.search); } catch (e) { return false; }
    var purpose = q.get('purpose');
    var country = q.get('country');
    var dep = toISO(q.get('dep'));
    var exp = toISO(q.get('exp'));
    var nights = parseInt(q.get('nights') || '', 10);
    var overnight = q.get('overnight') === '1';
    var changed = false;
    if (purpose && purposeById(purpose)) { setPurpose(purpose, { clearCountry: false }); changed = true; }
    if (country) {
      var c = countryById(country);
      if (c) { state.countryId = c.id; els.countryPick.value = c.id; changed = true; }
    }
    if (dep) { els.dep.value = dep; changed = true; }
    if (exp) { els.exp.value = exp; changed = true; }
    if (!isNaN(nights) && nights >= 1 && nights <= 14) { els.nights.value = String(nights); changed = true; }
    if (overnight) { els.overnight.checked = true; changed = true; }
    if (dep && exp) {
      run({ noScroll: true });
      return true;
    }
    return false;
  }

  /* ---------------- v5: 기본 샘플 결과 (정적 HTML과 같은 '3월 도쿄 · 첫 해외') ---------------- */
  function isStaticPreview() {
    try { return new URLSearchParams(location.search).get('static') === '1'; } catch (e) { return false; }
  }
  function sampleById(id) {
    for (var i = 0; i < DATA.samples.length; i++) if (DATA.samples[i].id === id) return DATA.samples[i];
    return DATA.samples[0] || null;
  }
  // 첫 방문(또는 기본 상태)에 보여 주는 기본 예시 결과 — '인기 전체'(GenRank.com 국가 카테고리 실시간 순위 TOP 5) × 3월 도쿄 샘플 날짜.
  // 정적 HTML에도 같은 결과가 들어 있다(scripts/capture_static_result.py) — JS 실행 전·정적 크롤러도 다음 행동 버튼·링크를 본다.
  // 핵심 결과(검산할 나라·순위·점수)가 전부 API 응답에서 나오므로, 이 예시는 실시간 API 응답 기반을 바로 보여 준다.
  // 여기서는 최근 검산 기록·URL은 건드리지 않고 화면만 채운다.
  function applyDefaultSample() {
    var s = sampleById('tokyo');
    if (!s) return null;
    setPurpose('all');
    if (els.dep) els.dep.value = s.departure;
    if (els.nights) els.nights.value = String(s.nights);
    if (els.exp) els.exp.value = s.expiry;
    if (els.overnight) els.overnight.checked = !!s.overnight;
    state.activeSample = '';
    $$('.sample[data-sample]').forEach(function (b) { b.classList.remove('is-active'); });
    var saved = readSavedPassport();
    if (saved && els.exp) els.exp.value = saved.exp;   // 저장한 여권이 있으면 그 만료일로 검산
    var inp = readForm();
    var res = computeResult(inp);
    if (!res) return null;
    state.lastResult = res;
    renderResult(res, { noScroll: true });
    return res;
  }

  /* ---------------- subpage: live badge + country category rank/score refresh ---------------- */
  function subpageLiveRefresh() {
    var url = genrankUrl();
    if (!url) return;
    fetch(url, { headers: { Accept: 'application/json' }, cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (json) {
        if (!applyLiveRankings(json)) return;
        setBadge('live', '실시간 API · ' + api.weekLabel + '주', 'GenRank.com API v2에서 방금 받은 순위');
        $$('[data-cat-rank-score]').forEach(function (el) {
          var name = el.getAttribute('data-cat-rank-score');
          if (!api.byName[name]) return;
          var r = api.byName[name];
          el.textContent = '#' + r.rank + ' · ' + Number(r.score).toFixed(1);
        });
        $$('[data-cat-eyebrow]').forEach(function (el) {
          var name = el.getAttribute('data-cat-eyebrow');
          if (!api.byName[name]) return;
          var r = api.byName[name];
          el.textContent = 'GenRank.com ' + api.weekLabel + '주 국가 순위 ' + r.rank + '위 · 점수 ' + Number(r.score).toFixed(1) + ' (실시간 API)';
        });
        $$('[data-week-label]').forEach(function (el) { el.textContent = api.weekLabel; });
      })
      .catch(function () {
        setBadge('error', '스냅샷 ' + DATA.meta.editionWeek + ' · API 실패', '실시간 API 연결 실패 — 저장 스냅샷으로 표시 중');
      });
  }

  /* ---------------- boot ---------------- */
  function init() {
    cacheEls();
    if (!els.checkForm) { subpageLiveRefresh(); return; }
    var samples = $$('.sample[data-sample]');
    if (samples.length) {
      var wrap = doc.createElement('span');
      wrap.id = 'samplesWrap';
      wrap.style.display = 'contents';
      samples[0].parentNode.insertBefore(wrap, samples[0]);
      samples.forEach(function (b) { wrap.appendChild(b); });
      els.samplesWrap = wrap;
    }
    initEvents();
    setPurpose('all');
    addLastSample();
    // 저장한 여권이 있으면 반환 방문자: 만료일을 검산기에 미리 채우고 D-day 상태판을 바로 보여 준다.
    var saved = readSavedPassport();
    if (saved && els.exp) els.exp.value = saved.exp;
    renderMyPassport();
    renderParadox();
    var ranFromQuery = applyQuery();
    if (!ranFromQuery) applyDefaultSample();   // v5: 기본 샘플 결과를 첫 화면에 바로 표시
    if (!isStaticPreview()) fetchLiveApi();    // ?static=1: 정적 기본 결과 캡처용(API 호출 없음)
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

  // expose for tests/diagnostics only (no secrets)
  window.__PASSPORT_CHECK__ = {
    evaluate: evaluateCountry, compute: computeResult, DATA: DATA,
    today: function () { return TODAY; },
    state: state,
    api: api,
    apiState: function () { return api.state; },
    apiConfig: function () { return { slowMs: API_SLOW_MS, timeoutMs: API_TIMEOUT_MS }; },
    defaultSample: applyDefaultSample,
    paradox: paradoxData,
    loss: lossData,
    lossExpValue: lossExpValue,
    fetchLive: fetchLiveApi,
    cross: function (exp) { var e = exp || lossExpValue(); return { exp: e, blind: blindSpotData(), pairs: altPairsData(3), cliff: cliffData(e), i18n: i18nCompareData(e) }; },
    receipt: function (r) { return receiptData(r || state.lastResult); },
    receiptCanvas: function () { return $('#receiptCanvas'); },
    i18n: function () { return { en: i18nSource('en'), ja: i18nSource('ja'), api: i18nApi }; }
  };
})();
