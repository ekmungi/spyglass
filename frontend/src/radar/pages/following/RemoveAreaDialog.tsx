// RemoveAreaDialog: the confirmation before an area is removed. It names how many details and sources the
// removal affects, using the counts the page already has from the service; nothing is removed until the
// reader presses "Remove area".
import { useState } from 'react'
import { errorMessage } from '../../api/errors'
import { Button, Dialog } from '../../ui'
import { removeArea } from './api'
import type { FollowingArea } from './types'
import { removeAreaSentence } from './words'

export interface RemoveAreaDialogProps {
  open: boolean
  area: FollowingArea
  onClose: () => void
  /** The control focus goes back to when the dialog closes. */
  returnFocus?: () => HTMLElement | null
  /** Called once the area is gone. */
  onDone: (area: FollowingArea) => void
}

/** The confirmation dialog for one area. */
export function RemoveAreaDialog({ open, area, onClose, returnFocus, onDone }: RemoveAreaDialogProps) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  const remove = async () => {
    setBusy(true)
    setProblem(null)
    try {
      await removeArea(area.key)
      onDone(area)
    } catch (cause) {
      setProblem(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      returnFocus={returnFocus}
      title={`Remove ${area.label}?`}
      footer={
        <>
          <Button variant="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" disabled={busy} onClick={() => void remove()}>
            Remove area
          </Button>
        </>
      }
    >
      <div className="rf-dialog">
        <p className="r-meta">{removeAreaSentence(area)}</p>
        {problem && (
          <p className="r-error-text" role="alert">
            {problem}
          </p>
        )}
      </div>
    </Dialog>
  )
}
