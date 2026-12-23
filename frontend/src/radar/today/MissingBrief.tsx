// MissingBrief: the notice under the date when Today shows an older brief because today's has not been
// written. It offers to make it, says when it is on its way, and gives the reason when a try failed.
import { useEffect, useState } from 'react'
import { requestBrief } from '../api/client'
import { errorMessage } from '../api/errors'
import type { BriefDoc } from '../api/types'
import { Button } from '../ui'
import { COLLECTING_POLL_MS } from './CollectingNotice'
import { useCompose } from './useCompose'

export interface MissingBriefProps {
  /** True while the service is making today's brief, or keeps the request until a running collection ends. */
  coming: boolean
  /** Why the last try failed, or null. */
  problem: string | null
  /** False while another page is on screen; then nothing is asked. */
  active: boolean
  /** Ask Today to look again for the brief. */
  onPoll: () => void
  /** The service has taken the request. */
  onRequested: () => void
  /** A brief was composed at once. */
  onComposed: (brief: BriefDoc) => void
}

/** Says that today's brief is missing, with the button that makes it. */
export function MissingBrief({ coming, problem, active, onPoll, onRequested, onComposed }: MissingBriefProps) {
  const [asking, setAsking] = useState(false)
  const [refusal, setRefusal] = useState<string | null>(null)
  const { composing, error, compose } = useCompose(onComposed)

  useEffect(() => {
    if (!active || !coming) return
    const timer = setInterval(() => {
      // Asking counts the brief as opened, so a tab in the background waits until the reader is back.
      if (document.visibilityState !== 'hidden') onPoll()
    }, COLLECTING_POLL_MS)
    return () => clearInterval(timer)
  }, [active, coming, onPoll])

  const make = async () => {
    setAsking(true)
    setRefusal(null)
    try {
      const reply = await requestBrief()
      if (reply.brief_coming) onRequested()
      else onPoll() // It was written meanwhile, for example from another window.
    } catch (cause) {
      setRefusal(errorMessage(cause))
    } finally {
      setAsking(false)
    }
  }

  const failure = coming ? error : refusal
  const text = coming
    ? "The brief is on its way. Spyglass collects and judges new stories first, which can take a while. Compose now writes it from what has been judged so far."
    : problem
      ? `Today's brief could not be written. ${problem}`
      : "Today's brief has not been written yet."
  return (
    <div className="r-missing">
      <p className="r-missing__text" role="status">
        {text}
      </p>
      {coming ? (
        <Button size="sm" disabled={composing} onClick={() => void compose()}>
          {composing ? 'Composing…' : 'Compose now'}
        </Button>
      ) : (
        <Button variant="primary" size="sm" disabled={asking} onClick={() => void make()}>
          {"Make today's brief"}
        </Button>
      )}
      {failure && (
        <p className="r-error-text r-missing__failure" role="alert">
          {failure}
        </p>
      )}
    </div>
  )
}
