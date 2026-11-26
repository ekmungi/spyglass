// CollectingNotice: shown on Today right after set-up is finished and before the first brief exists.
// It says Spyglass is collecting and judging, and asks the page to look again every few seconds so
// the brief replaces it as soon as it is written.
import { useEffect } from 'react'

/** How often Today looks again for the first brief while the notice is on screen. */
export const COLLECTING_POLL_MS = 8000

/** The waiting notice; `onPoll` is called every few seconds until the notice goes away. */
export function CollectingNotice({ onPoll }: { onPoll: () => void }) {
  useEffect(() => {
    const timer = setInterval(onPoll, COLLECTING_POLL_MS)
    return () => clearInterval(timer)
  }, [onPoll])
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
    </div>
  )
}
