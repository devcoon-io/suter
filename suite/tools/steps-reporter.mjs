// Records what each test did (actions and checks, with the source line that ran them) and its
// screenshots to reports/steps.json, for the dashboard. publish-dashboard.mjs redacts it.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';

const KEEP = new Set(['test.step', 'expect', 'pw:api']);
const MAX_STEPS = 120;

export function stepKey(project, file, line, column) {
  return `${project}|${path.basename(file)}|${line}|${column}`;
}

export default class StepsReporter {
  constructor(options = {}) {
    this.out = options.outputFile ?? 'reports/steps.json';
    this.tests = {};
    this.sources = new Map();
  }

  onBegin(config) {
    this.rootDir = config.rootDir;
  }

  sourceLine(loc) {
    if (!loc?.file || loc.file.includes('node_modules')) return '';
    if (!this.sources.has(loc.file)) {
      try { this.sources.set(loc.file, readFileSync(loc.file, 'utf8').split('\n')); } catch { this.sources.set(loc.file, []); }
    }
    return (this.sources.get(loc.file)[loc.line - 1] ?? '').trim().slice(0, 240);
  }

  flatten(steps, out) {
    for (const s of steps) {
      if (out.length >= MAX_STEPS) return;
      if (KEEP.has(s.category)) {
        out.push({
          title: s.title,
          category: s.category,
          ms: Math.round(s.duration),
          failed: !!s.error,
          code: this.sourceLine(s.location),
          at: s.location ? `${path.basename(s.location.file)}:${s.location.line}` : '',
        });
        if (s.category === 'test.step') this.flatten(s.steps ?? [], out);
      } else if (s.category !== 'hook' && s.category !== 'fixture') {
        this.flatten(s.steps ?? [], out);
      }
    }
  }

  onTestEnd(test, result) {
    const project = test.parent.project()?.name ?? '';
    const steps = [];
    this.flatten(result.steps, steps);
    const file = path.relative(path.dirname(this.rootDir), test.location.file);
    this.tests[stepKey(project, test.location.file, test.location.line, test.location.column)] = {
      file: `${file}:${test.location.line}`,
      retry: result.retry,
      steps,
      screenshots: result.attachments.filter((a) => a.contentType === 'image/png' && a.path).map((a) => a.path),
    };
  }

  onEnd() {
    mkdirSync(path.dirname(this.out), { recursive: true });
    writeFileSync(this.out, JSON.stringify(this.tests));
  }

  printsToStdio() {
    return false;
  }
}
