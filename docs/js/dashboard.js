/**
 * Suter Test Dashboard — Main Application
 *
 * Loads artifacts-index.json, then fetches each test's JSON file,
 * groups them by test_group, and renders the dashboard.
 */

var DATA = null;
var activeStatusFilter = null;
var modalContext = null; // { top, sub } — tracks current modal drill-down

function splitGroupLabel(label) {
  if (!label) return { top: 'Ungrouped', sub: '' };
  var idx = label.indexOf(' - ');
  if (idx !== -1) {
    return { top: label.slice(0, idx), sub: label.slice(idx + 3) };
  }
  var paren = label.match(/^(.+?)\s*\(([^)]+)\)\s*$/);
  if (paren) {
    return { top: paren[1].trim(), sub: paren[2].trim() };
  }
  return { top: label, sub: '' };
}

/* ── Bootstrap ── */

async function init() {
  startClocks();
  setupEventListeners();

  // Show loading state
  document.getElementById('groups-grid').innerHTML =
    '<div style="grid-column:1/-1;text-align:center;padding:60px 20px;color:var(--text-secondary)">' +
      '<div style="font-size:32px;margin-bottom:12px;opacity:.4">⏳</div>' +
      '<div style="font-size:15px;font-weight:600">Loading test results...</div>' +
    '</div>';

  try {
    DATA = await loadAllData();
    renderStats();
    renderGroups();
  } catch (err) {
    console.error('Dashboard load error:', err);
    showLoadError(err);
  }
}

async function loadAllData() {
  // Fetch the index
  const indexRes = await fetch('artifacts-index.json');
  if (!indexRes.ok) throw new Error(`Could not load artifacts-index.json (${indexRes.status})`);
  const index = await indexRes.json();
  console.log('Index loaded:', index.folders.length, 'folders');

  const groups = {};
  const allTests = [];
  let latestTime = '';

  // Fetch each test JSON in parallel
  const fetches = index.folders.map(async folder => {
    if (!folder.json_file) return null;
    try {
      const res = await fetch(`artifacts/${folder.name}/${folder.json_file}`);
      if (!res.ok) return null;
      const data = await res.json();
      if (!data.test_name || !data.steps) return null;

      const group = data.test_group || 'Ungrouped';
      const videoPath = folder.video_file
        ? `artifacts/${folder.name}/videos/${folder.video_file}`
        : null;

      const test = {
        test_name:        data.test_name,
        test_description: data.test_description || '',
        test_case_id:     data.test_case_id || data.test_case_number || '',
        test_group:       group,
        test_slug:        folder.name,
        started_at:       data.started_at || '',
        duration:         data.duration || '',
        overall_status:   data.overall_status || 'unknown',
        environment:      data.environment || '',
        jira_link:        data.jira_link || '',
        steps:            (data.steps || []).map(s => ({
          step:       s.step,
          status:     s.status,
          screenshot: s.screenshot
            ? `artifacts/${folder.name}/screenshots/${s.screenshot.split('/').pop()}`
            : null,
          details: s.details || '',
        })),
        video: videoPath,
      };

      return { test, group };
    } catch {
      return null;
    }
  });

  const results = await Promise.all(fetches);

  function ensureSubgroup(topName, subName) {
    if (!groups[topName]) {
      groups[topName] = { name: topName, subgroups: {}, total_duration_sec: 0 };
    }
    if (!groups[topName].subgroups[subName]) {
      groups[topName].subgroups[subName] = { name: subName, tests: [], total_duration_sec: 0 };
    }
    return groups[topName];
  }

  results.forEach(r => {
    if (!r) return;
    const { test, group } = r;
    allTests.push(test);
    if (test.started_at && test.started_at > latestTime) latestTime = test.started_at;

    const { top, sub } = splitGroupLabel(group);
    const topGroup = ensureSubgroup(top, sub);
    topGroup.subgroups[sub].tests.push(test);

    // Parse duration
    const parts = (test.duration || '').split(' ');
    try {
      const hrs  = parseInt(parts[0]) || 0;
      const mins = parseInt(parts[2]) || 0;
      const secs = parseInt(parts[4]) || 0;
      const dur  = hrs * 3600 + mins * 60 + secs;
      topGroup.subgroups[sub].total_duration_sec += dur;
      topGroup.total_duration_sec += dur;
    } catch {}
  });

  // Distribute not_tested entries into their (top, sub) bucket
  const notTestedList = Array.isArray(index.not_tested) ? index.not_tested : [];
  notTestedList.forEach(nt => {
    const label = nt.test_group || 'Ungrouped';
    const { top, sub } = splitGroupLabel(label);
    ensureSubgroup(top, sub);
    const stub = {
      test_name:        nt.test_name || nt.test_slug || nt.test_case_id || 'Unknown test',
      test_description: 'No artifact found for this test — it has not been run yet.',
      test_case_id:     nt.test_case_id || '',
      test_group:       label,
      test_slug:        nt.test_slug || '',
      source_path:      nt.source_path || '',
      started_at:       '',
      duration:         '',
      overall_status:   'not_tested',
      environment:      '',
      steps:            [],
      video:            null,
    };
    groups[top].subgroups[sub].tests.push(stub);
  });

  const passed     = allTests.filter(t => t.overall_status === 'pass').length;
  const failed     = allTests.filter(t => t.overall_status === 'fail').length;
  const notTested  = notTestedList.length;
  const expectedTotal = Math.max(
    typeof index.expected_total === 'number' ? index.expected_total : 0,
    allTests.length + notTested
  );
  const totalSec   = Object.values(groups).reduce((s, g) => s + g.total_duration_sec, 0);

  let latestIso = '';
  if (latestTime) {
    try {
      const dt = new Date(latestTime.replace(' UTC', 'Z').replace(' ', 'T'));
      latestIso = dt.toISOString();
    } catch {}
  }

  function summarize(tests) {
    const passed     = tests.filter(t => t.overall_status === 'pass').length;
    const failed     = tests.filter(t => t.overall_status === 'fail').length;
    const not_tested = tests.filter(t => t.overall_status === 'not_tested').length;
    let status;
    if (failed > 0)         status = `${failed} Failed`;
    else if (not_tested > 0) status = `${not_tested} Not Tested`;
    else                     status = 'All Passed';
    return { passed, failed, not_tested, status };
  }

  // Build nested group summaries: top-level groups → subgroups → tests
  const groupData = {};
  Object.keys(groups).sort().forEach(gname => {
    const g = groups[gname];
    const subNames = Object.keys(g.subgroups).sort();
    const allTestsForTop = subNames.flatMap(sn => g.subgroups[sn].tests);

    // Top-level id: take everything before the first dot of any test id (e.g. "1" from "1.01.001")
    let topId = '';
    for (const t of allTestsForTop) {
      if (t.test_case_id && t.test_case_id.includes('.')) {
        topId = t.test_case_id.substring(0, t.test_case_id.indexOf('.'));
        break;
      }
    }

    const subgroupData = {};
    subNames.forEach(sname => {
      const sg = g.subgroups[sname];
      // Subgroup id: full id minus last segment (e.g. "1.01" from "1.01.001")
      let subId = '';
      for (const t of sg.tests) {
        if (t.test_case_id && t.test_case_id.includes('.')) {
          subId = t.test_case_id.substring(0, t.test_case_id.lastIndexOf('.'));
          break;
        }
      }
      const sStats = summarize(sg.tests);
      subgroupData[sname] = {
        name:       sname,
        group_id:   subId,
        total:      sg.tests.length,
        passed:     sStats.passed,
        failed:     sStats.failed,
        not_tested: sStats.not_tested,
        duration:   formatDuration(sg.total_duration_sec),
        status:     sStats.status,
        tests:      sg.tests,
      };
    });

    const tStats = summarize(allTestsForTop);
    groupData[gname] = {
      name:       gname,
      group_id:   topId,
      total:      allTestsForTop.length,
      passed:     tStats.passed,
      failed:     tStats.failed,
      not_tested: tStats.not_tested,
      duration:   formatDuration(g.total_duration_sec),
      status:     tStats.status,
      subgroups:  subgroupData,
    };
  });

  return {
    total_tests:     expectedTotal,
    ran:             allTests.length,
    passed,
    failed,
    not_tested:      notTested,
    total_duration:  formatDuration(totalSec),
    latest_time_iso: latestIso,
    groups:          groupData,
  };
}

function showLoadError(err) {
  document.getElementById('groups-grid').innerHTML =
    '<div style="grid-column:1/-1;text-align:center;padding:60px 20px;color:var(--text-secondary)">' +
      '<div style="font-size:48px;margin-bottom:16px;opacity:.4">⚠️</div>' +
      '<div style="font-size:16px;font-weight:600;margin-bottom:6px">Could not load test data</div>' +
      '<div style="font-size:13px;opacity:.7">' + err.message + '</div>' +
      '<div style="font-size:12px;margin-top:8px;opacity:.5">Run: node docs/generate-artifacts-index.js</div>' +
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
  var npct = d.total_tests > 0 ? Math.round(d.not_tested / d.total_tests * 100) : 0;
  var a = activeStatusFilter;
  function ac(s) { return a === s ? ' active' : ''; }

  document.getElementById('stats').innerHTML =
    '<div class="stat-card' + ac(null) + '" onclick="setStatusFilter(null)">' +
      '<div class="stat-label">' + ICONS.total + ' Total Tests</div>' +
      '<div class="stat-value">' + d.total_tests + '</div>' +
      '<div class="stat-sub">' + d.ran + ' run</div>' +
      '<div class="stat-bar"><div class="stat-bar-fill" style="width:100%;background:linear-gradient(90deg,#ed5d2e,#c84818)"></div></div>' +
    '</div>' +
    '<div class="stat-card' + ac('pass') + '" onclick="setStatusFilter(\'pass\')">' +
      '<div class="stat-label">' + ICONS.pass + ' Passed</div>' +
      '<div class="stat-value" style="color:#157f54">' + d.passed + '</div>' +
      '<div class="stat-sub">' + pct + '%</div>' +
      '<div class="stat-bar"><div class="stat-bar-fill" style="width:' + pct + '%;background:linear-gradient(90deg,#1f9d6b,#157f54)"></div></div>' +
    '</div>' +
    '<div class="stat-card' + ac('fail') + '" onclick="setStatusFilter(\'fail\')">' +
      '<div class="stat-label">' + ICONS.fail + ' Failed</div>' +
      '<div class="stat-value" style="color:#d64545">' + d.failed + '</div>' +
      '<div class="stat-sub">' + fpct + '%</div>' +
      '<div class="stat-bar"><div class="stat-bar-fill" style="width:' + fpct + '%;background:linear-gradient(90deg,#d64545,#b03434)"></div></div>' +
    '</div>' +
    '<div class="stat-card' + ac('not_tested') + '" onclick="setStatusFilter(\'not_tested\')">' +
      '<div class="stat-label">' + ICONS.notTested + ' Not Tested</div>' +
      '<div class="stat-value" style="color:#d68a1f">' + d.not_tested + '</div>' +
      '<div class="stat-sub">' + npct + '%</div>' +
      '<div class="stat-bar"><div class="stat-bar-fill" style="width:' + npct + '%;background:linear-gradient(90deg,#e8b455,#d68a1f)"></div></div>' +
    '</div>' +
    '<div class="stat-card">' +
      '<div class="stat-label">' + ICONS.clock + ' Total Runtime</div>' +
      '<div class="stat-value" style="font-size:22px">' + d.total_duration + '</div>' +
      '<div class="stat-sub">all tests</div>' +
    '</div>';
}


/* ── Groups Grid ── */

function statusBadgeFor(failed, notTested) {
  if (failed > 0)        return { cls: 'fail',       html: ICONS.xSmall + ' ' + failed + ' Failed' };
  if (notTested > 0)     return { cls: 'not-tested', html: ICONS.notTestedSmall + ' ' + notTested + ' Not Tested' };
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
    var failed = 0, notTested = 0;
    filtered.forEach(function (t) {
      if (t.overall_status === 'fail')            failed++;
      else if (t.overall_status === 'not_tested') notTested++;
    });

    var status = statusBadgeFor(failed, notTested);
    var subCount = Object.keys(group.subgroups).length;
    var hasNesting = subCount > 1 || (subCount === 1 && Object.keys(group.subgroups)[0] !== '');
    var subHint = hasNesting ? '<div class="group-meta">' + ICONS.file + ' ' + subCount + ' folder' + (subCount === 1 ? '' : 's') + '</div>' : '';

    var card = document.createElement('div');
    card.className = 'group-card';
    card.onclick = function () { openGroup(groupName); };
    card.innerHTML =
      '<div class="group-name">' + group.name + '</div>' +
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
    else if (activeStatusFilter === 'not_tested') label = 'No untested tests — every expected test has run';
    else if (document.getElementById('search').value)
      label = 'No tests matching "' + document.getElementById('search').value + '"';
    else
      label = 'No test results available. Run tests and push artifacts.';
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
    var failed = 0, notTested = 0;
    filtered.forEach(function (t) {
      if (t.overall_status === 'fail')            failed++;
      else if (t.overall_status === 'not_tested') notTested++;
    });
    var status = statusBadgeFor(failed, notTested);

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

  var passed = 0, failed = 0, notTested = 0;
  tests.forEach(function (t) {
    if (t.overall_status === 'pass')            passed++;
    else if (t.overall_status === 'fail')       failed++;
    else if (t.overall_status === 'not_tested') notTested++;
  });

  var headerStatusClass, headerStatusText;
  if (failed > 0) {
    headerStatusClass = 'fail';
    headerStatusText  = failed + ' Failed';
  } else if (notTested > 0) {
    headerStatusClass = 'not-tested';
    headerStatusText  = notTested + ' Not Tested';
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
    else if (test.overall_status === 'not_tested') { badgeLabel = 'NOT RUN'; badgeClass = 'not-tested'; }
    else                                           { badgeLabel = 'UNKNOWN'; badgeClass = ''; }

    var detailHtml;
    if (test.overall_status === 'not_tested') {
      detailHtml =
        '<div class="test-description">' + test.test_description + '</div>' +
        (test.source_path
          ? '<div class="not-tested-path">' + ICONS.file + ' ' + test.source_path + '</div>'
          : '');
    } else {
      var stepsHtml = '';
      test.steps.forEach(function (step, si) {
        stepsHtml +=
          '<div class="step-row">' +
            '<div class="step-num ' + step.status + '">' + (si + 1) + '</div>' +
            '<div class="step-info">' +
              '<div class="step-name">' + step.step + '</div>' +
              (step.screenshot ? '<div class="step-has-screenshot">' + ICONS.camera + ' Screenshot captured</div>' : '') +
            '</div>' +
            (step.screenshot
              ? '<button class="step-screenshot-btn" data-src="' + step.screenshot + '" data-cap="' + step.step.replace(/"/g, '&quot;') + '">' + ICONS.image + ' View</button>'
              : '') +
          '</div>';
      });
      detailHtml =
        (test.video ? '<button class="test-video-btn" data-video="' + test.video + '">' + ICONS.play + ' Watch Video</button>' : '') +
        '<div class="test-description">' + test.test_description + '</div>' +
        stepsHtml;
    }

    var headerOnclick = test.overall_status === 'not_tested'
      ? ''
      : ' onclick="toggleTest(' + idx + ')"';
    var chevronHtml = test.overall_status === 'not_tested'
      ? ''
      : '<div class="test-chevron">' + ICONS.chevron + '</div>';
    var metaHtml = test.overall_status === 'not_tested'
      ? '<span style="color:#d68a1f;font-weight:600">Not Tested</span>'
      : '<span style="display:flex;align-items:center;gap:4px">' + ICONS.time + ' ' + test.duration + '</span>' +
        '<span>' + formatTime(test.started_at) + '</span>';

    // Extract the JIRA ticket id (e.g. "PHAI-1447") from a full URL or raw id.
    var jiraHtml = '';
    if (test.jira_link) {
      var m = String(test.jira_link).match(/PHAI-\d+/i);
      if (m) {
        var ticket = m[0].toUpperCase();
        var href = /^https?:\/\//i.test(test.jira_link)
          ? test.jira_link
          : 'https://insight-rx.atlassian.net/browse/' + ticket;
        jiraHtml =
          '<a class="jira-pill" href="' + href + '" target="_blank" rel="noopener"' +
          ' onclick="event.stopPropagation()" title="Open ' + ticket + ' in JIRA">' +
            '<span class="jira-pill__label">JIRA</span>' +
            '<span class="jira-pill__id">' + ticket + '</span>' +
          '</a>';
      }
    }

    row.innerHTML =
      '<div class="test-row-header"' + headerOnclick + '>' +
        '<div class="test-badge ' + badgeClass + '">' + badgeLabel + '</div>' +
        '<div class="test-info">' +
          '<div class="name">' + test.test_name + '</div>' +
          '<div class="id">' + test.test_case_id + '</div>' +
        '</div>' +
        jiraHtml +
        '<div class="test-meta">' + metaHtml + '</div>' +
        chevronHtml +
      '</div>' +
      '<div class="test-detail">' + detailHtml + '</div>';

    body.appendChild(row);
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
