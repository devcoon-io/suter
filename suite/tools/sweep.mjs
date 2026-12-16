// Old QA data report per tenant. Read-only: it never deletes (deleting needs Roman's OK first).
// Usage: node tools/sweep.mjs [days=2] [SET,SUR,...] [--csv reports/sweep.csv]
import fs from 'fs';
const API = 'https://st.sutertechnologies.com/api';
const args = process.argv.slice(2);
const csvAt = args.indexOf('--csv');
const csvPath = csvAt >= 0 ? args.splice(csvAt, 2)[1] : null;
const days = Number(args[0] ?? 2);
const aliases = (args[1] ?? 'SET,SUR,SUD,HAG,HKU,E4R,EBR').split(',');
const PATTERNS = [
  ['QA name', /, QA[ _]/],
  ['Test_ stamp', /, Test_/],
  ['QA<ticket>', /, QAB?\d/],
  ['S<ticket>V_', /, S\d{4}V_/],
];
const matchOf = (name) => PATTERNS.find(([, re]) => re.test(name ?? ''))?.[0];
const sessions = JSON.parse(fs.readFileSync('.auth/sessions.json', 'utf8'));
const su = (Array.isArray(sessions) ? sessions : Object.values(sessions)).find((x) => x.role === 'super_user');
const h = (t) => ({ Authorization: 'Bearer ' + t, Accept: 'application/json', 'Content-Type': 'application/json' });
const get = async (t, p) => (await fetch(`${API}/${p}`, { headers: h(t) })).json();
const cutoff = Date.now() - days * 864e5;
const csv = [['tenant', 'id', 'state', 'created', 'pattern', 'heaters_on_site', 'name']];
const q = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
const companies = await get(su.token, 'companies');
for (const alias of aliases) {
  const c = companies.find((x) => x.alias === alias);
  if (!c) { console.log(alias, 'not found'); continue; }
  const t = (await (await fetch(`${API}/reLogin`, { method: 'POST', headers: h(su.token), body: JSON.stringify({ companyId: c._id }) })).json()).token;
  const projects = await get(t, 'projects');
  const old = projects.filter((p) => matchOf(p.name) && new Date(p.createdAt ?? p.updatedAt ?? 0).getTime() < cutoff);
  const onSite = new Map();
  for (const heater of await get(t, 'heaters')) {
    for (const p of await get(t, `devicePeriods/heaters/${heater._id}`)) {
      if (!p.to && p.project?._id) onSite.set(p.project._id, [...(onSite.get(p.project._id) ?? []), heater.serial]);
    }
  }
  const byState = {};
  old.forEach((p) => {
    byState[p.state] = (byState[p.state] ?? 0) + 1;
    csv.push([alias, p._id, p.state, (p.createdAt ?? '').slice(0, 10), matchOf(p.name), (onSite.get(p._id) ?? []).join(' '), p.name]);
  });
  const held = old.reduce((n, p) => n + (onSite.get(p._id)?.length ?? 0), 0);
  console.log(`${alias}: ${projects.length} projects, ${old.length} old QA (${JSON.stringify(byState)}), heaters held by them: ${held}`);
}
if (csvPath) {
  fs.writeFileSync(csvPath, csv.map((r) => r.map(q).join(',')).join('\n') + '\n');
  console.log(`wrote ${csv.length - 1} rows to ${csvPath}`);
}
