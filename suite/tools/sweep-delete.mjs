// Deletes the approved rows of a sweep CSV: not in Abacus, no heaters on site, created before a date.
// Every project is re-checked live before its delete. Dry run unless --apply.
// Usage: node tools/sweep-delete.mjs reports/sweep-2026-12-15.csv 2026-12-01 [--apply]
import fs from 'fs';
const API = 'https://st.sutertechnologies.com/api';
const [csvPath, before] = process.argv.slice(2);
const apply = process.argv.includes('--apply');
const QA_NAME = /, (QA[ _]|Test_|QAB?\d|S\d{4}V_)/;

const kyiv = Number(new Date().toLocaleString('en-GB', { timeZone: 'Europe/Kyiv', hour: '2-digit', hour12: false }));
if (kyiv < 6) throw new Error('no staging writes before 06:00 Kyiv');

const rows = fs.readFileSync(csvPath, 'utf8').trim().split('\n');
const head = rows.shift().split(',').map((x) => x.slice(1, -1));
const recs = rows
  .map((l) => Object.fromEntries(l.match(/"((?:[^"]|"")*)"/g).map((x, i) => [head[i], x.slice(1, -1).replace(/""/g, '"')])))
  .filter((r) => !r.in_abacus && !r.heaters_on_site && r.created < before);

const sessions = JSON.parse(fs.readFileSync('.auth/sessions.json', 'utf8'));
const su = (Array.isArray(sessions) ? sessions : Object.values(sessions)).find((x) => x.role === 'super_user');
const h = (t) => ({ Authorization: 'Bearer ' + t, Accept: 'application/json', 'Content-Type': 'application/json' });
const call = async (t, method, p) => {
  const r = await fetch(`${API}/${p}`, { method, headers: h(t) });
  const text = await r.text();
  return { status: r.status, json: text ? JSON.parse(text) : null };
};
const companies = (await call(su.token, 'GET', 'companies')).json;
const log = [['tenant', 'id', 'result', 'name']];
const tally = {};

for (const alias of [...new Set(recs.map((r) => r.tenant))]) {
  const c = companies.find((x) => x.alias === alias);
  const t = (await (await fetch(`${API}/reLogin`, { method: 'POST', headers: h(su.token), body: JSON.stringify({ companyId: c._id }) })).json()).token;
  const held = new Set();
  for (const heater of (await call(t, 'GET', 'heaters')).json) {
    for (const p of (await call(t, 'GET', `devicePeriods/heaters/${heater._id}`)).json) if (!p.to && p.project?._id) held.add(p.project._id);
  }
  const mine = recs.filter((r) => r.tenant === alias);
  const queue = [...mine];
  const worker = async () => {
    for (let r; (r = queue.shift()); ) {
      const p = (await call(t, 'GET', `project?id=${r.id}`)).json;
      let result;
      if (!p?._id) result = 'skip: not found';
      else if (String(p.companyId) !== String(c._id)) result = 'skip: other tenant';
      else if (!QA_NAME.test(p.name) || p.name !== r.name) result = 'skip: name changed';
      else if (p.abacusId) result = 'skip: now in Abacus';
      else if (held.has(p._id)) result = 'skip: heater on site';
      else if (!apply) result = 'would delete';
      else {
        const d = await call(t, 'DELETE', `project/${p._id}`);
        result = d.status === 200 ? 'deleted' : `error ${d.status}`;
      }
      tally[result] = (tally[result] ?? 0) + 1;
      log.push([alias, r.id, result, r.name]);
    }
  };
  await Promise.all(Array.from({ length: 4 }, worker));
  console.log(alias, mine.length, JSON.stringify(tally));
}
const out = csvPath.replace(/\.csv$/, apply ? '-deleted.csv' : '-dryrun.csv');
fs.writeFileSync(out, log.map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(',')).join('\n') + '\n');
console.log(`${recs.length} rows, ${JSON.stringify(tally)} -> ${out}`);
