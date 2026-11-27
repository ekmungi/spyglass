// SourceEditor: what a source row shows when it is opened in place: its name, its address, its kind,
// what it is read for, a test, and its removal. Name, kind and areas are saved together with one
// button, so several changes are one decision the reader can still cancel. The test runs at once and
// says what came back beside its button; removing asks for a confirmation first.
import { useId, useState } from 'react'
import { errorMessage } from '../../api/errors'
import { Button, Chip } from '../../ui'
import { patchSource, renameSource, type SourcePatch } from './api'
import { AreaChoice } from './AreaChoice'
import { choiceToPatch, type AreaChoiceValue } from './choiceValue'
import { KIND_LABELS, KIND_MEANING, SOURCE_KINDS, type FollowingSource, type SourceKind } from './types'
import type { TestNote } from './useFollowingChanges'
import { webLink } from './webLink'

export interface SourceEditorProps {
  /** The id of this region, which the row's arrow names as what it opens. */
  id: string
  source: FollowingSource
  areas: ReadonlyArray<{ key: string; label: string }>
  /** What the last test of this source found. */
  note?: TestNote
  onTest: () => void
  onRemove: () => void
  /** Close without saving. */
  onCancel: () => void
  /** Called once the changes are stored; the page loads again. */
  onSaved: () => void
  /** What the last save could not store, in the service's words; kept by the row. */
  problem: string | null
  onProblem: (problem: string | null) => void
  /** Called when one part was stored and a later part failed, so the page shows what is true now. */
  onPartlySaved: () => void
}

/** Whether the choice of areas is the one the source already has. */
function sameChoice(value: AreaChoiceValue, source: FollowingSource): boolean {
  if (value.general !== source.general) return false
  return value.areas.length === source.areas.length && value.areas.every((key) => source.areas.includes(key))
}

/** The opened part of a source row. */
export function SourceEditor({ id, source, areas, note, onTest, onRemove, onCancel, onSaved, problem, onProblem, onPartlySaved }: SourceEditorProps) {
  const nameId = useId()
  const kindId = useId()
  const link = webLink(source.address)
  const [name, setName] = useState(source.name)
  const [kind, setKind] = useState<SourceKind | null>(source.kind)
  const [choice, setChoice] = useState<AreaChoiceValue>({ areas: source.areas, general: source.general })
  const [busy, setBusy] = useState(false)
  // A ready-made source has a fixed name.
  const renamable = source.builtin === null
  const trimmed = name.trim()
  const renamed = renamable && trimmed !== source.name
  const patch: SourcePatch = { ...(kind !== source.kind ? { kind } : {}), ...(sameChoice(choice, source) ? {} : choiceToPatch(choice, areas)) }
  const patched = Object.keys(patch).length > 0
  const changed = renamed || patched

  const save = async () => {
    setBusy(true)
    onProblem(null)
    let storedSome = false
    try {
      if (patched) {
        await patchSource(source.id, patch)
        storedSome = true
      }
      if (renamed) await renameSource(source.id, trimmed)
      onSaved()
    } catch (cause) {
      onProblem(errorMessage(cause))
      // The kind and the areas are stored although the name is not: show the row as it now is.
      if (storedSome) onPartlySaved()
    } finally {
      setBusy(false)
    }
  }

  return (
    <div id={id} className="rf-editor" role="group" aria-label={`Details of ${source.name}`}>
      <div className="rf-editor__grid">
        {renamable && (
          <>
            <label htmlFor={nameId} className="rf-editor__label">
              Name
            </label>
            <input id={nameId} className="r-input rf-editor__name" value={name} onChange={(event) => setName(event.target.value)} />
          </>
        )}
        {source.address && (
          <>
            <span className="rf-editor__label">Address</span>
            <span className="rf-editor__address">
              {link ? (
                <a href={link} target="_blank" rel="noreferrer noopener">
                  {source.address}
                </a>
              ) : (
                source.address
              )}
            </span>
          </>
        )}
        <span id={kindId} className="rf-editor__label">
          Kind
        </span>
        <div>
          <div className="rf-chips" role="group" aria-labelledby={kindId}>
            {SOURCE_KINDS.map((entry) => (
              // Pressing the chosen kind again takes it away: the kind is then not set.
              <Chip key={entry} selected={kind === entry} title={KIND_MEANING[entry]} onClick={() => setKind(kind === entry ? null : entry)}>
                {KIND_LABELS[entry]}
              </Chip>
            ))}
          </div>
          <span className="r-meta">{kind ? `${KIND_LABELS[kind]}: ${KIND_MEANING[kind].toLowerCase()}.` : 'Not set. The kind says who is speaking in the source.'}</span>
        </div>
        <span className="rf-editor__label">Read for</span>
        <AreaChoice areas={areas} value={choice} onChange={setChoice} />
        <span className="rf-editor__label">Test</span>
        <div className="rf-editor__test">
          <Button variant="secondary" size="sm" disabled={note?.testing === true} onClick={onTest}>
            Test now
          </Button>
          <span className={note && !note.ok ? 'rs-problem' : 'rf-testnote'} aria-live="polite">
            {note ? note.text : 'Reads the source once and says here what came back.'}
          </span>
        </div>
      </div>
      {problem && (
        <p className="r-error-text" role="alert">
          {problem}
        </p>
      )}
      <div className="rf-editor__foot">
        <Button variant="primary" size="sm" disabled={busy || !changed || (renamable && !trimmed)} onClick={() => void save()}>
          Save
        </Button>
        <Button variant="quiet" size="sm" disabled={busy} onClick={onCancel}>
          Cancel
        </Button>
        <span className="rf-editor__gap" />
        <Button variant="quiet" size="sm" className="rf-editor__remove" onClick={onRemove}>
          Remove source…
        </Button>
      </div>
    </div>
  )
}
