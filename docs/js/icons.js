/**
 * Suter Test Dashboard — icons in the same style as the Workspace sidebar
 * (Lucide shapes, 1.5px stroke, currentColor).
 */

function icon(body, cls) {
  return '<svg class="ico' + (cls ? ' ' + cls : '') + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
    'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + body + '</svg>';
}

var ICONS = {
  total:    icon('<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>'),
  pass:     icon('<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>'),
  fail:     icon('<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>'),
  skipped:  icon('<circle cx="12" cy="12" r="10"/><path d="M8 12h8"/>'),
  flaky:    icon('<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>'),
  clock:    icon('<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>'),
  time:     icon('<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>', 'sm'),
  calendar: icon('<rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/>', 'sm'),
  chevron:  icon('<path d="m6 9 6 6 6-6"/>'),
  back:     icon('<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>'),
  close:    icon('<path d="M18 6 6 18"/><path d="m6 6 12 12"/>'),
  search:   icon('<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>'),
  folder:   icon('<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>', 'sm'),
  file:     icon('<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/>', 'sm'),
  info:     icon('<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>'),
  image:    icon('<rect width="18" height="18" x="3" y="3" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.09-3.09a2 2 0 0 0-2.82 0L6 21"/>'),
  list:     icon('<path d="M3 12h.01"/><path d="M3 18h.01"/><path d="M3 6h.01"/><path d="M8 12h13"/><path d="M8 18h13"/><path d="M8 6h13"/>'),
  globe:    icon('<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>', 'sm'),
  health:   icon('<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>'),
  api:      icon('<path d="m18 16 4-4-4-4"/><path d="m6 8-4 4 4 4"/><path d="m14.5 4-5 16"/>'),
  ui:       icon('<rect width="20" height="14" x="2" y="3" rx="2"/><path d="M8 21h8"/><path d="M12 17v4"/>'),
  play:     icon('<polygon points="6 3 20 12 6 21 6 3"/>', 'sm'),
};

ICONS.checkSmall     = icon('<path d="M20 6 9 17l-5-5"/>', 'sm');
ICONS.xSmall         = icon('<path d="M18 6 6 18"/><path d="m6 6 12 12"/>', 'sm');
ICONS.notTestedSmall = icon('<path d="M12 9v4"/><path d="M12 17h.01"/><circle cx="12" cy="12" r="10"/>', 'sm');
ICONS.minusSmall     = icon('<path d="M5 12h14"/>', 'sm');
ICONS.dotSmall       = icon('<circle cx="12" cy="12" r="3"/>', 'sm');
