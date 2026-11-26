// useSetupJustFinished: whether Today should show "Collecting and judging". True only from the moment
// set-up turned ready (after the page saw it unfinished) until the first brief arrives, set-up stops
// being ready, or the local day changes; never for the rest of the tab's life.
import { useState } from 'react'
import type { SetupState } from './setupApi'

/** The local calendar day as YYYY-MM-DD. */
export function localDay(now: Date = new Date()): string {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

interface Memory {
  /** The page has seen set-up unfinished and has not yet seen a brief since. */
  sawUnfinished: boolean
  /** The local day on which set-up was seen turning ready, or null. */
  finishedDay: string | null
}

/**
 * Track the moment set-up turns ready. `hasBrief` ends it: once a brief exists the notice is never
 * wanted again, so a later day without a brief shows an ordinary empty Today. State is changed during
 * render (the React pattern for state derived from props) so no extra frame shows the wrong page.
 */
export function useSetupJustFinished(setup: SetupState | null, hasBrief: boolean): boolean {
  const [memory, setMemory] = useState<Memory>({ sawUnfinished: false, finishedDay: null })
  if (hasBrief) {
    if (memory.sawUnfinished || memory.finishedDay !== null) setMemory({ sawUnfinished: false, finishedDay: null })
  } else if (setup && !setup.ready && !memory.sawUnfinished) {
    setMemory({ sawUnfinished: true, finishedDay: null })
  } else if (setup?.ready && memory.sawUnfinished && memory.finishedDay === null) {
    setMemory({ sawUnfinished: true, finishedDay: localDay() })
  }
  // Set-up must be ready now: a reader who removes every source the same day gets the set-up page back.
  return setup?.ready === true && !hasBrief && memory.finishedDay !== null && memory.finishedDay === localDay()
}
