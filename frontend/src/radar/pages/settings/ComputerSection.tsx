// Settings section "Spyglass on this computer": Quit. After it the service is gone, so the section
// swaps itself for one sentence and asks the service nothing more.
import { useState } from 'react'
import { quitSpyglass } from '../../api/client'
import { errorMessage } from '../../api/errors'
import { Button, SectionRow, toast } from '../../ui'

/** What the reader sees once the service has been stopped. */
export const STOPPED_MESSAGE = 'Spyglass has stopped. To open it again, ask Claude Code or Codex to open Spyglass.'

/** The section: what keeps running when a session ends, and the "Quit Spyglass" button. */
export function ComputerSection() {
  const [quitting, setQuitting] = useState(false)
  const [stopped, setStopped] = useState(false)

  const quit = async () => {
    setQuitting(true)
    try {
      await quitSpyglass()
      setStopped(true)
    } catch (cause) {
      toast(errorMessage(cause), { tone: 'error' })
    } finally {
      setQuitting(false)
    }
  }

  return (
    <SectionRow id="settings-computer" title="Spyglass on this computer">
      {stopped ? (
        <p className="r-meta" role="status">
          {STOPPED_MESSAGE}
        </p>
      ) : (
        <>
          <p className="r-meta">
            Spyglass keeps running when the session that opened it ends. It stops when you quit it here or shut the computer down, and starts again the next time a session uses it.
          </p>
          <p className="rst-actions">
            <Button variant="secondary" onClick={() => void quit()} disabled={quitting}>
              Quit Spyglass
            </Button>
          </p>
        </>
      )}
    </SectionRow>
  )
}
