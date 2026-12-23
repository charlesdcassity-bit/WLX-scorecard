// Run on https://wlx.goatcounter.com/?period-start=2026-12-23&period-end=<today> (signed in).
// Returns {"<path>": {"YYYY-MM-DD": visits}} for every counted path, days with visits only.
for (let i = 0; i < 40; i++) {
  const more = [...document.querySelectorAll('a')].find(a => a.textContent.trim() === 'Show more' && a.offsetParent && a.closest('.pages-list, .count-list, div')?.querySelector('tr[id*="/"]'));
  if (!more) break;
  const before = document.querySelectorAll('tr[id]').length;
  more.click();
  await new Promise(r => setTimeout(r, 1500));
  if (document.querySelectorAll('tr[id]').length === before) break;
}
const out = {};
for (const tr of document.querySelectorAll('tr[id*="/"]')) {
  const chart = tr.querySelector('[data-stats]');
  if (!chart) continue;
  const days = {};
  for (const d of JSON.parse(chart.dataset.stats)) if (d.daily) days[d.day] = d.daily;
  out[tr.id] = days;
}
JSON.stringify({ shown: document.querySelector('.pages-list h2, h2')?.textContent.replace(/\s+/g, ' ').trim(), paths: out })
