"""Utilization Planning (Projects > equalizer): read one equipment group's "Offered" row.

The tree renders every group's sub-rows (In Repair, Active, Ready, Ordered, Offered, ...) in DOM
order after the group header, even for collapsed groups (with empty cells). Taking the first
"Offered" row on the page therefore reads whichever group comes first: on SUR that became S 50,
whose collapsed Offered row is empty, so S 150 always read 0 (2026-10-26). Walk the rows, track the
group, and sum the day counts of that group's Offered row.
"""

SUB_ROWS = ["In Repair", "Active", "Ready", "Ordered", "Offered", "Inter Company (IC)", "Potential projects"]

_JS = r"""([group, subRows]) => {
  const nodes = [...document.querySelectorAll('div.mat-tree-node, mat-tree-node')];
  const label = n => {
    const s = n.querySelector('.node-name span');
    return ((s ? s.innerText : (n.innerText || '').split('\n')[0]) || '').replace(/\s+/g, ' ').trim();
  };
  let inGroup = false, found = false, total = 0, days = [];
  for (const n of nodes) {
    const name = label(n);
    if (name === group) { inGroup = true; continue; }
    if (!inGroup) continue;
    const isSub = subRows.includes(name);
    const isProjectRow = !isSub && name.includes(' - ');
    if (!isSub && !isProjectRow) break;          // next equipment group starts
    if (name === 'Offered') {
      found = true;
      days = [...n.querySelectorAll('.count-value')].map(e => parseInt((e.innerText || '').trim(), 10) || 0);
      total = days.reduce((a, b) => a + b, 0);
    }
  }
  return {found, total, days};
}"""


def offered_counts(page, group):
    """{found, total, days} for `group`'s Offered row. Sweeps the scroll area because the tree
    can leave groups unrendered while off-screen; keeps the reading where the row was found."""
    best = page.evaluate(_JS, [group, SUB_ROWS])
    if best.get("found"):
        return best
    try:
        page.mouse.move(430, 420)
    except Exception:
        pass
    for _ in range(16):
        try:
            page.mouse.wheel(0, 480)
        except Exception:
            pass
        page.wait_for_timeout(200)
        got = page.evaluate(_JS, [group, SUB_ROWS])
        if got.get("found"):
            return got
    return best
