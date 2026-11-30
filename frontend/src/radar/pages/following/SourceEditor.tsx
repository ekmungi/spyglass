// SourceEditor: what a source row shows when it is opened in place: its name, its address, its kind, what it is
// read for, a test with the repairs of a failing source, and its removal. Address, name, kind, areas and Hacker
// News's search words are saved together with one button. A changed address turns "Save" into "Test and save": the
// service reads the new address first and saves nothing when it does not read, and the typed address stays.
import { useId, useState } from 'react'
import { errorMessage } from '../../api/errors'
import { Button, Chip } from '../../ui'
import { AddressField } from './AddressField'
import { changeAddress, followAsPage, patchSource, renameSource, type SourcePatch } from './api'
import { AreaChoice } from './AreaChoice'
import { choiceToPatch, type AreaChoiceValue } from './choiceValue'
import { ConvertWarning } from './ConvertWarning'
import { RepairBar } from './RepairBar'
import { KIND_LABELS, KIND_MEANING, SOURCE_KINDS, type FollowingSource, type SourceKind } from './types'
import type { TestNote } from './useFollowingChanges'
import { shownAddress } from './webLink'

export interface SourceEditorProps {
  /** The id of this region, which the row's arrow names as what it opens. */
  id: string
  source: FollowingSource
  areas: ReadonlyArray<{ key: string; label: string }>
  /** What the last test or fixes of this source found. */
  note?: TestNote
  onTest: () => void
  onFix: () => void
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
export function SourceEditor({ id, source, areas, note, onTest, onFix, onRemove, onCancel, onSaved, problem, onProblem, onPartlySaved }: SourceEditorProps) {
  const nameId = useId()
  const kindId = useId()
  const wordsId = useId()
  const [name, setName] = useState(source.name)
  const [address, setAddress] = useState(shownAddress(source.address))
  const [words, setWords] = useState(source.search_words ?? '')
  const [kind, setKind] = useState<SourceKind | null>(source.kind)
  const [choice, setChoice] = useState<AreaChoiceValue>({ areas: source.areas, general: source.general })
  const [busy, setBusy] = useState(false)
  // Set when the last "Test and save" could not read the new address: the repairs are then offered too.
  const [readFailed, setReadFailed] = useState(false)
  // A ready-made source has a fixed name; it can be renamed once a new address made it an ordinary source.
  const renamable = source.builtin === null
  const trimmed = name.trim()
  const renamed = renamable && trimmed !== source.name
  const typed = address.trim()
  const moved = typed !== '' && typed !== shownAddress(source.address)
  const hackerNews = source.builtin === 'hacker_news'
  const patch: SourcePatch = {
    ...(kind !== source.kind ? { kind } : {}),
    ...(sameChoice(choice, source) ? {} : choiceToPatch(choice, areas)),
    ...(hackerNews && !moved && words.trim() !== (source.search_words ?? '') ? { search_words: words.trim() } : {}),
  }
  const patched = Object.keys(patch).length > 0
  const failing = source.state === 'failing' || (note !== undefined && !note.ok && !note.testing) || readFailed

  /**
   * Store the changes one part after the other: the new address first (nothing else is sent when it does not read),
   * then the kind and areas, then the name. A refusal says why; when an earlier part was stored, the page loads
   * again so it shows what is true now.
   */
  const save = async () => {
    setBusy(true)
    onProblem(null)
    let storedSome = false
    try {
      if (moved) {
        await changeAddress(source.id, typed)
        storedSome = true
      }
      if (patched) {
        await patchSource(source.id, patch)
        storedSome = true
      }
      if (renamed) await renameSource(source.id, trimmed)
      onSaved()
    } catch (cause) {
      onProblem(errorMessage(cause))
      if (storedSome) onPartlySaved()
      else if (moved) setReadFailed(true)
    } finally {
      setBusy(false)
    }
  }

  /** Use what a fix found: its address, or its page as a new page source. */
  const applyOffer = async (change: () => Promise<unknown>) => {
    setBusy(true)
    onProblem(null)
    try {
      await change()
      onSaved()
    } catch (cause) {
      onProblem(errorMessage(cause))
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
        <AddressField value={address} onChange={setAddress} />
        {source.builtin && moved && (
          <>
            <span />
            <ConvertWarning source={source} />
          </>
        )}
        {hackerNews && (
          <>
            <label htmlFor={wordsId} className="rf-editor__label">
              Search words
            </label>
            <input id={wordsId} className="r-input rf-editor__name" value={words} placeholder="Read only the front page" onChange={(event) => setWords(event.target.value)} />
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
        <RepairBar
          source={source}
          note={note}
          failing={failing}
          busy={busy}
          onTest={onTest}
          onFix={onFix}
          onUseAddress={(found) => void applyOffer(() => changeAddress(source.id, found))}
          onFollowAsPage={(page) => void applyOffer(() => followAsPage(source.id, page))}
        />
      </div>
      {problem && (
        <p className="r-error-text" role="alert">
          {problem}
        </p>
      )}
      <div className="rf-editor__foot">
        <Button variant="primary" size="sm" disabled={busy || !(moved || renamed || patched) || (renamable && !trimmed)} onClick={() => void save()}>
          {moved ? 'Test and save' : 'Save'}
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
