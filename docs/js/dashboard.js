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

  document.getElementById('groups-grid').innerHTML =
    '<div style="grid-column:1/-1;text-align:center;padding:60px 20px;color:var(--text-secondary)">' +
      '<div style="font-size:32px;margin-bottom:12px;opacity:.4">⏳</div>' +
      '<div style="font-size:15px;font-weight:600">Loading test results...</div>' +
    '</div>';

  try {
    DATA = buildData(await fetchResults());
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
      test_description: r.status === 'skipped'
        ? 'Skipped' + (r.skip_reason ? ': ' + r.skip_reason : '')
        : r.status === 'flaky' ? 'Failed first, passed on retry.' : '',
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
  document.getElementById('groups-grid').innerHTML =
    '<div style="grid-column:1/-1;text-align:center;padding:60px 20px;color:var(--text-secondary)">' +
      '<div style="font-size:48px;margin-bottom:16px;opacity:.4">⚠️</div>' +
      '<div style="font-size:16px;font-weight:600;margin-bottom:6px">Could not load test data</div>' +
      '<div style="font-size:13px;opacity:.7">' + escapeHtml(err.message) + '</div>' +
    '</div>';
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
  document.getElementById('video-overlay').addEventListener('click', function (e) {
    if (e.target === this) closeVideo();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { closeVideo(); closeScreenshot(); closeModal(); }
  });
}


/* ── Filtering ── */

function testMatchesActiveFilters(t) {
  var searchText = (document.getElementById('search').value || '').toLowerCase();
  var matchesStatus = !activeStatusFilter || t.overall_status === activeStatusFilter;
  var matchesSearch = !searchText
    || t.test_name.toLowerCase().indexOf(searchText) !== -1
    || (t.test_case_id || '').toLowerCase().indexOf(searchText) !== -1;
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

function compareTestIds(a, b) {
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

function renderStats() {
  var d = DATA;
  var pct  = d.total_tests > 0 ? Math.round(d.passed     / d.total_tests * 100) : 0;
  var fpct = d.total_tests > 0 ? Math.round(d.failed     / d.total_tests * 100) : 0;
  var npct = d.total_tests > 0 ? Math.round(d.flaky / d.total_tests * 100) : 0;
  var spct = d.total_tests > 0 ? Math.round((d.skipped || 0) / d.total_tests * 100) : 0;
  var a = activeStatusFilter;
  function ac(s) { return a === s ? ' active' : ''; }

  document.getElementById('stats').innerHTML =
    '<div class="stat-card' + ac(null) + '" onclick="setStatusFilter(null)">' +
      '<div class="stat-label">' + ICONS.total + ' Total Tests</div>' +
      '<div class="stat-value">' + d.total_tests + '</div>' +
      '<div class="stat-sub">' + d.ran + ' run</div>' +
      '<div class="stat-bar"><div class="stat-bar-fill" style="width:100%;background:linear-gradient(90deg,#ef5f17,#c94c0e)"></div></div>' +
    '</div>' +
    '<div class="stat-card' + ac('pass') + '" onclick="setStatusFilter(\'pass\')">' +
      '<div class="stat-label">' + ICONS.pass + ' Passed</div>' +
      '<div class="stat-value" style="color:#2e7a32">' + d.passed + '</div>' +
      '<div class="stat-sub">' + pct + '%</div>' +
      '<div class="stat-bar"><div class="stat-bar-fill" style="width:' + pct + '%;background:linear-gradient(90deg,#3a963f,#2e7a32)"></div></div>' +
    '</div>' +
    '<div class="stat-card' + ac('fail') + '" onclick="setStatusFilter(\'fail\')">' +
      '<div class="stat-label">' + ICONS.fail + ' Failed</div>' +
      '<div class="stat-value" style="color:#d32f2f">' + d.failed + '</div>' +
      '<div class="stat-sub">' + fpct + '%</div>' +
      '<div class="stat-bar"><div class="stat-bar-fill" style="width:' + fpct + '%;background:linear-gradient(90deg,#d32f2f,#a82424)"></div></div>' +
    '</div>' +
    '<div class="stat-card' + ac('skipped') + '" onclick="setStatusFilter(\'skipped\')">' +
      '<div class="stat-label">' + ICONS.notTested + ' Skipped</div>' +
      '<div class="stat-value" style="color:#697b8d">' + d.skipped + '</div>' +
      '<div class="stat-sub">' + spct + '%</div>' +
      '<div class="stat-bar"><div class="stat-bar-fill" style="width:' + spct + '%;background:linear-gradient(90deg,#9aa8b6,#697b8d)"></div></div>' +
    '</div>' +
    '<div class="stat-card' + ac('flaky') + '" onclick="setStatusFilter(\'flaky\')">' +
      '<div class="stat-label">' + ICONS.notTested + ' Flaky</div>' +
      '<div class="stat-value" style="color:#b8900f">' + d.flaky + '</div>' +
      '<div class="stat-sub">' + npct + '%</div>' +
      '<div class="stat-bar"><div class="stat-bar-fill" style="width:' + npct + '%;background:linear-gradient(90deg,#efbf17,#b8900f)"></div></div>' +
    '</div>' +
    '<div class="stat-card">' +
      '<div class="stat-label">' + ICONS.clock + ' Total Runtime</div>' +
      '<div class="stat-value" style="font-size:22px">' + d.total_duration + '</div>' +
      '<div class="stat-sub">' + (d.workers ? d.workers + ' in parallel' : 'all tests') + '</div>' +
    '</div>';
}


/* ── Groups Grid ── */

function statusBadgeFor(failed, notTested, skipped) {
  if (failed > 0)        return { cls: 'fail',       html: ICONS.xSmall + ' ' + failed + ' Failed' };
  if (notTested > 0)     return { cls: 'not-tested', html: ICONS.notTestedSmall + ' ' + notTested + ' Flaky' };
  if (skipped > 0)       return { cls: 'skipped',    html: ICONS.notTestedSmall + ' ' + skipped + ' Skipped' };
  return                        { cls: 'pass',       html: ICONS.checkSmall + ' All Passed' };
}

function renderGroups() {
  var grid = document.getElementById('groups-grid');
  grid.innerHTML = '';
  var hasResults = false;

  Object.keys(DATA.groups).forEach(function (groupName) {
    var group    = DATA.groups[groupName];
    var filtered = getFilteredTopGroupTests(groupName);
    if (!filtered.length) return;

    hasResults = true;
    var failed = 0, notTested = 0, skipped = 0;
    filtered.forEach(function (t) {
      if (t.overall_status === 'fail')            failed++;
      else if (t.overall_status === 'flaky') notTested++;
      else if (t.overall_status === 'skipped')    skipped++;
    });

    var status = statusBadgeFor(failed, notTested, skipped);
    var subCount = Object.keys(group.subgroups).length;
    var hasNesting = subCount > 1 || (subCount === 1 && Object.keys(group.subgroups)[0] !== '');
    var subHint = hasNesting ? '<div class="group-meta">' + ICONS.file + ' ' + subCount + ' folder' + (subCount === 1 ? '' : 's') + '</div>' : '';

    var card = document.createElement('div');
    card.className = 'group-card';
    card.onclick = function () { openGroup(groupName); };
    card.innerHTML =
      '<div class="group-name">' + escapeHtml(group.name) + '</div>' +
      (group.group_id ? '<div class="group-id">' + group.group_id + '</div>' : '') +
      subHint +
      '<div class="group-meta">' + ICONS.time + ' ' + group.duration + '</div>' +
      '<div class="group-status ' + status.cls + '">' + status.html + '</div>' +
      '<div class="badge">' + filtered.length + '</div>';
    grid.appendChild(card);
  });

  if (!hasResults) {
    var label;
    if (activeStatusFilter === 'fail')            label = 'No failed tests found';
    else if (activeStatusFilter === 'pass')       label = 'No passed tests found';
    else if (activeStatusFilter === 'flaky')      label = 'No flaky tests';
    else if (document.getElementById('search').value)
      label = 'No tests matching "' + escapeHtml(document.getElementById('search').value) + '"';
    else
      label = 'No test results published yet.';
    grid.innerHTML =
      '<div style="grid-column:1/-1;text-align:center;padding:60px 20px;color:var(--text-secondary)">' +
        '<div style="font-size:48px;margin-bottom:16px;opacity:.4">📋</div>' +
        '<div style="font-size:16px;font-weight:600;margin-bottom:6px">' + label + '</div>' +
        '<div style="font-size:13px;opacity:.7">' +
          (activeStatusFilter ? 'Click the filter again to clear it' : '') +
        '</div>' +
      '</div>';
  }
}


/* ── Group Modal ── */

function openGroup(name) {
  var group = DATA.groups[name];
  if (!group) return;
  var subNames = Object.keys(group.subgroups);
  var hasNesting = subNames.length > 1 || (subNames.length === 1 && subNames[0] !== '');
  if (hasNesting) {
    openSubgroupList(name);
  } else {
    openTestList(name, subNames[0] || '');
  }
}

function openSubgroupList(topName) {
  var group = DATA.groups[topName];
  if (!group) return;
  modalContext = { top: topName, sub: null };

  document.getElementById('modal-title').innerHTML = escapeHtml(group.name);
  document.getElementById('modal-meta').innerHTML =
    (group.group_id ? '<span class="modal-id">' + escapeHtml(group.group_id) + '</span>' : '') +
    ICONS.time + ' ' + group.duration +
    ' &middot; ' + Object.keys(group.subgroups).length + ' folders' +
    ' &middot; ' + group.total + ' tests';

  var body = document.getElementById('modal-body');
  body.innerHTML = '';

  var subgrid = document.createElement('div');
  subgrid.className = 'subgroups-grid';

  Object.keys(group.subgroups).sort(function (a, b) {
    var sa = group.subgroups[a].group_id || a;
    var sb = group.subgroups[b].group_id || b;
    return sa.localeCompare(sb, undefined, { numeric: true });
  }).forEach(function (subName) {
    var filtered = getFilteredSubgroupTests(topName, subName);
    if (!filtered.length) return;
    var sg = group.subgroups[subName];
    var failed = 0, notTested = 0, skipped = 0;
    filtered.forEach(function (t) {
      if (t.overall_status === 'fail')            failed++;
      else if (t.overall_status === 'flaky') notTested++;
      else if (t.overall_status === 'skipped')    skipped++;
    });
    var status = statusBadgeFor(failed, notTested, skipped);

    var card = document.createElement('div');
    card.className = 'group-card subgroup-card';
    card.onclick = function () { openTestList(topName, subName); };
    card.innerHTML =
      '<div class="group-name">' + escapeHtml(sg.name || '(root)') + '</div>' +
      (sg.group_id ? '<div class="group-id">' + escapeHtml(sg.group_id) + '</div>' : '') +
      '<div class="group-meta">' + ICONS.time + ' ' + sg.duration + '</div>' +
      '<div class="group-status ' + status.cls + '">' + status.html + '</div>' +
      '<div class="badge">' + filtered.length + '</div>';
    subgrid.appendChild(card);
  });

  body.appendChild(subgrid);
  document.getElementById('modal-overlay').classList.add('active');
  document.body.style.overflow = 'hidden';
}

function escapeHtml(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function openTestList(topName, subName) {
  var group = DATA.groups[topName];
  if (!group) return;
  var sub = group.subgroups[subName];
  if (!sub) return;
  var tests = getFilteredSubgroupTests(topName, subName);
  if (!tests.length) return;

  modalContext = { top: topName, sub: subName };

  var subNames = Object.keys(group.subgroups);
  var hasNesting = subNames.length > 1 || (subNames.length === 1 && subNames[0] !== '');
  var displayName = hasNesting ? group.name + ' / ' + (sub.name || '(root)') : group.name;
  var displayId   = sub.group_id || group.group_id || '';
  var backBtn = hasNesting
    ? '<button class="modal-back" onclick="openSubgroupList(\'' + topName.replace(/'/g, "\\'") + '\')" title="Back to folders">&larr;</button>'
    : '';

  var passed = 0, failed = 0, notTested = 0, skipped = 0;
  tests.forEach(function (t) {
    if (t.overall_status === 'pass')            passed++;
    else if (t.overall_status === 'fail')       failed++;
    else if (t.overall_status === 'flaky') notTested++;
      else if (t.overall_status === 'skipped')    skipped++;
  });

  var headerStatusClass, headerStatusText;
  if (failed > 0) {
    headerStatusClass = 'fail';
    headerStatusText  = failed + ' Failed';
  } else if (notTested > 0) {
    headerStatusClass = 'not-tested';
    headerStatusText  = notTested + ' Flaky';
  } else if (skipped > 0) {
    headerStatusClass = 'skipped';
    headerStatusText  = skipped + ' Skipped';
  } else {
    headerStatusClass = 'pass';
    headerStatusText  = 'All Passed';
  }

  document.getElementById('modal-title').innerHTML = backBtn + escapeHtml(displayName);
  document.getElementById('modal-meta').innerHTML =
    (displayId ? '<span class="modal-id">' + escapeHtml(displayId) + '</span>' : '') +
    ICONS.time + ' ' + sub.duration +
    ' <span class="group-status ' + headerStatusClass + '">' + headerStatusText + '</span> ' +
    tests.length + ' tests';

  var body = document.getElementById('modal-body');
  body.innerHTML = '';

  tests.forEach(function (test, idx) {
    var row = document.createElement('div');
    row.className = 'test-row';
    if (test.overall_status === 'not_tested') row.className += ' not-tested';
    row.id = 'test-row-' + idx;

    var badgeLabel, badgeClass;
    if (test.overall_status === 'pass')            { badgeLabel = 'PASS';    badgeClass = 'pass'; }
    else if (test.overall_status === 'fail')       { badgeLabel = 'FAIL';    badgeClass = 'fail'; }
    else if (test.overall_status === 'skipped')    { badgeLabel = 'SKIPPED'; badgeClass = 'skipped'; }
    else if (test.overall_status === 'flaky')      { badgeLabel = 'FLAKY';   badgeClass = 'not-tested'; }
    else                                           { badgeLabel = 'UNKNOWN'; badgeClass = ''; }

    var detailHtml;
    if (test.overall_status === 'not_tested') {
      detailHtml =
        '<div class="test-description">' + test.test_description + '</div>' +
        (test.source_path
          ? '<div class="not-tested-path">' + ICONS.file + ' ' + test.source_path + '</div>'
          : '');
    } else {
      detailHtml = renderTestDetail(test);
    }

    var headerOnclick = test.overall_status === 'not_tested'
      ? ''
      : ' onclick="toggleTest(' + idx + ')"';
    var chevronHtml = test.overall_status === 'not_tested'
      ? ''
      : '<div class="test-chevron">' + ICONS.chevron + '</div>';
    var metaHtml = test.overall_status === 'not_tested'
      ? '<span style="color:#b8900f;font-weight:600">Not Tested</span>'
      : '<span style="display:flex;align-items:center;gap:4px">' + ICONS.time + ' ' + test.duration + '</span>' +
        '<span>' + formatTime(test.started_at) + '</span>';

    row.innerHTML =
      '<div class="test-row-header"' + headerOnclick + '>' +
        '<div class="test-badge ' + badgeClass + '">' + badgeLabel + '</div>' +
        '<div class="test-info">' +
          '<div class="name">' + escapeHtml(test.test_name) + '</div>' +
                  '</div>' +
        '<div class="test-meta">' + metaHtml + '</div>' +
        chevronHtml +
      '</div>' +
      '<div class="test-detail">' + detailHtml + '</div>';

    body.appendChild(row);
  });

  body.querySelectorAll('.shot-thumb').forEach(function (btn) {
    btn.addEventListener('click', function (e) {
      e.stopPropagation();
      openScreenshot(this.getAttribute('data-src'), this.getAttribute('data-cap'));
    });
  });
  body.querySelectorAll('.step-screenshot-btn').forEach(function (btn) {
    btn.addEventListener('click', function (e) {
      e.stopPropagation();
      openScreenshot(this.getAttribute('data-src'), this.getAttribute('data-cap'));
    });
  });
  body.querySelectorAll('.test-video-btn').forEach(function (btn) {
    btn.addEventListener('click', function (e) {
      e.stopPropagation();
      openVideo(this.getAttribute('data-video'));
    });
  });

  document.getElementById('modal-overlay').classList.add('active');
  document.body.style.overflow = 'hidden';
}

function renderTestDetail(test) {
  var checks = test.steps.filter(function (s) { return s.kind === 'check'; }).length;
  var html = '';
  if (test.test_description) html += '<div class="test-description">' + escapeHtml(test.test_description) + '</div>';
  html += '<div class="detail-meta">' +
    (test.file ? '<span class="detail-file">' + ICONS.file + ' ' + escapeHtml(test.file) + '</span>' : '') +
    (test.steps.length ? '<span>' + (test.steps.length - checks) + ' actions · ' + checks + ' checks</span>' : '') +
  '</div>';
  if (test.error) {
    html += '<div class="detail-label">' + (test.overall_status === 'flaky' ? 'First attempt failed with' : 'Failed with') + '</div>' +
      '<pre class="detail-error">' + escapeHtml(test.error) + '</pre>';
  }
  if (test.shots.length) {
    html += '<div class="detail-label">Screenshots</div><div class="shot-list">' +
      test.shots.map(function (src, i) {
        var cap = test.test_name + (test.shots.length > 1 ? ' (' + (i + 1) + ')' : '');
        return '<button class="shot-thumb" data-src="' + escapeHtml(src) + '" data-cap="' + escapeHtml(cap) + '">' +
          '<img src="' + escapeHtml(src) + '" alt="Screenshot" loading="lazy"></button>';
      }).join('') + '</div>';
  }
  if (test.steps.length) {
    html += '<div class="detail-label">What it did</div><ol class="step-list">' +
      test.steps.map(function (s) {
        return '<li class="step-item ' + s.kind + (s.failed ? ' failed' : '') + '">' +
          '<span class="step-kind">' + (s.kind === 'check' ? 'CHECK' : s.kind === 'step' ? 'STEP' : 'ACTION') + '</span>' +
          '<div class="step-body">' +
            '<div class="step-title">' + escapeHtml(s.title) + (s.count > 1 ? ' <span class="step-count">×' + s.count + '</span>' : '') + '</div>' +
            (s.code ? '<code class="step-code">' + escapeHtml(s.code) + '</code>' : '') +
          '</div>' +
          '<span class="step-ms">' + (s.ms >= 1000 ? (s.ms / 1000).toFixed(1) + ' s' : s.ms + ' ms') + '</span>' +
        '</li>';
      }).join('') + '</ol>';
  } else if (test.overall_status !== 'skipped') {
    html += '<div class="detail-label">No step details in this run.</div>';
  }
  return html;
}

function closeModal() {
  document.getElementById('modal-overlay').classList.remove('active');
  document.body.style.overflow = '';
  modalContext = null;
}

function toggleTest(idx) {
  document.getElementById('test-row-' + idx).classList.toggle('open');
}


/* ── Screenshot Overlay ── */

function openScreenshot(src, caption) {
  document.getElementById('screenshot-img').src = src;
  document.getElementById('screenshot-caption').textContent = caption;
  document.getElementById('screenshot-overlay').classList.add('active');
}

function closeScreenshot() {
  document.getElementById('screenshot-overlay').classList.remove('active');
  document.getElementById('screenshot-img').src = '';
}


/* ── Video Overlay ── */

function openVideo(src) {
  var player = document.getElementById('video-player');
  player.src = src;
  player.playbackRate = 1;
  document.querySelectorAll('.video-controls button').forEach(function (b) { b.classList.remove('active'); });
  document.querySelectorAll('.video-controls button')[1].classList.add('active');
  document.getElementById('video-overlay').classList.add('active');
  player.play();
}

function closeVideo() {
  var player = document.getElementById('video-player');
  player.pause();
  player.src = '';
  document.getElementById('video-overlay').classList.remove('active');
}

function setSpeed(rate, btn) {
  document.getElementById('video-player').playbackRate = rate;
  document.querySelectorAll('.video-controls button').forEach(function (b) { b.classList.remove('active'); });
  btn.classList.add('active');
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
