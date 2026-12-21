// Turns the last run (reports/results.json) into the public dashboard data and, with --push,
// commits it to the `results` branch that devcoon-io.github.io/suter reads.
// Titles, statuses, durations, redacted steps and errors, and UI screenshots go out: the repo is public.
// Usage: node tools/publish-dashboard.mjs [--push]
import { execFileSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { stepKey } from './steps-reporter.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const repo = path.resolve(root, '..');
const REMOTE = process.env.DASHBOARD_REMOTE ?? 'https://github.com/devcoon-io/suter.git';
const BRANCH = 'results';
const KEEP_RUNS = 40;

const PROJECT = { health: 'Health', api: 'API', ui: 'UI' };
const STATUS = { expected: 'pass', flaky: 'flaky', unexpected: 'fail', skipped: 'skipped' };

function redact(text) {
  return String(text ?? '')
    .replace(/\u001b\[[0-9;]*m/g, '')
    .replace(/eyJ[\w-]+\.[\w-]+\.[\w-]+/g, '[token]')
    .replace(/[\w.+-]+@[\w-]+\.[\w.]+/g, '[email]')
    .replace(/\b[a-f0-9]{32,}\b/gi, '[hex]')
    .replace(/((?:password|token|secret|authorization)\W{1,4})\S+/gi, '$1[redacted]');
}

function stepTitle(step) {
  if (/password|secret|totp/i.test(step.title + step.code)) return '[redacted]';
  // Typed values can be anything; keep only the action and its target.
  return redact(step.title.replace(/^(Fill|Type|Press sequentially|Set input files)\s+"(?:[^"\\]|\\.)*"/i, '$1'));
}

// Same request repeated in a row (e.g. one per device) becomes one line with a count.
function collapse(steps) {
  const out = [];
  for (const st of steps) {
    const title = stepTitle(st).replace(/\b[a-f0-9]{24}\b/g, ':id');
    const code = /password|secret|totp/i.test(st.code) || /this\.ctx\.fetch/.test(st.code) ? '' : st.code;
    const prev = out[out.length - 1];
    if (prev && prev.title === title && prev.code === code && !st.failed && !prev.failed) {
      prev.count = (prev.count ?? 1) + 1;
      prev.ms += st.ms;
      continue;
    }
    out.push({ title, kind: st.category === 'expect' ? 'check' : st.category === 'test.step' ? 'step' : 'action', ms: st.ms, failed: st.failed, code, at: st.at });
  }
  return out;
}

function firstLines(text, lines = 4, chars = 500) {
  const out = redact(text).split('\n').map((l) => l.trimEnd()).filter(Boolean).slice(0, lines).join('\n');
  return out.length > chars ? out.slice(0, chars) + '...' : out;
}

function area(file) {
  const base = path.basename(file).replace(/\.spec\.ts$/, '');
  const upper = new Set(['api', 'crm', 'pdf', 'ui']);
  return base.split('-').map((w) => (upper.has(w) ? w.toUpperCase() : w[0].toUpperCase() + w.slice(1))).join(' ');
}

function collect(suite, file, prefix, out) {
  const f = suite.file ?? file;
  const p = suite.title && suite.title !== f && !suite.title.endsWith('.spec.ts') ? [...prefix, suite.title] : prefix;
  for (const spec of suite.specs ?? []) {
    for (const t of spec.tests ?? []) {
      const results = t.results ?? [];
      const last = results[results.length - 1] ?? {};
      const err = results.map((r) => r.error?.message ?? r.errors?.[0]?.message).filter(Boolean).pop();
      const skip = (t.annotations ?? []).find((a) => a.type === 'skip' || a.type === 'fixme');
      const rec = stepsByKey[stepKey(t.projectName, f, spec.line, spec.column)] ?? {};
      const notes = [...(t.annotations ?? []), ...results.flatMap((r) => r.annotations ?? [])];
      const desc = notes.find((a) => a.type === 'description');
      out.push({
        project: PROJECT[t.projectName] ?? t.projectName,
        area: area(f),
        title: [...p, spec.title].join(' / ').replace(/\s*@\w+/g, '').trim(),
        smoke: /@smoke/.test(spec.title) || (spec.tags ?? []).includes('@smoke'),
        status: STATUS[t.status] ?? 'fail',
        duration_ms: results.reduce((s, r) => s + (r.duration ?? 0), 0),
        started: last.startTime ?? null,
        file: rec.file ?? `${f}:${spec.line}`,
        steps: collapse(rec.steps ?? []),
        shots: rec.screenshots ?? [],
        error: t.status === 'unexpected' || t.status === 'flaky' ? firstLines(err, 14, 2500) : '',
        description: redact(desc?.description ?? ''),
        notes: [...new Set(notes.filter((a) => !['description', 'skip', 'fixme'].includes(a.type))
          .map((a) => `${a.type}: ${redact(a.description ?? '')}`))],
        skip_reason: t.status === 'skipped' ? redact(skip?.description ?? '') : '',
      });
    }
  }
  for (const s of suite.suites ?? []) collect(s, f, p, out);
}

const stepsFile = path.join(root, 'reports/steps.json');
const stepsByKey = existsSync(stepsFile) ? JSON.parse(readFileSync(stepsFile, 'utf8')) : {};
const report = JSON.parse(readFileSync(path.join(root, 'reports/results.json'), 'utf8'));
const tests = [];
for (const s of report.suites ?? []) collect(s, s.file, [], tests);
const count = (st) => tests.filter((t) => t.status === st).length;
const run = {
  started: report.stats?.startTime ?? null,
  duration_ms: Math.round(report.stats?.duration ?? 0),
  workers: report.config?.metadata?.actualWorkers ?? report.config?.workers ?? null,
  summary: { total: tests.length, passed: count('pass'), flaky: count('flaky'), failed: count('fail'), skipped: count('skipped') },
};
const data = { generated_at: new Date().toISOString(), ...run, tests };
console.log(`dashboard: ${run.summary.total} tests, ${run.summary.passed} passed, ${run.summary.flaky} flaky, ` +
  `${run.summary.failed} failed, ${run.summary.skipped} skipped`);

// Screenshots become small JPEGs under shots/ next to dashboard.json.
function copyShots(dir) {
  rmSync(path.join(dir, 'shots'), { recursive: true, force: true });
  mkdirSync(path.join(dir, 'shots'));
  let n = 0;
  for (const t of tests) {
    t.shots = t.shots.filter(existsSync).map((src) => {
      const name = `shots/${++n}.jpg`;
      try {
        execFileSync('sips', ['-s', 'format', 'jpeg', '-s', 'formatOptions', '60', '--resampleWidth', '1200', src, '--out', path.join(dir, name)], { stdio: 'ignore' });
        return name;
      } catch {
        copyFileSync(src, path.join(dir, name.replace('.jpg', '.png')));
        return name.replace('.jpg', '.png');
      }
    });
  }
}

if (!process.argv.includes('--push')) {
  copyShots(path.join(repo, 'docs'));
  writeFileSync(path.join(repo, 'docs/dashboard.json'), JSON.stringify(data, null, 1));
  console.log('wrote docs/dashboard.json (local preview only, git ignored)');
  process.exit(0);
}

const git = (cwd, ...args) => execFileSync('git', args, { cwd, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }).trim();
const dir = mkdtempSync(path.join(tmpdir(), 'suter-results-'));
try {
  let exists = true;
  try { git(repo, 'fetch', '-q', REMOTE, `${BRANCH}:refs/remotes/dashboard/${BRANCH}`); } catch { exists = false; }
  if (exists) git(repo, 'worktree', 'add', '-q', '--detach', dir, `refs/remotes/dashboard/${BRANCH}`);
  else { git(repo, 'worktree', 'add', '-q', '--detach', dir); git(dir, 'checkout', '-q', '--orphan', 'tmp-results'); git(dir, 'rm', '-rqf', '.'); }

  const histFile = path.join(dir, 'history.json');
  const history = existsSync(histFile) ? JSON.parse(readFileSync(histFile, 'utf8')) : [];
  // One commit per publish, replacing the last, so old screenshots don't pile up in the repo.
  if (exists) { git(dir, 'checkout', '-q', '--orphan', 'tmp-results'); git(dir, 'rm', '-rqf', '.'); }
  copyShots(dir);
  history.unshift(run);
  writeFileSync(histFile, JSON.stringify(history.slice(0, KEEP_RUNS), null, 1));
  writeFileSync(path.join(dir, 'dashboard.json'), JSON.stringify(data, null, 1));
  git(dir, 'add', 'dashboard.json', 'history.json', 'shots');
  const s = run.summary;
  git(dir, 'commit', '-q', '-m', `Results ${run.started ?? data.generated_at}: ${s.passed} passed, ${s.failed} failed, ${s.skipped} skipped`);
  git(dir, 'push', '-q', '--force', REMOTE, `HEAD:refs/heads/${BRANCH}`);
  console.log(`pushed to ${BRANCH}`);
} finally {
  try { git(repo, 'worktree', 'remove', '--force', dir); } catch { rmSync(dir, { recursive: true, force: true }); }
  try { git(repo, 'branch', '-D', 'tmp-results'); } catch {}
}
