// Brute-force search for two extra categorical series (peers, history) that stay apart from
// Hues 0-95 (danger red, overvalued orange, warn amber) and 160-270 (accent teal to undervalued blue) are excluded so a series never reads as a verdict.
// ink, accent, undervalued and overvalued under protan/deutan/tritan simulation. Usage: node search-series.mjs <theme.mjs> light|dark
import { pathToFileURL } from 'node:url'
const m = await import(pathToFileURL(process.argv[2]).href)
const th = process.argv[3] ?? 'light'
const P = (s) => m.parseColor(s)
const fixed = th === 'light'
  ? { text: 'oklch(0.206 0.012 95)', accent: 'oklch(0.488 0.083 178.1)', under: 'oklch(0.5 0.14 250)', over: 'oklch(0.52 0.14 48)', surface: 'oklch(1 0 0)' }
  : { text: 'oklch(0.958 0.004 95)', accent: 'oklch(0.777 0.063 178.1)', under: 'oklch(0.793 0.109 250)', over: 'oklch(0.798 0.135 55)', surface: 'oklch(0.215 0.005 95)' }
const MA = {
  protan: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
  deutan: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
  tritan: [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.3039]],
}
const sim = (c, k) => { if (k === 'n') return m.oklchToOklab(c); const l = m.oklabToLinearSrgb(m.oklchToOklab(c)).map((v) => Math.min(1, Math.max(0, v))); return m.linearSrgbToOklab(MA[k].map((r) => Math.max(0, Math.min(1, r[0] * l[0] + r[1] * l[1] + r[2] * l[2])))) }
const dE = (a, b) => Math.min(...['n', 'protan', 'deutan'].map((k) => { const A = sim(a, k), B = sim(b, k); return Math.hypot(A.L - B.L, A.a - B.a, A.b - B.b) * 100 }))
const base = ['text', 'accent', 'under', 'over'].map((k) => P(fixed[k]))
const cands = []
for (let L = 0.3; L <= 0.9; L += 0.02) for (let h = 0; h < 360; h += 10) if (!((h <= 95) || (h >= 160 && h <= 270))) for (const C of [0.04, 0.08, 0.12, 0.16]) {
  const c = m.fitGamut({ l: L, c: C, h })
  if (m.wcagRatio(c, P(fixed.surface)) < 3 || Math.abs(m.apcaLc(c, P(fixed.surface))) < 35) continue
  cands.push(c)
}
let best = [0]
for (let i = 0; i < cands.length; i++) {
  const a = cands[i], da = Math.min(...base.map((b) => dE(a, b)))
  if (da < best[0]) continue
  for (let j = i + 1; j < cands.length; j++) {
    const b = cands[j], s = Math.min(da, dE(a, b), ...base.map((x) => dE(b, x)))
    if (s > best[0]) best = [s, m.cssOklch(a), m.cssOklch(b)]
  }
}
console.log(th, 'best min ΔEok (normal/protan/deutan):', best[0].toFixed(1), best[1], best[2])
