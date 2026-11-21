// Verifies the Mosa-specific roles (valuation, heat ramp, chart series) layered on the generated tokens.
// Usage: node verify-mosa-roles.mjs <path-to-theme.mjs>
import { pathToFileURL } from 'node:url'
const m = await import(pathToFileURL(process.argv[2]).href)
const P = (s) => m.parseColor(s)
const T = {
  light: { canvas: 'oklch(0.984 0.002 95)', surface: 'oklch(1 0 0)', 'surface-2': 'oklch(0.968 0.002 95)', 'surface-3': 'oklch(0.926 0.004 95)',
    text: 'oklch(0.206 0.012 95)', muted: 'oklch(0.48 0.01 95)', accent: 'oklch(0.488 0.083 178.1)', value: 'oklch(0.488 0.083 178.1)', inverse: 'oklch(1 0 0)',
    under: 'oklch(0.5 0.14 250)', over: 'oklch(0.52 0.14 48)', warn: 'oklch(0.51 0.11 65)', danger: 'oklch(0.52 0.19 27)',
    peers: 'oklch(0.3 0.12 280)', history: 'oklch(0.64 0.04 280)', range: 'oklch(0.75 0.01 95)', mix: 0.10,
    heat: ['oklch(0.5 0.14 250)', 'oklch(0.66 0.1 250)', 'oklch(0.86 0.045 250)', 'oklch(0.968 0.002 95)', 'oklch(0.87 0.045 48)', 'oklch(0.7 0.11 48)', 'oklch(0.53 0.14 48)'] },
  dark: { canvas: 'oklch(0.178 0.004 95)', surface: 'oklch(0.215 0.005 95)', 'surface-2': 'oklch(0.252 0.005 95)', 'surface-3': 'oklch(0.294 0.006 95)',
    text: 'oklch(0.958 0.004 95)', muted: 'oklch(0.786 0.008 95)', accent: 'oklch(0.777 0.063 178.1)', value: 'oklch(0.777 0.063 178.1)', inverse: 'oklch(0.178 0.004 95)',
    under: 'oklch(0.793 0.109 250)', over: 'oklch(0.798 0.135 55)', warn: 'oklch(0.828 0.14 80)', danger: 'oklch(0.808 0.109 25)',
    peers: 'oklch(0.64 0.16 280)', history: 'oklch(0.62 0.04 350)', range: 'oklch(0.42 0.01 95)', mix: 0.14,
    heat: ['oklch(0.79 0.11 250)', 'oklch(0.6 0.1 250)', 'oklch(0.37 0.05 250)', 'oklch(0.252 0.005 95)', 'oklch(0.38 0.05 55)', 'oklch(0.62 0.12 55)', 'oklch(0.8 0.135 55)'] },
}
// Machado et al. 2009, severity 1.0, applied in linear sRGB
const MACHADO = {
  protan: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
  deutan: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
  tritan: [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.3039]],
}
const sim = (lch, k) => {
  if (k === 'normal') return m.oklchToOklab(lch)
  const lin = m.oklabToLinearSrgb(m.oklchToOklab(lch)).map((v) => Math.min(1, Math.max(0, v)))
  const M = MACHADO[k]
  return m.linearSrgbToOklab(M.map((r) => r[0] * lin[0] + r[1] * lin[1] + r[2] * lin[2]).map((v) => Math.min(1, Math.max(0, v))))
}
const dE = (a, b, k) => { const A = sim(a, k), B = sim(b, k); return Math.hypot(A.L - B.L, A.a - B.a, A.b - B.b) * 100 }
let fails = 0
const line = (ok, s) => { if (!ok) fails++; console.log(`${ok ? 'ok  ' : 'FAIL'} ${s}`) }
for (const [th, t] of Object.entries(T)) {
  console.log(`\n## ${th}`)
  const bgs = ['canvas', 'surface', 'surface-2', 'surface-3']
  for (const fg of ['under', 'over', 'muted', 'warn', 'accent']) for (const bg of bgs) {
    const r = m.wcagRatio(P(t[fg]), P(t[bg])), lc = Math.abs(m.apcaLc(P(t[fg]), P(t[bg])))
    line(r >= 4.5 && lc >= 60, `text ${fg} on ${bg}: ${r.toFixed(2)}:1, Lc ${lc.toFixed(1)}`)
  }
  for (const fg of ['under', 'over', 'warn', 'danger']) {
    const bg = m.mixOklab(P(t[fg]), P(t.surface), t.mix)
    const r = m.wcagRatio(P(t[fg]), bg), lc = Math.abs(m.apcaLc(P(t[fg]), bg))
    line(r >= 4.5 && lc >= 60, `chip ${fg} on ${fg}-bg (${Math.round(t.mix * 100)}% mix): ${r.toFixed(2)}:1, Lc ${lc.toFixed(1)}`)
  }
  for (const fg of ['text', 'value', 'under', 'over', 'peers', 'history']) for (const bg of ['surface', 'canvas']) {
    const r = m.wcagRatio(P(t[fg]), P(t[bg])), lc = Math.abs(m.apcaLc(P(t[fg]), P(t[bg])))
    line(r >= 3 && lc >= 30, `mark ${fg} on ${bg}: ${r.toFixed(2)}:1, Lc ${lc.toFixed(1)}`)
  }
  console.log(`  (range ${t.range} is the data grey for the 52-week band: an area fill with a ${'text'} outline, not a thin line)`)
  // heat ramp: every cell gets a label of text or inverse; the better one must pass
  t.heat.forEach((c, i) => {
    const a = m.wcagRatio(P(t.text), P(c)), b = m.wcagRatio(P(t.inverse), P(c))
    const best = a >= b ? 'text' : 'inverse'
    line(Math.max(a, b) >= 4.5, `heat[${i - 3}] ${c} label ${best}: ${Math.max(a, b).toFixed(2)}:1`)
  })
  const Ls = t.heat.map((c) => P(c).l), mid = Ls[3]
  const salient = th === 'light' ? Ls.slice(0, 3).every((l, i) => l < Ls[i + 1]) && Ls.slice(3).every((l, i, a) => i === 0 || l < a[i - 1])
    : Ls.slice(0, 3).every((l, i) => l > Ls[i + 1]) && Ls.slice(3).every((l, i, a) => i === 0 || l > a[i - 1])
  line(salient, `heat ramp lightness ${Ls.map((l) => l.toFixed(2)).join(' ')}: further from price = further from surface (mid ${mid})`)
  // series distinguishability under colour-vision deficiency (ΔE_OK x100, threshold 10)
  const series = ['text', 'value', 'under', 'over', 'peers', 'history']
  // tritan (about 1 in 10,000) is reported, not gated: teal --series-value vs blue 'undervalued' is mitigated by mark shape and direct labels (DESIGN.md Deviations D3)
  for (const k of ['normal', 'protan', 'deutan', 'tritan']) {
    // Accepted near-misses (DESIGN.md Deviations D3): value vs overvalued under protan sits at ~10.0; both are
    // mitigated by mark shape (value = solid line + dots, verdict colours = chips, bands and cells) and direct labels.
    const accepted = new Set(['protan:value/over'])
    let worst = [Infinity, '']
    for (let i = 0; i < series.length; i++) for (let j = i + 1; j < series.length; j++) {
      const d = dE(P(t[series[i]]), P(t[series[j]]), k), name = `${series[i]}/${series[j]}`
      if (accepted.has(`${k}:${name}`)) { console.log(`  accepted ${k} ${name} ΔEok ${d.toFixed(2)}`); continue }
      if (d < worst[0]) worst = [d, name]
    }
    line(k === 'tritan' || worst[0] >= 10, `series ${k}: worst pair ${worst[1]} ΔEok ${worst[0].toFixed(1)}`)
  }
  for (const k of ['protan', 'deutan', 'tritan']) {
    const d = dE(P(t.value), P(t.under), k), d2 = dE(P(t.under), P(t.over), k)
    console.log(`  info ${k}: value/under ΔEok ${d.toFixed(1)}, under/over ΔEok ${d2.toFixed(1)}`)
  }
}
console.log(`\n${fails ? `${fails} check(s) failed` : 'all Mosa role checks passed'}`)
process.exitCode = fails ? 1 : 0
