import type { INPMetricWithAttribution } from 'web-vitals/attribution'

/** One INP report as a flat record: total, the three subparts and the longest script inside the long animation frames. */
export function inpRecord(m: INPMetricWithAttribution) {
  const a = m.attribution
  return {
    inp: Math.round(m.value),
    rating: m.rating,
    target: a.interactionTarget,
    type: a.interactionType,
    inputDelay: Math.round(a.inputDelay),
    processing: Math.round(a.processingDuration),
    presentation: Math.round(a.presentationDelay),
    longestScript: a.longestScript ? `${a.longestScript.entry.invoker ?? '?'} (${Math.round(a.longestScript.intersectingDuration)} ms, ${a.longestScript.subpart})` : null,
  }
}

/** Dev-only Interaction to Next Paint logging (#77): the slider loop is the app's core interaction, budget 200 ms.
 *  Loaded lazily and never in production builds, so it costs users nothing. */
export function reportInpInDev() {
  if (!import.meta.env.DEV) return
  void import('web-vitals/attribution').then(({ onINP }) =>
    onINP((m) => console.info('[INP]', inpRecord(m)), { reportAllChanges: true }))
}
