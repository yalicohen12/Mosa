import { useAnnouncer } from '../announce'

/** The app's two live regions, mounted once at the root. Always in the DOM (empty when idle) so screen readers register them
 *  before the first message; filled by `announce` / `useAnnounce`. */
export function Announcer() {
  const polite = useAnnouncer((s) => s.polite)
  const assertive = useAnnouncer((s) => s.assertive)
  return (
    <>
      <div className="sr-only" role="status" aria-live="polite" aria-atomic="true" data-testid="announce-polite">{polite}</div>
      <div className="sr-only" role="alert" aria-live="assertive" aria-atomic="true" data-testid="announce-assertive">{assertive}</div>
    </>
  )
}
