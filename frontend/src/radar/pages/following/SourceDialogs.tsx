// SourceDialogs: the one window of a source row: the confirmation before a source is removed. It asks the
// service itself and reports back once the source is gone; a refusal is shown in the window as the
// service's own sentence, and nothing changes. Name, kind and areas are changed in the opened row.
import { useState } from 'react'
import { errorMessage } from '../../api/errors'
import { Button, Dialog } from '../../ui'
import { removeSource } from './api'
import type { FollowingSource } from './types'

export interface SourceRequest {
  action: 'remove'
  source: FollowingSource
}

export interface SourceDialogProps {
  open: boolean
  request: SourceRequest
  onClose: () => void
  /** The control focus goes back to when the dialog closes. */
  returnFocus?: () => HTMLElement | null
  /** Called after the change was made, with a sentence for the toast (or null for none). */
  onDone: (message: string | null) => void
}

/** What every dialog needs: a busy flag, the problem of the last try, and a way to run the change. */
function useChange(onDone: SourceDialogProps['onDone']) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const run = async (change: () => Promise<unknown>, message: string | null) => {
    setBusy(true)
    setProblem(null)
    try {
      await change()
      onDone(message)
    } catch (cause) {
      setProblem(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }
  return { busy, problem, run }
}

/** The footer of a dialog that saves: Cancel and the one button that makes the change. */
function Footer({ label, busy, onClose, onSave }: { label: string; busy: boolean; onClose: () => void; onSave: () => void }) {
  return (
    <>
      <Button variant="quiet" onClick={onClose}>
        Cancel
      </Button>
      <Button variant="primary" disabled={busy} onClick={onSave}>
        {label}
      </Button>
    </>
  )
}

/** "Remove X?": what happens to the stories it brought, as before the Following page. */
function RemoveDialog({ open, request, onClose, returnFocus, onDone }: SourceDialogProps) {
  const { source } = request
  const { busy, problem, run } = useChange(onDone)
  const builtin = source.builtin !== null
  return (
    <Dialog
      open={open}
      onClose={onClose}
      returnFocus={returnFocus}
      title={`Remove ${source.name}?`}
      footer={<Footer label="Remove source" busy={busy} onClose={onClose} onSave={() => void run(() => removeSource(source.id), `Removed ${source.name}`)} />}
    >
      <div className="rf-dialog">
        <p className="r-meta">
          {builtin
            ? 'This source is removed from the list. The items it already collected stay in Spyglass, and you can add the source again later.'
            : 'The feed and every item it collected are deleted from Spyglass. This cannot be undone.'}
          {source.areas.length > 1 && ` It is listed under ${source.areas.length} areas and goes from ${source.areas.length === 2 ? 'both' : 'all of them'}.`}
        </p>
        {problem && <p className="r-error-text" role="alert">{problem}</p>}
      </div>
    </Dialog>
  )
}

/** The window for a request. Mount it with a new `key` for each opening. */
export function SourceDialog(props: SourceDialogProps) {
  return <RemoveDialog {...props} />
}
