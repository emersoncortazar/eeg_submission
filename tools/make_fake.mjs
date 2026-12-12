// Writes web/src/fake/capacity.json and plan.json. Placeholder numbers, clearly sample.
// Run: node tools/make_fake.mjs
import { writeFileSync } from 'node:fs'

const WEEKS = 12
const start = new Date(Date.UTC(2026, 11, 7))            // Monday, December 7, 2026
const weeks = Array.from({ length: WEEKS }, (_, i) =>
  new Date(start.getTime() + i * 7 * 864e5).toISOString().slice(0, 10))

// Free to sell for each chip across all sites, week by week.
const chips = {
  'T4':           { sites: ['Site 1', 'Site 3'], owned: 2400, free: [420, 418, 415, 410, 408, 405, 400, 398, 395, 390, 388, 385], arrivals: {} },
  'L4':           { sites: ['Site 1', 'Site 6'], owned: 3200, free: [610, 604, 600, 596, 590, 584, 580, 574, 570, 566, 562, 560], arrivals: {} },
  'L40S':         { sites: ['Site 2', 'Site 5'], owned: 4800, free: [96, 88, 80, 72, 64, 56, 48, 40, 30, 20, 8, 0], arrivals: {} },
  'RTX PRO 6000': { sites: ['Site 3', 'Site 6'], owned: 2400, free: [240, 236, 230, 226, 220, 216, 370, 364, 360, 354, 350, 344], arrivals: { 6: 160 } },
  'A100':         { sites: ['Site 5'],           owned: 3200, free: [0, 0, 0, 0, 0, 0, 180, 176, 170, 166, 160, 156], arrivals: {} },
  'H100':         { sites: ['Site 2', 'Site 4'], owned: 9600, free: [150, 140, 132, 124, 116, 108, 100, 92, 404, 396, 388, 380], arrivals: { 8: 320 } },
  'H200':         { sites: ['Site 4', 'Site 6'], owned: 8000, free: [212, 190, 160, 130, 100, 70, 45, 25, 10, 0, 0, 0], arrivals: {} },
  'B200':         { sites: ['Site 4'],           owned: 2400, free: [64, 64, 64, 56, 56, 56, 48, 48, 48, 40, 296, 296], arrivals: { 10: 256 } },
}

const rows = []
for (const [chip, c] of Object.entries(chips)) {
  c.sites.forEach((site, s) => {
    const share = c.sites.length === 1 ? 1 : (s === 0 ? 0.6 : 0.4)
    const owned = Math.round(c.owned * share / 8) * 8
    rows.push({ site, chip, weeks: weeks.map((week, i) => {
      const free = Math.round(c.free[i] * share)
      const down = 8, buffer = Math.round(owned * 0.02), held = i < 4 ? 16 : 8
      return { week, owned, sold: owned - free - down - buffer - held, held, down, buffer, free,
               fragmented: Math.min(free, 6) }
    }) })
  })
}
rows.sort((a, b) => a.site.localeCompare(b.site) || a.chip.localeCompare(b.chip))
writeFileSync('web/src/fake/capacity.json', JSON.stringify(
  { last_updated: '2026-12-12T15:04:00Z', is_sample: true, rows }, null, 1))

const fmt = d => new Date(d + 'T00:00:00Z').toLocaleDateString('en-US', { month: 'long', day: 'numeric', timeZone: 'UTC' })
const plan = Object.entries(chips).map(([chip, c]) => {
  const out = c.free.map((f, i) => {
    const spread = Math.round(Math.max(6, f * 0.12) * (1 + i / 6))   // range widens further out
    const expected = f === 0 && i > 0 && c.free[i - 1] > 0 ? -4 : f
    return { week: weeks[i], expected_free: expected, low: expected - spread, high: expected + spread,
             arrivals: c.arrivals[i] ?? 0 }
  })
  const first = c.free.findIndex((f, i) => f <= 0 && i > 0 && c.free[i - 1] > 0)
  return { chip, weeks: out, sell_out_week: first >= 0 ? weeks[first] : null }
})
const idle = p => p.weeks.reduce((n, w) => n + Math.max(0, w.expected_free), 0)
const push = [...plan].sort((a, b) => idle(b) - idle(a)).slice(0, 3)
  .map(p => ({ chip: p.chip, why: `About ${Math.round(idle(p) / WEEKS)} expected idle each week through February.` }))
const stop = plan.filter(p => p.sell_out_week).sort((a, b) => a.sell_out_week.localeCompare(b.sell_out_week))
  .map(p => ({ chip: p.chip, why: `Expected to sell out the week of ${fmt(p.sell_out_week)}.` }))
writeFileSync('web/src/fake/plan.json', JSON.stringify({
  last_updated: '2026-12-12T15:04:00Z', is_sample: true, chips: plan, push, stop_promising: stop,
  by_partner: [
    { partner: 'Partner A (sample)', open_gpus: 128, expected_gpus: 77 },
    { partner: 'Partner C (sample)', open_gpus: 41, expected_gpus: 22 },
    { partner: 'Partner D (sample)', open_gpus: 64, expected_gpus: 19 },
  ] }, null, 1))
console.log('wrote capacity.json', rows.length, 'rows; plan.json', plan.length, 'chips')
