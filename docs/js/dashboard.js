/**
 * Suter Test Dashboard
 *
 * Loads dashboard.json (written by suite/tools/publish-dashboard.mjs) and groups
 * tests by project (Health / API / UI) and area (spec file).
 * Locally it reads docs/dashboard.json; on GitHub Pages, the `results` branch.
 */

var DATA = null;
var activeStatusFilter = null;
var modalContext = null; // { top, sub } — tracks current modal drill-down
var SHOTS_BASE = '';
var SOURCES = [
  'dashboard.json',
  'https://raw.githubusercontent.com/devcoon-io/suter/results/dashboard.json',
];

/* ── Bootstrap ── */

async function init() {
  startClocks();
  setupEventListeners();

  document.querySelector('.search-ico').innerHTML = ICONS.search;
  document.querySelector('.modal-close').innerHTML = ICONS.close;
  document.querySelector('.overlay-close').innerHTML = ICONS.close;
  document.getElementById('groups-grid').innerHTML = emptyState(ICONS.clock, 'Loading test results...', '');

  try {
    DATA = buildData(await fetchResults());
    document.getElementById('run-sub').textContent = 'Staging · ' + DATA.total_tests + ' tests' +
      (DATA.workers ? ' · ' + DATA.workers + ' in parallel' : '') + (DATA.latest_time_iso ? ' · ' + formatTime(DATA.latest_time_iso) : '');
    renderStats();
    renderGroups();
  } catch (err) {
    console.error('Dashboard load error:', err);
    showLoadError(err);
  }
}

async function fetchResults() {
  for (const src of SOURCES) {
    try {
      const res = await fetch(src + '?t=' + Date.now(), { cache: 'no-store' });
      if (res.ok) {
        SHOTS_BASE = src.replace(/dashboard\.json$/, '');
        return await res.json();
      }
    } catch {}
  }
  throw new Error('No results published yet');
}

function buildData(run) {
  const groups = {};
  const tests = (run.tests || []).map(r => {
    const sec = Math.round((r.duration_ms || 0) / 1000);
    return {
      test_name:        r.title,
      test_description: r.description || '',
      skip_reason:      r.skip_reason || '',
      notes:            r.notes || [],
      smoke:            !!r.smoke,
      test_case_id:     '',
      top:              r.project,
      sub:              r.area,
      started_at:       r.started || '',
      duration:         formatDuration(sec),
      duration_sec:     sec,
      overall_status:   r.status,
      error:            r.error || '',
      file:             r.file || '',
      steps:            r.steps || [],
      shots:            (r.shots || []).map(s => SHOTS_BASE + s),
    };
  });

  tests.forEach(t => {
    const g = groups[t.top] || (groups[t.top] = { subgroups: {}, sec: 0 });
    const s = g.subgroups[t.sub] || (g.subgroups[t.sub] = { tests: [], sec: 0 });
    s.tests.push(t);
    s.sec += t.duration_sec;
    g.sec += t.duration_sec;
  });

  function counts(list) {
    const c = { passed: 0, failed: 0, skipped: 0, flaky: 0 };
    list.forEach(t => {
      if (t.overall_status === 'pass') c.passed++;
      else if (t.overall_status === 'fail') c.failed++;
      else if (t.overall_status === 'skipped') c.skipped++;
      else if (t.overall_status === 'flaky') c.flaky++;
    });
    return c;
  }

  const order = ['Health', 'API', 'UI'];
  const groupData = {};
  Object.keys(groups).sort((a, b) => order.indexOf(a) - order.indexOf(b)).forEach(gname => {
    const g = groups[gname];
    const subgroupData = {};
    Object.keys(g.subgroups).sort().forEach(sname => {
      const sg = g.subgroups[sname];
      subgroupData[sname] = Object.assign({
        name: sname, group_id: '', total: sg.tests.length,
        duration: formatDuration(sg.sec), tests: sg.tests,
      }, counts(sg.tests));
    });
    const all = Object.values(subgroupData).flatMap(s => s.tests);
    groupData[gname] = Object.assign({
      name: gname, group_id: '', total: all.length,
      duration: formatDuration(g.sec), subgroups: subgroupData,
    }, counts(all));
  });

  const c = counts(tests);
  const end = run.started ? new Date(new Date(run.started).getTime() + (run.duration_ms || 0)) : null;
  return {
    total_tests:     tests.length,
    ran:             tests.length - c.skipped,
    passed:          c.passed,
    failed:          c.failed,
    skipped:         c.skipped,
    flaky:           c.flaky,
    total_duration:  formatDuration(Math.round((run.duration_ms || 0) / 1000)),
    workers:         run.workers,
    latest_time_iso: end ? end.toISOString() : '',
    groups:          groupData,
  };
}

function showLoadError(err) {
  document.getElementById('groups-grid').innerHTML = emptyState(ICONS.flaky, 'Could not load test data', escapeHtml(err.message));
}


function formatDuration(seconds) {
  if (seconds < 60) return seconds + ' sec';
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  if (mins < 60) return mins + ' min ' + secs + ' sec';
  const hrs = Math.floor(mins / 60);
  return hrs + ' hr ' + (mins % 60) + ' min ' + secs + ' sec';
}


/* ── Event Listeners ── */

function setupEventListeners() {
  document.getElementById('search').addEventListener('input', function () {
    if (DATA) renderGroups();
  });
  document.getElementById('modal-overlay').addEventListener('click', function (e) {
    if (e.target === this) closeModal();
  });
  document.getElementById('screenshot-overlay').addEventListener('click', function (e) {
    if (e.target === this) closeScreenshot();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { if (document.getElementById('screenshot-overlay').classList.contains('active')) closeScreenshot(); else closeModal(); }
  });
}


/* ── Filtering ── */

function testMatchesActiveFilters(t) {
  var searchText = (document.getElementById('search').value || '').toLowerCase();
  var matchesStatus = !activeStatusFilter || t.overall_status === activeStatusFilter;
  var matchesSearch = !searchText
    || t.test_name.toLowerCase().indexOf(searchText) !== -1
    || t.test_description.toLowerCase().indexOf(searchText) !== -1;
  return matchesStatus && matchesSearch;
}

function getFilteredTopGroupTests(groupName) {
  var group = DATA.groups[groupName];
  if (!group) return [];
  var out = [];
  Object.keys(group.subgroups).forEach(function (sn) {
    group.subgroups[sn].tests.forEach(function (t) {
      if (testMatchesActiveFilters(t)) out.push(t);
    });
  });
  return out.sort(compareTestIds);
}

function getFilteredSubgroupTests(groupName, subName) {
  var group = DATA.groups[groupName];
  if (!group || !group.subgroups[subName]) return [];
  return group.subgroups[subName].tests
    .filter(testMatchesActiveFilters)
    .sort(compareTestIds);
}

var STATUS_ORDER = { fail: 0, flaky: 1, skipped: 2, pass: 3 };

function compareTestIds(a, b) {
  var rank = (STATUS_ORDER[a.overall_status] ?? 4) - (STATUS_ORDER[b.overall_status] ?? 4);
  if (rank) return rank;
  var partsA = (a.test_case_id || '').split('.').map(Number);
  var partsB = (b.test_case_id || '').split('.').map(Number);
  for (var i = 0; i < Math.max(partsA.length, partsB.length); i++) {
    var diff = (partsA[i] || 0) - (partsB[i] || 0);
    if (diff !== 0) return diff;
  }
  return a.test_name.localeCompare(b.test_name);
}

function setStatusFilter(status) {
  activeStatusFilter = (activeStatusFilter === status) ? null : status;
  document.getElementById('search').value = '';
  renderStats();
  renderGroups();
}


/* ── Stats ── */

var STATUS = {
  pass:    { label: 'PASS',    cls: 'pass' },
  fail:    { label: 'FAIL',    cls: 'fail' },
  flaky:   { label: 'FLAKY',   cls: 'flaky' },
  skipped: { label: 'SKIPPED', cls: 'skipped' },
};
var GROUP_ICONS = { Health: 'health', API: 'api', UI: 'ui' };

function emptyState(iconHtml, title, sub) {
  return '<div class="empty">' + iconHtml + '<div class="empty-title">' + title + '</div>' +
    (sub ? '<div>' + sub + '</div>' : '') + '</div>';
}

function statCard(filter, iconHtml, label, value, valueCls, sub, pct, barCls) {
  var cls = 'stat-card' + (filter === undefined ? ' static' : activeStatusFilter === filter ? ' active' : '');
  var click = filter === undefined ? '' : ' onclick="setStatusFilter(' + (filter ? "'" + filter + "'" : 'null') + ')"';
  return '<div class="' + cls + '"' + click + '>' +
    '<div class="stat-label"><span class="' + valueCls + '">' + iconHtml + '</span>' + label + '</div>' +
    '<div class="stat-value ' + (barCls ? valueCls : 'small') + '">' + value + '</div>' +
    '<div class="stat-sub">' + sub + '</div>' +
    (barCls ? '<div class="stat-bar"><div class="stat-bar-fill ' + barCls + '" style="width:' + pct + '%"></div></div>' : '') +
  '</div>';
}

function renderStats() {
  var d = DATA;
  function pct(n) { return d.total_tests ? Math.round(n / d.total_tests * 100) : 0; }
  document.getElementById('stats').innerHTML =
    statCard(null, ICONS.total, 'Total', d.total_tests, 'c-orange', d.ran + ' ran', 100, 'bg-orange') +
    statCard('pass', ICONS.pass, 'Passed', d.passed, 'c-green', pct(d.passed) + '%', pct(d.passed), 'bg-green') +
    statCard('fail', ICONS.fail, 'Failed', d.failed, 'c-red', pct(d.failed) + '%', pct(d.failed), 'bg-red') +
    statCard('skipped', ICONS.skipped, 'Skipped', d.skipped, 'c-grey', pct(d.skipped) + '%', pct(d.skipped), 'bg-grey') +
    statCard('flaky', ICONS.flaky, 'Flaky', d.flaky, 'c-amber', pct(d.flaky) + '%', pct(d.flaky), 'bg-amber') +
    statCard(undefined, ICONS.clock, 'Runtime', d.total_duration, 'c-orange', d.workers ? d.workers + ' in parallel' : 'all tests');
}


/* ── Cards ── */

function countStatuses(tests) {
  var c = { pass: 0, fail: 0, flaky: 0, skipped: 0 };
  tests.forEach(function (t) { if (c[t.overall_status] !== undefined) c[t.overall_status]++; });
  return c;
}

function statusPill(c) {
  if (c.fail)    return '<span class="pill fail">' + ICONS.xSmall + c.fail + ' failed</span>';
  if (c.flaky)   return '<span class="pill flaky">' + ICONS.notTestedSmall + c.flaky + ' flaky</span>';
  if (c.skipped) return '<span class="pill skipped">' + ICONS.minusSmall + c.skipped + ' skipped</span>';
  return '<span class="pill pass">' + ICONS.checkSmall + 'All passed</span>';
}

function groupCard(name, iconHtml, tests, metaHtml, extraCls, onclick) {
  var card = document.createElement('div');
  card.className = 'group-card' + (extraCls ? ' ' + extraCls : '');
  card.onclick = onclick;
  card.innerHTML =
    '<div class="group-top">' +
      '<div class="group-icon">' + iconHtml + '</div>' +
      '<div class="group-name">' + escapeHtml(name) + '</div>' +
      '<span class="badge">' + tests.length + '</span>' +
    '</div>' +
    '<div class="group-meta">' + metaHtml + '</div>' +
    statusPill(countStatuses(tests));
  return card;
}

function renderGroups() {
  var grid = document.getElementById('groups-grid');
  grid.innerHTML = '';
  Object.keys(DATA.groups).forEach(function (groupName) {
    var group = DATA.groups[groupName];
    var filtered = getFilteredTopGroupTests(groupName);
    if (!filtered.length) return;
    var areas = Object.keys(group.subgroups).length;
    grid.appendChild(groupCard(group.name, ICONS[GROUP_ICONS[groupName]] || ICONS.folder, filtered,
      '<span>' + ICONS.folder + areas + ' area' + (areas === 1 ? '' : 's') + '</span>' +
      '<span>' + ICONS.time + group.duration + '</span>',
      '', function () { openGroup(groupName); }));
  });

  if (!grid.children.length) {
    var q = document.getElementById('search').value;
    var label = activeStatusFilter ? 'No ' + activeStatusFilter + ' tests' :
      q ? 'No tests matching "' + escapeHtml(q) + '"' : 'No test results published yet.';
    grid.innerHTML = emptyState(ICONS.search, label, activeStatusFilter ? 'Click the filter again to clear it' : '');
  }
}


/* ── Modal ── */

function openGroup(name) {
  var group = DATA.groups[name];
  if (!group) return;
  var subNames = Object.keys(group.subgroups);
  if (subNames.length > 1) openSubgroupList(name);
  else openTestList(name, subNames[0] || '');
}

function showModal(title, backHtml, metaHtml) {
  document.getElementById('modal-title').textContent = title;
  document.getElementById('modal-back-slot').innerHTML = backHtml || '';
  document.getElementById('modal-meta').innerHTML = metaHtml;
  document.getElementById('modal-body').scrollTop = 0;
  document.getElementById('modal-overlay').classList.add('active');
  document.body.style.overflow = 'hidden';
}

function openSubgroupList(topName) {
  var group = DATA.groups[topName];
  modalContext = { top: topName, sub: null };
  var body = document.getElementById('modal-body');
  body.innerHTML = '';
  var grid = document.createElement('div');
  grid.className = 'subgroups-grid';
  Object.keys(group.subgroups).sort().forEach(function (subName) {
    var filtered = getFilteredSubgroupTests(topName, subName);
    if (!filtered.length) return;
    grid.appendChild(groupCard(subName || '(root)', ICONS.folder, filtered,
      '<span>' + ICONS.time + group.subgroups[subName].duration + '</span>',
      'subgroup-card', function () { openTestList(topName, subName); }));
  });
  body.appendChild(grid);
  showModal(group.name, '',
    '<span>' + ICONS.folder + Object.keys(group.subgroups).length + ' areas</span>' +
    '<span>' + ICONS.list + group.total + ' tests</span>' +
    '<span>' + ICONS.time + group.duration + '</span>');
}

function openTestList(topName, subName) {
  var group = DATA.groups[topName];
  var sub = group && group.subgroups[subName];
  if (!sub) return;
  var tests = getFilteredSubgroupTests(topName, subName);
  if (!tests.length) return;
  modalContext = { top: topName, sub: subName };

  var nested = Object.keys(group.subgroups).length > 1;
  var back = nested
    ? '<button class="icon-btn" title="Back to areas" onclick="openSubgroupList(\'' + topName.replace(/'/g, "\\'") + '\')">' + ICONS.back + '</button>'
    : '';

  var body = document.getElementById('modal-body');
  body.innerHTML = '';
  var list = document.createElement('div');
  list.className = 'test-list';

  tests.forEach(function (test, idx) {
    var st = STATUS[test.overall_status] || { label: '?', cls: '' };
    var row = document.createElement('div');
    row.className = 'test-row ' + st.cls;
    row.id = 'test-row-' + idx;
    row.innerHTML =
      '<div class="test-row-header" onclick="toggleTest(' + idx + ')">' +
        '<span class="test-badge ' + st.cls + '">' + st.label + '</span>' +
        '<div class="test-info">' +
          '<div class="name">' + escapeHtml(test.test_name) + (test.smoke ? '<span class="tag-smoke">SMOKE</span>' : '') + '</div>' +
          (test.test_description ? '<div class="summary">' + escapeHtml(test.test_description) + '</div>' : '') +
        '</div>' +
        '<div class="test-meta">' + ICONS.time + test.duration + '</div>' +
        '<div class="test-chevron">' + ICONS.chevron + '</div>' +
      '</div>' +
      '<div class="test-detail">' + renderTestDetail(test) + '</div>';
    list.appendChild(row);
  });
  body.appendChild(list);

  body.querySelectorAll('.shot-thumb').forEach(function (btn) {
    btn.addEventListener('click', function (e) {
      e.stopPropagation();
      openScreenshot(this.getAttribute('data-src'), this.getAttribute('data-cap'));
    });
  });

  // A single failing test opens straight away.
  if (tests.length === 1 || (activeStatusFilter === 'fail' && tests.length < 4)) {
    list.querySelectorAll('.test-row').forEach(function (r) { r.classList.add('open'); });
  }

  showModal(nested ? group.name + ' / ' + (sub.name || '(root)') : group.name, back,
    statusPill(countStatuses(tests)) +
    '<span>' + ICONS.list + tests.length + ' tests</span>' +
    '<span>' + ICONS.time + sub.duration + '</span>');
}


/* ── Test detail ── */

var HTTP_MEANING = {
  400: 'the server rejected the request as invalid',
  401: 'the user was not signed in (session expired or login failed)',
  403: 'the user is not allowed to do this',
  404: 'the record or page was not found',
  409: 'the request clashed with existing data',
  500: 'the server crashed while handling it',
  502: 'the server was down or restarting',
  503: 'the server was down or restarting',
  504: 'the server took too long to answer',
};

function shortValue(v) {
  v = String(v || '').trim();
  return v.length > 160 ? v.slice(0, 160) + '…' : v;
}

function describeTarget(text) {
  var m = text.match(/getBy(Role|Text|Label|Placeholder|TestId|Title)\(([^)]*)\)/);
  if (m) {
    var what = { Role: '', Text: 'the text ', Label: 'the field ', Placeholder: 'the field ', TestId: 'the element ', Title: 'the element ' }[m[1]];
    var role = m[1] === 'Role' ? m[2].match(/^'(\w+)'/) : null;
    var name = m[2].match(/name:\s*'([^']+)'/) || m[2].match(/'([^']+)'/);
    if (role) return 'the ' + role[1] + (name && name[1] !== role[1] ? ' "' + name[1] + '"' : '');
    return what + (name ? '"' + name[1] + '"' : m[2]);
  }
  m = text.match(/locator\('([^']+)'\)/);
  return m ? 'the element ' + m[1] : '';
}

/** Turns a Playwright error into one plain sentence. */
function explainError(test) {
  var err = test.error || '';
  var api = err.match(/(GET|POST|PUT|DELETE|PATCH) (\/api\/\S+) -> (\d{3}):?\s*([^\n]*)/);
  if (api) {
    var meaning = HTTP_MEANING[api[3]] || 'the server returned an error';
    return 'The app\'s server answered <b>' + api[3] + '</b> to ' + api[1] + ' ' + escapeHtml(api[2]) +
      ': ' + meaning + '.' + (api[4] ? ' Server message: "' + escapeHtml(shortValue(api[4])) + '".' : '');
  }
  var exp = err.match(/Expected(?: pattern| value| string| substring)?:\s*([^\n]+)/);
  var rec = err.match(/Received(?: string| value| array| object)?:\s*([^\n]+)/);
  var target = describeTarget(err);
  if (/toBeVisible|toBeAttached/.test(err) || (/waiting for/.test(err) && target && !exp)) {
    var secs = (err.match(/Timeout:? (\d+)\s?ms/i) || err.match(/(\d+)ms exceeded/) || [])[1];
    return 'Expected ' + escapeHtml(target || 'an element') + ' on the page, but it did not show up' +
      (secs ? ' within ' + Math.round(secs / 1000) + ' s' : '') + '.';
  }
  if (exp && rec) {
    return 'The test expected <b>' + escapeHtml(shortValue(exp[1])) + '</b>' +
      (target ? ' in ' + escapeHtml(target) : '') + ', but the app gave <b>' + escapeHtml(shortValue(rec[1])) + '</b>.';
  }
  var timeout = err.match(/(\d+)ms exceeded/);
  if (timeout) {
    return (target ? 'Could not reach ' + escapeHtml(target) : 'A step did not finish') +
      ' within ' + Math.round(timeout[1] / 1000) + ' s. The page was probably slow, stuck, or the element changed.';
  }
  var first = err.split('\n').find(function (l) { return l.trim(); }) || 'Unknown error';
  return escapeHtml(first.replace(/^Error:\s*/, ''));
}

function isApiCall(s) { return s.kind === 'action' && /^(GET|POST|PUT|DELETE|PATCH) /.test(s.title); }

function plainStep(s) {
  if (s.kind === 'check') {
    var m = s.title.match(/^Expect "(?:poll )?(\w+)"/);
    return m ? 'Check ' + m[1].replace(/^to/, '').replace(/([A-Z])/g, ' $1').trim().toLowerCase() : s.title;
  }
  return s.title.replace(/^(Click|Fill|Navigate to|Press|Select option|Check|Wait for)\b/, '$1');
}

function fmtMs(ms) { return ms >= 1000 ? (ms / 1000).toFixed(1) + ' s' : ms + ' ms'; }

function renderTestDetail(test) {
  var st = test.overall_status;
  var failedStep = test.steps.filter(function (s) { return s.failed; }).pop();
  var flow = test.steps.filter(function (s) { return !isApiCall(s); });
  var calls = test.steps.filter(isApiCall);
  var checks = test.steps.filter(function (s) { return s.kind === 'check'; });
  var html = '';

  html += '<div><div class="section-label">' + ICONS.info + 'What this test checks</div>' +
    (test.test_description
      ? '<div class="test-description">' + escapeHtml(test.test_description) + '</div>'
      : '<div class="test-description missing">No description yet. Title: ' + escapeHtml(test.test_name) + '</div>') +
  '</div>';

  if (st === 'fail' || st === 'flaky') {
    html += '<div class="callout ' + st + '">' + (st === 'fail' ? ICONS.fail : ICONS.flaky) + '<div class="callout-body">' +
      '<div class="callout-title">' + (st === 'fail' ? 'Why it failed' : 'Failed on the first try, passed on retry') + '</div>' +
      explainError(test) +
      (failedStep ? '<div>Failed at: <b>' + escapeHtml(failedStep.code || plainStep(failedStep)) + '</b>' + (failedStep.at ? ' (' + escapeHtml(failedStep.at) + ')' : '') + '</div>' : '') +
      '<details class="raw"><summary>Technical error</summary><pre class="detail-error">' + escapeHtml(test.error) + '</pre></details>' +
    '</div></div>';
  } else if (st === 'pass') {
    html += '<div class="callout pass">' + ICONS.pass + '<div class="callout-body">' +
      '<div class="callout-title">Passed</div>' +
      (checks.length ? checks.length + ' check' + (checks.length === 1 ? '' : 's') + ' confirmed' : 'Finished without errors') +
      (calls.length ? ' after ' + calls.length + ' request' + (calls.length === 1 ? '' : 's') + ' to the app' : '') +
      ', in ' + test.duration + '.' +
    '</div></div>';
  } else if (st === 'skipped') {
    html += '<div class="callout flaky">' + ICONS.skipped + '<div class="callout-body"><div class="callout-title">Skipped</div>' +
      escapeHtml(test.skip_reason || 'Not run in this pass.') + '</div></div>';
  }

  if (test.notes.length) {
    html += '<div class="notes">' + test.notes.map(function (n) {
      return '<span class="pill note">' + ICONS.notTestedSmall + escapeHtml(n) + '</span>';
    }).join('') + '</div>';
  }

  if (test.shots.length) {
    html += '<div><div class="section-label">' + ICONS.image + 'Proof: screenshots</div><div class="shot-list">' +
      test.shots.map(function (src, i) {
        var cap = test.shots.length > 1 ? 'Screenshot ' + (i + 1) + ' of ' + test.shots.length : 'Screenshot';
        return '<button class="shot-thumb" data-src="' + escapeHtml(src) + '" data-cap="' + escapeHtml(test.test_name + ' · ' + cap) + '">' +
          '<img src="' + escapeHtml(src) + '" alt="' + escapeHtml(cap) + '" loading="lazy"><span>' + cap + '</span></button>';
      }).join('') + '</div></div>';
  }

  if (flow.length) {
    html += '<div><div class="section-label">' + ICONS.list + 'Proof: steps and checks</div><ol class="check-list">' +
      flow.map(function (s) {
        var ico = s.failed ? ICONS.xSmall : s.kind === 'check' ? ICONS.checkSmall : ICONS.dotSmall;
        return '<li class="check-item ' + s.kind + (s.failed ? ' failed' : '') + '">' + ico +
          '<div class="check-text">' + escapeHtml(plainStep(s)) + (s.count > 1 ? '<span class="step-count">×' + s.count + '</span>' : '') +
            (s.code ? '<code class="check-code">' + escapeHtml(s.code) + '</code>' : '') + '</div>' +
          '<span class="check-ms">' + fmtMs(s.ms) + '</span></li>';
      }).join('') + '</ol></div>';
  }

  if (calls.length) {
    html += '<details class="raw"><summary>Requests to the app (' + calls.length + ')</summary><ul class="call-list">' +
      calls.map(function (s) {
        return '<li class="call-item' + (s.failed ? ' failed' : '') + '">' + escapeHtml(s.title.replace(/"/g, '')) +
          (s.count > 1 ? '<span class="step-count">×' + s.count + '</span>' : '') +
          '<span class="check-ms">' + fmtMs(s.ms) + '</span></li>';
      }).join('') + '</ul></details>';
  }

  html += '<div class="detail-meta">' +
    (test.file ? '<span>' + ICONS.file + escapeHtml(test.file) + '</span>' : '') +
    (test.started_at ? '<span>' + ICONS.calendar + formatTime(test.started_at) + '</span>' : '') +
    '<span>' + ICONS.time + test.duration + '</span>' +
  '</div>';
  return html;
}

function escapeHtml(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function closeModal() {
  document.getElementById('modal-overlay').classList.remove('active');
  document.body.style.overflow = '';
  modalContext = null;
}

function toggleTest(idx) {
  document.getElementById('test-row-' + idx).classList.toggle('open');
}


/* ── Screenshot viewer ── */

function openScreenshot(src, caption) {
  document.getElementById('screenshot-img').src = src;
  document.getElementById('screenshot-caption').textContent = caption;
  document.getElementById('screenshot-overlay').classList.add('active');
}

function closeScreenshot() {
  document.getElementById('screenshot-overlay').classList.remove('active');
  document.getElementById('screenshot-img').src = '';
}

/* ── Utilities ── */

function formatTime(utcStr) {
  if (!utcStr) return '';
  try {
    var dt = new Date(utcStr.replace(' UTC', 'Z').replace(' ', 'T'));
    return dt.toLocaleDateString('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric' }) +
      ' ' + dt.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  } catch (e) { return utcStr; }
}

function startClocks() {
  function update() {
    var now = new Date();
    document.getElementById('clock-sf').textContent =
      now.toLocaleTimeString('en-US', { timeZone: 'Europe/Zurich', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
    document.getElementById('clock-kyiv').textContent =
      now.toLocaleTimeString('en-US', { timeZone: 'Europe/Kiev', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });

    if (DATA && DATA.latest_time_iso) {
      var last    = new Date(DATA.latest_time_iso);
      var diffMin = Math.floor((now - last) / 60000);
      var diffHr  = Math.floor(diffMin / 60);
      var remMin  = diffMin % 60;
      document.getElementById('last-run').textContent =
        diffHr < 24
          ? (diffHr > 0 ? diffHr + 'h ' + remMin + 'm ago' : remMin + 'm ago')
          : Math.floor(diffHr / 24) + 'd ago';
    }
  }
  update();
  setInterval(update, 1000);
}


/* ── Boot ── */
init();
