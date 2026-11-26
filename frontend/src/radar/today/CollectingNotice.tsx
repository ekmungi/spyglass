// CollectingNotice: shown on Today right after set-up is finished and before the first brief exists.
// It says Spyglass is collecting and judging, asks the page to look again every few seconds so the
// brief replaces it as soon as it is written, and offers Compose now when waiting is no longer
// likely to help: after about thirty seconds, or when the service says no collection is running.
// While the page is not on screen it does nothing.
import { useEffect, useState } from 'react'
import { getStatus } from '../api/client'
import type { BriefDoc } from '../api/types'
import { Button } from '../ui'
import { useCompose } from './useCompose'

/** How often Today looks again for the first brief while the notice is on screen. */
export const COLLECTING_POLL_MS = 8000
/** How long the notice waits before it offers Compose now whatever the service says. */
export const COLLECTING_COMPOSE_AFTER_MS = 30_000

export interface CollectingNoticeProps {
  /** False while Today is not the page on screen: nothing is polled then. */
  active: boolean
  /** Ask Today to look again for the brief; called every few seconds while active. */
  onPoll: () => void
  /** A brief was composed from the button. */
  onComposed: (brief: BriefDoc) => void
}

/** The waiting notice with its way out. */
export function CollectingNotice({ active, onPoll, onComposed }: CollectingNoticeProps) {
  const [offered, setOffered] = useState(false)
  const { composing, error, compose } = useCompose(onComposed)

  useEffect(() => {
    if (!active) return
    let cancelled = false
    const poll = setInterval(() => {
      onPoll()
      // An explicit false means the service is idle, so the first brief is not on its way by itself.
      getStatus().then(
        (status) => {
          if (!cancelled && status.cycle_running === false) setOffered(true)
        },
        () => undefined, // A missed status check is retried at the next tick.
      )
    }, COLLECTING_POLL_MS)
    const patience = setTimeout(() => setOffered(true), COLLECTING_COMPOSE_AFTER_MS)
    return () => {
      cancelled = true
      clearInterval(poll)
      clearTimeout(patience)
    }
  }, [active, onPoll])

  return (
    <div className="r-composing" role="status" aria-live="polite">
      <p className="r-composing__title">Collecting and judging</p>
      <div className="r-progress" aria-hidden="true">
        <span />
      </div>
      <p className="r-meta">
        Spyglass is collecting from your sources and judging what it found against your profile. Your first brief appears here when it is ready.
        You can leave this page.
      </p>
      {offered && (
        <>
          <p className="r-meta">Taking long? You can compose a brief now from what has been collected so far.</p>
          <Button variant="secondary" size="sm" disabled={composing} onClick={() => void compose()}>
            {composing ? 'Composing…' : 'Compose now'}
          </Button>
        </>
      )}
      {error && (
        <p className="r-error-text" role="alert">
          {error}
        </p>
      )}
    </div>
  )
}
