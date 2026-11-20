/** Wording follows the Advisers Act publisher-exclusion posture in docs/plans/03 section 7.1: impersonal analysis of
 *  the user's own assumptions, never a recommendation. Change it here only; every surface reads these strings. */
export const DISCLAIMER =
  'Mosa is an educational and analytical tool. Results depend on assumptions you choose or accept and on data that may be incomplete, delayed or wrong. ' +
  'Nothing here is investment advice or a recommendation to buy, sell or hold any security.'
export const DISCLAIMER_SHORT = 'Estimate under your assumptions, not investment advice.'
export const NOTICE_KEY = 'mosa.disclaimer.ack.v1' // bump the version to show the notice again after a wording change

export const noticeAcknowledged = (): boolean => {
  try { return localStorage.getItem(NOTICE_KEY) === '1' } catch { return false }
}
export const acknowledgeNotice = (): void => {
  try { localStorage.setItem(NOTICE_KEY, '1') } catch { /* private mode: the notice simply shows again next visit */ }
}
