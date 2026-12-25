/* 여권검산 — client-side rule engine, chart, copy/download (no external libraries) */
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
  function minISO(a, b) { return parseISO(a).getTime() <= parseISO(b).getTime() ? a : b; }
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
  function koWeekday(s) {
    try { return new Intl.DateTimeFormat('ko-KR', { timeZone: 'UTC', weekday: 'short' }).format(parseISO(s)); }
    catch (e) { return ''; }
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
  function nameOfCountry(c) { return c.name || c.id; }
  function categoryEntryByName(name) {
    for (var i = 0; i < DATA.categoryTop.length; i++) if (DATA.categoryTop[i].name === name) return DATA.categoryTop[i];
    return null;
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
      items = [{
        name: dc.name, rank: dc.categoryRank, score: dc.categoryScore,
        mention: '국가 카테고리 ' + dc.categoryRank + '위',
        prevRank: dc.prevRank == null ? null : dc.prevRank,
        entityUrl: dc.entityUrl
      }];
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

  /* ---------------- copy builders ---------------- */
  function verdictWord(v) { return v === 'pass' ? '가능' : v === 'caution' ? '주의' : '불가'; }
  function marginText(ev) {
    if (ev.margin < 0) return Math.abs(ev.margin) + '일 부족';
    return '+' + ev.margin + '일 여유';
  }

  function ruleSentence(ev) {
    var c = ev.c;
    if (c.ruleType === 'no_fixed') return '잔여기간 제한 없음 (귀국일 ' + ev.ret + '까지 유효)';
    if (c.ruleType === 'from_departure') return '셰겐 출국일 기준 ' + c.months + '개월 (' + ev.requiredUntil + '까지 유효)';
    return '입국일 기준 ' + c.months + '개월 (' + ev.requiredUntil + '까지 유효)';
  }

  function buildSummaryText(res) {
    var inp = res.input;
    var lines = [];
    lines.push('여권검산 결과 (GenRank.com ' + DATA.meta.editionWeek + '주 · ' + DATA.meta.editionDateKo + ' 에디션)');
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
      lines.push('   근거: ' + (res.kind === 'question' || res.kind === 'category' ? (res.purpose.qUrl || DATA.meta.categoryUrl) : DATA.meta.categoryUrl) + ' / ' + ev.c.sources[0].url);
    });
    lines.push('');
    lines.push('출처: GenRank.com (' + DATA.meta.categoryUrl + ') · 외교부 해외안전여행·각국 공관 안내 ' + DATA.meta.fetchedAt + ' 확인');
    lines.push('참고용 검산입니다. 최종 입국 가능 여부는 항공사와 현지 출입국 심사관이 결정합니다.');
    return lines.join('\n');
  }

  function icsEscape(s) {
    return String(s).replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\r?\n/g, '\\n');
  }
  function icsDate(iso) { return iso.replace(/-/g, ''); }
  function buildICS(res) {
    var inp = res.input;
    var stamp = TODAY.replace(/-/g, '') + 'T000000Z';
    var ev = [];
    function vevent(uid, startISO, summary, desc) {
      var end = addDays(startISO, 1);
      ev.push('BEGIN:VEVENT');
      ev.push('UID:' + uid + '@passport-check');
      ev.push('DTSTAMP:' + stamp);
      ev.push('DTSTART;VALUE=DATE:' + icsDate(startISO));
      ev.push('DTEND;VALUE=DATE:' + icsDate(end));
      ev.push('SUMMARY:' + icsEscape(summary));
      ev.push('DESCRIPTION:' + icsEscape(desc));
      ev.push('END:VEVENT');
    }
    vevent('expiry-' + icsDate(inp.exp), inp.exp, '여권 만료일 — 여권검산', '여권 만료일입니다. 출국 전 재발급을 확인하세요. 출처: GenRank.com ' + DATA.meta.editionWeek + '주 / 외교부·공관 안내 ' + DATA.meta.fetchedAt + ' 확인');
    vevent('departure-' + icsDate(inp.dep), inp.dep, '출국일 — 여권검산 (' + (res.purpose ? res.purpose.label : res.evals[0].name) + ')', '여권검산 결과: ' + (res.n === 1 ? verdictWord(res.evals[0].verdict) : res.n + '곳 중 ' + res.passCount + '곳 가능') + '. 출처: GenRank.com ' + DATA.meta.editionWeek + '주');
    if (res.passCount < res.n) {
      var applyBy = addDays(inp.dep, -14);
      if (diffDays(applyBy, TODAY) >= 0) {
        vevent('renew-' + icsDate(applyBy), applyBy, '여권 재발급 신청 늦은 날 — 여권검산', '여권 재발급은 근무일 기준 통상 8일(국내) 걸립니다. 출국 14일 전에는 신청하세요. 정부24 여권 재발급 온라인 신청.');
      }
    }
    return ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//PassportCheck//GenRankContest2027//KO', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH'].concat(ev).concat(['END:VCALENDAR', '']).join('\r\n');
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

  function scoreLine(item, kind, res) {
    var mention = item.mention || '';
    var extra;
    if (mention.indexOf('/') > 0) {
      var m = mention.split('/');
      extra = 'AI ' + m[1] + '개 답변 중 ' + m[0] + '개에서 언급';
    } else if (kind === 'category') {
      extra = '질문 7개 합산 · 국가 순위';
    } else if (kind === 'direct') {
      extra = '국가 카테고리 ' + item.rank + '위';
    } else {
      extra = mention;
    }
    return 'GenRank ' + Number(item.score).toFixed(1) + ' · ' + extra;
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
        ? '일본은 잔여기간 6개월 규정을 따로 두지 않습니다. 귀국일 ' + ev.ret + '까지 유효하면 되고, ' + ev.margin + '일 여유가 있어요.'
        : esc(c.ruleLabel) + ' 기준을 ' + ev.margin + '일 넘겨요. ' + ev.requiredUntil + '까지 유효하면 됩니다.';
    }
    return '' +
      '<article class="country-card" data-country="' + esc(ev.name) + '" data-verdict="' + ev.verdict + '">' +
        '<div class="cc-head">' +
          '<div class="cc-rank"><b>#' + item.rank + '</b><small>' + rankKind + ' ' + item.rank + '위</small></div>' +
          '<div class="cc-title"><h4>' + esc(ev.name) + delta + '</h4>' +
            '<p class="cc-score">' + esc(scoreLine(item, res.kind, res)) + '</p></div>' +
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

  function renderResult(res, opts) {
    var root = $('#result');
    if (!root) return;
    var inp = res.input;
    var evals = res.evals;
    var n = res.n, pass = res.passCount, caution = res.cautionCount, fail = res.failCount;
    var purposeLabel, purposeLine;
    if (res.kind === 'direct') {
      purposeLabel = '직접 고른 나라';
      purposeLine = evals[0].name + ' · GenRank.com 국가 카테고리';
    } else {
      purposeLabel = res.purpose.label;
      purposeLine = '“' + res.purpose.question + '”';
    }
    var headline;
    if (n === 1) {
      var ev0 = evals[0];
      headline = ev0.name + ' — ' + verdictWord(ev0.verdict) + (ev0.margin < 0 ? ' (' + Math.abs(ev0.margin) + '일 부족)' : (ev0.margin <= 7 ? ' (여유 ' + ev0.margin + '일)' : ''));
    } else if (pass === n) {
      headline = 'AI가 꼽은 ' + n + '곳 모두 갈 수 있어요';
    } else if (pass > 0) {
      headline = 'AI가 꼽은 ' + n + '곳 중 ' + pass + '곳 갈 수 있어요';
    } else if (caution > 0) {
      headline = (caution === n ? 'AI가 꼽은 ' + n + '곳 모두 ' : '') + '기준은 넘기지만 여유가 없어요';
    } else {
      headline = '아직 갈 수 있는 곳이 없어요';
    }
    var meta = '출국 ' + inp.dep + ' · 현지 입국 ' + evals[0].entry + ' · ' + inp.nights + '박 ' + (inp.nights + 1) + '일 · 귀국 ' + evals[0].ret +
      ' · 여권 ' + inp.exp + ' 만료 (입국일 기준 ' + (evals[0].remainingDays >= 0 ? '잔여 ' + evals[0].remainingDays + '일' : '이미 만료') + ')';
    if (inp.overnight) meta += ' · 밤 비행기(다음 날 도착) 반영';
    if (inp.dep < TODAY) meta += ' · 지난 날짜로 계산';

    var cards = evals.map(function (ev) { return cardHTML(ev, res); }).join('');
    var facts = buildFacts(res).map(function (f) {
      return '<li><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 10h12M11 5l5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg><span><strong>' + esc(f.lead) + '</strong> ' + esc(f.text) + '</span></li>';
    }).join('');
    var week = res.kind === 'question' ? (res.purpose.week || DATA.meta.editionWeek) : DATA.meta.editionWeek;
    var sourceUrl = (res.kind === 'question') ? res.purpose.qUrl : DATA.meta.categoryUrl;
    var sourceText = (res.kind === 'question') ? 'GenRank.com 질문 페이지' : 'GenRank.com 국가 카테고리';

    var tally = n === 1
      ? '<strong>' + verdictWord(evals[0].verdict) + '</strong><span>' + esc(evals[0].name) + '</span>'
      : '<strong>' + pass + '/' + n + '</strong><span>갈 수 있는 곳' + (caution ? ' · 주의 ' + caution : '') + (fail ? ' · 불가 ' + fail : '') + '</span>';

    root.innerHTML = '' +
      '<div class="result-head">' +
        '<div>' +
          '<p class="result-eyebrow">검산 결과 · ' + esc(purposeLabel) + ' · GenRank.com ' + esc(week) + '주</p>' +
          '<h3 id="resultHeadline">' + esc(headline) + '</h3>' +
          '<p class="result-meta" id="resultMeta">' + esc(meta) + '</p>' +
          '<p class="result-meta">' + esc(purposeLine) + '</p>' +
        '</div>' +
        '<div class="result-tally" aria-label="판정 요약">' + tally + '</div>' +
      '</div>' +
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
            '<button type="button" class="btn btn-outline btn-sm" id="icsBtn">캘린더 .ics</button>' +
            '<a class="btn btn-outline btn-sm" href="' + esc(DATA.renewal.onlineUrl) + '" target="_blank" rel="noopener">정부24 여권 재발급</a>' +
          '</div>' +
          '<p class="copy-status" id="copyStatus" role="status" aria-live="polite"></p>' +
        '</aside>' +
      '</div>' +
      '<p class="result-note"><strong>측정 주:</strong> GenRank.com ' + esc(week) + '주 (' + esc(DATA.meta.editionDateKo) + ' 에디션) · 규정 확인일 ' + esc(DATA.meta.fetchedAt) + '. ' +
      '데이터 출처: <a href="' + esc(sourceUrl) + '" target="_blank" rel="noopener">' + esc(sourceText) + '</a> · ' +
      '<a href="' + esc(DATA.meta.categoryUrl) + '" target="_blank" rel="noopener">GenRank.com 국가 카테고리</a>. ' +
      '이 검산은 참고용이며 최종 입국 가능 여부는 항공사와 현지 출입국 심사관이 결정합니다. 기준일에 딱 붙은 경우 여유 있게 재발급하세요.</p>';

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

    // actions
    $('#copyBtn').addEventListener('click', function () {
      var status = $('#copyStatus');
      copyText(buildSummaryText(res)).then(function (ok) {
        if (status) status.textContent = ok ? '요약을 복사했어요.' : '복사가 막혔어요 — 검산표 .txt를 내려받아 주세요.';
      });
    });
    $('#txtBtn').addEventListener('click', function () {
      downloadFile('여권검산_' + inp.dep + '.txt', buildSummaryText(res) + '\n', 'text/plain;charset=utf-8');
      var status = $('#copyStatus'); if (status) status.textContent = '검산표 .txt를 내려받았어요.';
    });
    $('#icsBtn').addEventListener('click', function () {
      downloadFile('여권검산_일정_' + inp.dep + '.ics', buildICS(res), 'text/calendar;charset=utf-8');
      var status = $('#copyStatus'); if (status) status.textContent = '캘린더 파일(.ics)을 내려받았어요.';
    });

    if (!opts || !opts.noScroll) {
      var reduce = false;
      try { reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) {}
      try { root.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' }); } catch (e) {}
    }
  }

  /* ---------------- form / state ---------------- */
  var state = {
    purpose: 'all', countryId: '', lastResult: null, lastChartDraw: null, activeSample: ''
  };
  var els = {};
  function cacheEls() {
    ['checkForm', 'purposeChips', 'purposeLink', 'purposeWeek', 'dep', 'nights', 'exp', 'overnight',
     'countryPick', 'formError', 'runBtn', 'resetBtn', 'result', 'samplesWrap'].forEach(function (id) {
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
      btn.setAttribute('aria-checked', on ? 'true' : 'false');
    });
    if (p && p.kind === 'question') {
      els.purposeLink.href = p.qUrl;
      els.purposeLink.textContent = '“' + p.question + '”';
      els.purposeWeek.textContent = '· ' + (p.week || DATA.meta.editionWeek) + '주';
    } else {
      els.purposeLink.href = DATA.meta.categoryUrl;
      els.purposeLink.textContent = 'GenRank.com 국가 카테고리 종합 순위';
      els.purposeWeek.textContent = '· ' + DATA.meta.editionWeek + '주';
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
    try { localStorage.setItem('passport-check:last:v1', JSON.stringify(inp)); } catch (e) {}
  }
  function addLastSample() {
    var raw;
    try { raw = localStorage.getItem('passport-check:last:v1'); } catch (e) { return; }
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
    // rec row chips inside purpose pages link to index
    var resizeTimer = null;
    window.addEventListener('resize', function () {
      if (!state.lastResult || !state.lastChartDraw) return;
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(function () { try { state.lastChartDraw(); } catch (e) {} }, 120);
    });
    // direct dates change after result? don't auto run; user presses button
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
    // 날짜가 둘 다 있으면 URL만으로도 바로 결과를 보여 준다. (목적만 있는 링크는 폼만 채워 둔다)
    if (dep && exp) {
      run({ noScroll: true });
      return true;
    }
    return changed;
  }

  /* ---------------- live API (optional, server-side proxy) ---------------- */
  function setBadge(mode, text, title) {
    var badge = $('#modeBadge');
    if (!badge) return;
    badge.setAttribute('data-mode', mode);
    badge.textContent = text;
    if (title) badge.title = title;
  }
  function applyLiveRankings(json) {
    var list = json && Array.isArray(json.rankings) ? json.rankings : null;
    if (!list || !list.length) return false;
    var weekStart = json.week_start || (json.meta && json.meta.week_start) || DATA.meta.editionDate;
    var weekLabel = genrankWeekLabel(weekStart) || DATA.meta.editionWeek;
    var changed = false;
    list.forEach(function (r) {
      var name = r.name;
      if (!name || !DATA.countries[name]) return;
      var ce = categoryEntryByName(name);
      if (!ce) return;
      if (typeof r.rank === 'number') ce.rank = r.rank;
      if (typeof r.score === 'number') ce.score = r.score;
      if (typeof r.previous_rank === 'number') ce.prevRank = r.previous_rank;
      var c = DATA.countries[name];
      c.categoryRank = ce.rank; c.categoryScore = ce.score; c.prevRank = ce.prevRank;
      changed = true;
    });
    if (!changed) return false;
    DATA.categoryTop.sort(function (a, b) { return a.rank - b.rank; });
    var top5 = DATA.categoryTop.slice(0, 5).map(function (c) {
      return { name: c.name, rank: c.rank, score: c.score, mention: '질문 7개 합산', prevRank: c.prevRank, entityUrl: c.entityUrl };
    });
    DATA.popular.items = top5;
    DATA.meta.editionWeek = weekLabel;
    DATA.meta.editionDate = weekStart;
    DATA.meta.editionDateKo = koDate(weekStart);
    DATA.meta.live = true;
    DATA.meta.liveWeekStart = weekStart;
    return true;
  }
  function maybeRefreshLive() {
    var proxy = (CONFIG.proxyBase || '').trim();
    if (!proxy) return;
    var ctrl = null, timer = null;
    try { ctrl = new AbortController(); timer = setTimeout(function () { try { ctrl.abort(); } catch (e) {} }, 6000); } catch (e) {}
    var url = proxy.replace(/\/$/, '') + '/categories/' + DATA.meta.categoryKey + '/rankings?language=ko&limit=50';
    fetch(url, { signal: ctrl ? ctrl.signal : undefined, headers: { Accept: 'application/json' } })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(function (json) {
        if (applyLiveRankings(json)) {
          setBadge('live', '실시간 API · ' + DATA.meta.editionWeek + '주', 'GenRank.com API에서 받은 이번 주 순위');
          if (state.lastResult) { var res = computeResult(state.lastResult.input); if (res) { state.lastResult = res; renderResult(res, { noScroll: true }); } }
          setPurpose(state.purpose, { clearCountry: false });
        } else {
          setBadge('error', '스냅샷 ' + DATA.meta.editionWeek + ' (API 응답에 국가 없음)', '번들 스냅샷으로 표시 중');
        }
      })
      .catch(function () {
        setBadge('error', '스냅샷 ' + DATA.meta.editionWeek + ' (API 연결 실패)', '실시간 API를 부르지 못해 번들 스냅샷으로 표시 중');
      })
      .then(function () { if (timer) clearTimeout(timer); });
  }

  /* ---------------- boot ---------------- */
  function init() {
    cacheEls();
    if (!els.checkForm) return; // subpage: nothing else to do
    var samples = $$('.sample[data-sample]');
    if (samples.length) {
      // wrap for last sample append target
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
    // defaults: keep empty dates (one-line first screen should be usable immediately); sample buttons fill them.
    applyQuery();
    maybeRefreshLive();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

  // expose for tests/diagnostics only (no secrets)
  window.__PASSPORT_CHECK__ = {
    evaluate: evaluateCountry, compute: computeResult, DATA: DATA,
    today: function () { return TODAY; },
    state: state
  };
})();
