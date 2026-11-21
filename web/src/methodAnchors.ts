/** Anchors on the Methodology page (section ids in pages/MethodologyPage.tsx). */
export const METHOD = {
  dcf: 'm-dcf',
  wacc: 'm-wacc',
  reverse: 'm-reverse',
  mc: 'm-mc',
  relative: 'm-rel',
  ri: 'm-ri',
  verdict: 'm-verdict',
  data: 'm-data',
} as const
export type MethodAnchor = (typeof METHOD)[keyof typeof METHOD]
