// Read-only load probe: how staging latency and throughput change with N concurrent clients.
// Usage: node tools/capacity.mjs 1,4,8,16 20   (levels, seconds per level). Needs a prior run's .auth/sessions.json.
import fs from 'fs';
const API = 'https://st.sutertechnologies.com/api/';
const token = JSON.parse(fs.readFileSync(new URL('../.auth/sessions.json', import.meta.url))).find((s) => s.role === 'super_user').token;
const paths = ['company', 'companies', 'heaters', 'dashboardCurrentProjects', 'projects'];
const levels = (process.argv[2] ?? '1,4,8,16').split(',').map(Number);
const secs = Number(process.argv[3] ?? 20);

async function one(path) {
  const t0 = performance.now();
  const r = await fetch(API + path, { headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' } });
  await r.arrayBuffer();
  return { ms: performance.now() - t0, ok: r.ok, status: r.status };
}

for (const path of paths) {
  const r = await one(path);
  console.log(`probe ${path}: ${r.status} ${r.ms.toFixed(0)} ms`);
}
for (const n of levels) {
  const lat = [];
  let errs = 0;
  const end = Date.now() + secs * 1000;
  await Promise.all(
    Array.from({ length: n }, async (_, w) => {
      let i = w;
      while (Date.now() < end) {
        const r = await one(paths[i++ % paths.length]).catch(() => ({ ok: false, ms: 0 }));
        if (!r.ok) errs++;
        else lat.push(r.ms);
      }
    })
  );
  lat.sort((a, b) => a - b);
  const p = (q) => lat[Math.floor(lat.length * q)]?.toFixed(0);
  console.log(`clients=${n} req/s=${(lat.length / secs).toFixed(1)} p50=${p(0.5)}ms p95=${p(0.95)}ms errors=${errs}`);
}
