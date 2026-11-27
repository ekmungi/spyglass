// SourceDialogs: the four small dialogs behind the menu of a source: change its areas, set its kind,
// rename it, and remove it after a confirmation. Each asks the service itself and reports back once the
// change is made; a refusal is shown in the dialog as the service's own sentence, and nothing changes.
import { useId, useState } from 'react'
import { errorMessage } from '../../api/errors'
import { Button, Dialog } from '../../ui'
import { patchSource, removeSource, renameSource } from './api'
import { AreaChoice } from './AreaChoice'
import { choiceToPatch, type AreaChoiceValue } from './choiceValue'
import { KindChoice } from './KindChoice'
import type { FollowingSource, SourceKind } from './types'

export interface SourceRequest {
  action: 'areas' | 'kind' | 'rename' | 'remove'
  source: FollowingSource
}

export interface SourceDialogProps {
  open: boolean
  request: SourceRequest
  areas: ReadonlyArray<{ key: string; label: string }>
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

/** "Areas of X": tick the areas the source is for, or general. */
function AreasDialog({ open, request, areas, onClose, returnFocus, onDone }: SourceDialogProps) {
  const { source } = request
  const [value, setValue] = useState<AreaChoiceValue>({ areas: source.areas, general: source.general })
  const { busy, problem, run } = useChange(onDone)
  return (
    <Dialog open={open} onClose={onClose} returnFocus={returnFocus} title={`Areas of ${source.name}`} footer={<Footer label="Save" busy={busy} onClose={onClose} onSave={() => void run(() => patchSource(source.id, choiceToPatch(value, areas)), null)} />}>
      <div className="rf-dialog">
        <AreaChoice areas={areas} value={value} onChange={setValue} />
        {problem && <p className="r-error-text" role="alert">{problem}</p>}
      </div>
    </Dialog>
  )
}

/** "Kind of X": one of the five kinds, or none. */
function KindDialog({ open, request, onClose, returnFocus, onDone }: SourceDialogProps) {
  const { source } = request
  const [kind, setKind] = useState<string>(source.kind ?? '')
  const { busy, problem, run } = useChange(onDone)
  return (
    <Dialog
      open={open}
      onClose={onClose}
      returnFocus={returnFocus}
      title={`Kind of ${source.name}`}
      footer={<Footer label="Save" busy={busy} onClose={onClose} onSave={() => void run(() => patchSource(source.id, { kind: (kind || null) as SourceKind | null }), null)} />}
    >
      <div className="rf-dialog">
        <KindChoice value={kind} onChange={setKind} />
        {problem && <p className="r-error-text" role="alert">{problem}</p>}
      </div>
    </Dialog>
  )
}

/** "Rename X": a name of the reader's own. */
function RenameDialog({ open, request, onClose, returnFocus, onDone }: SourceDialogProps) {
  const { source } = request
  const id = useId()
  const [name, setName] = useState(source.name)
  const { busy, problem, run } = useChange(onDone)
  const trimmed = name.trim()
  return (
    <Dialog
      open={open}
      onClose={onClose}
      returnFocus={returnFocus}
      title={`Rename ${source.name}`}
      footer={<Footer label="Save" busy={busy || !trimmed} onClose={onClose} onSave={() => void run(() => renameSource(source.id, trimmed), null)} />}
    >
      <div className="rf-dialog">
        <div className="r-field">
          <label htmlFor={id}>Name</label>
          <input id={id} className="r-input" value={name} onChange={(event) => setName(event.target.value)} />
        </div>
        {problem && <p className="r-error-text" role="alert">{problem}</p>}
      </div>
    </Dialog>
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

/** The dialog for a request. Mount it with a new `key` for each opening, so its fields start from the source. */
export function SourceDialog(props: SourceDialogProps) {
  switch (props.request.action) {
    case 'areas':
      return <AreasDialog {...props} />
    case 'kind':
      return <KindDialog {...props} />
    case 'rename':
      return <RenameDialog {...props} />
    case 'remove':
      return <RemoveDialog {...props} />
  }
}
