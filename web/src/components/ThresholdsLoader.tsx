import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { getVerdictThresholds } from '../api/client'
import { THRESHOLDS_KEY } from '../thresholds'
import { setThresholds } from '../verdictConfig'

/** Loads the user's verdict thresholds (#112) once per session into the verdict store. Until it answers, or if the
 *  request fails, the defaults (±20%) apply, so the app never waits on settings. Renders nothing. */
export function ThresholdsLoader() {
  const q = useQuery({ queryKey: THRESHOLDS_KEY, queryFn: ({ signal }) => getVerdictThresholds(signal), staleTime: Infinity, retry: 1 })
  useEffect(() => {
    if (q.data) setThresholds(q.data.mos_undervalued, q.data.mos_overvalued, !q.data.is_default)
  }, [q.data])
  return null
}
