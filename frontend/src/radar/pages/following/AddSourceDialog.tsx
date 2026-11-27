// AddSourceDialog: add a source of the reader's own. The reader types the address of a site or of a feed
// and presses Find; Spyglass shows what it checked; then the reader gives it a name, says what it is for
// (some areas, or general) and its kind, and adds it. Ready-made sources (Hacker News, the community
// paper picks) are added by name. A refusal is shown in the dialog and adds nothing.
import { useId, useState } from 'react'
import { errorMessage } from '../../api/errors'
import { Button, Dialog, IconSelected, IconWarning, Select } from '../../ui'
import { BUILTIN_SOURCES } from '../sources/builtinSources'
import { addBuiltinSource, addSource, type NewSource } from './api'
import { AreaChoice } from './AreaChoice'
import { choiceToPatch, type AreaChoiceValue } from './choiceValue'
import { KIND_LABELS, SOURCE_KINDS, type SourceKind } from './types'
import { checksFor, useFeedFinder } from './useFeedFinder'

export interface AddSourceDialogProps {
  open: boolean
  areas: ReadonlyArray<{ key: string; label: string }>
  /** The built-in sources already in the list, so only the missing ones are offered. */
  haveBuiltins: readonly string[]
  onClose: () => void
  /** Called with the name of the source once it is added. */
  onAdded: (name: string) => void
}

/** The dialog. Mount it again for each opening (a new `key`), so it starts empty. */
export function AddSourceDialog({ open, areas, haveBuiltins, onClose, onAdded }: AddSourceDialogProps) {
  const base = useId()
  const finder = useFeedFinder()
  const { chosen, choices, problem: findProblem, busy: finding, canTryAddress } = finder.state
  const [address, setAddress] = useState('')
  // null means "as the finder suggests": the feed's own name, and the kind the service suggested.
  const [typedName, setTypedName] = useState<string | null>(null)
  const [typedKind, setTypedKind] = useState<string | null>(null)
  const [choice, setChoice] = useState<AreaChoiceValue>({ areas: [], general: false })
  const [problem, setProblem] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const name = typedName ?? chosen?.name ?? ''
  const kind = typedKind ?? chosen?.suggestedKind ?? ''
  const suggested = typedKind === null && chosen?.suggestedKind != null
  const missing = BUILTIN_SOURCES.filter((source) => !haveBuiltins.includes(source.kind))

  /** Add the chosen feed with what the reader entered. */
  const add = async () => {
    if (!chosen || chosen.followed) return
    const patch = choice.general || choice.areas.length > 0 ? choiceToPatch(choice, areas) : {}
    const body: NewSource = { url: chosen.url, ...(name.trim() ? { name: name.trim() } : {}), ...patch, ...(kind ? { kind: kind as SourceKind } : {}) }
    setBusy(true)
    setProblem(null)
    try {
      const added = await addSource(body)
      onAdded(added?.name || name.trim() || chosen.name)
    } catch (cause) {
      setProblem(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  /** Add a ready-made source by its name. */
  const addReady = async (kindKey: string, label: string) => {
    setBusy(true)
    setProblem(null)
    try {
      const added = await addBuiltinSource(kindKey)
      onAdded(added?.name || label)
    } catch (cause) {
      setProblem(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  const footer = (
    <>
      <Button variant="quiet" onClick={onClose}>
        Cancel
      </Button>
      <Button variant="primary" disabled={busy || !chosen || chosen.followed} onClick={() => void add()}>
        Add source
      </Button>
    </>
  )

  return (
    <Dialog open={open} onClose={onClose} title="Add a source" footer={footer}>
      <div className="rf-dialog">
        <form
          className="r-field"
          onSubmit={(event) => {
            event.preventDefault()
            void finder.find(address)
          }}
        >
          <label htmlFor={`${base}-address`}>Address of a site or feed</label>
          <div className="rf-findrow">
            <input
              id={`${base}-address`}
              className="r-input"
              value={address}
              placeholder="https://"
              onChange={(event) => {
                setAddress(event.target.value)
                finder.reset()
                setTypedName(null)
                setTypedKind(null)
              }}
            />
            <Button type="submit" variant="secondary" disabled={finding || !address.trim()}>
              {finding ? 'Looking…' : 'Find'}
            </Button>
          </div>
        </form>

        <div role="status" aria-live="polite" className="rf-checks">
          {findProblem && <p className="r-error-text">{findProblem}</p>}
          {canTryAddress && (
            <Button variant="quiet" size="sm" onClick={finder.tryAddress}>
              Try the address as a feed
            </Button>
          )}
          {choices.length > 0 && (
            <>
              <p className="r-meta">That address is a web page with several feeds. Choose one:</p>
              <ul className="rs-candidates">
                {choices.map((feed) => (
                  <li key={feed.url}>
                    <span>
                      {feed.name} <span className="r-meta">{feed.url}</span>
                    </span>
                    <Button size="sm" variant="secondary" aria-label={`Use ${feed.name}`} onClick={() => finder.choose(feed)}>
                      Use
                    </Button>
                  </li>
                ))}
              </ul>
            </>
          )}
          {chosen && (
            <ul className="rf-checklist">
              {checksFor(chosen).map((check) => (
                <li key={check.text} className={check.ok ? 'rf-check' : 'rf-check rf-check--bad'}>
                  {check.ok ? <IconSelected size={14} /> : <IconWarning size={14} />}
                  <span>{check.text}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        {chosen && !chosen.followed && (
          <>
            <div className="r-field">
              <label htmlFor={`${base}-name`}>Name</label>
              <input id={`${base}-name`} className="r-input" value={name} onChange={(event) => setTypedName(event.target.value)} />
            </div>
            <AreaChoice areas={areas} value={choice} onChange={setChoice} />
            <div className="r-field">
              <Select
                label="Kind"
                value={kind}
                onChange={setTypedKind}
                options={[{ value: '', label: 'Not set' }, ...SOURCE_KINDS.map((entry) => ({ value: entry, label: KIND_LABELS[entry] }))]}
              />
              {suggested && <span className="r-meta">Suggested by Spyglass. You can change it.</span>}
            </div>
          </>
        )}

        {missing.length > 0 && (
          <div className="r-field rf-ready">
            <span className="rf-label">Or choose a ready-made source</span>
            <div className="rf-chips">
              {missing.map((source) => (
                <Button key={source.kind} variant="secondary" size="sm" disabled={busy} title={source.hint} onClick={() => void addReady(source.kind, source.name)}>
                  {`Add ${source.name}`}
                </Button>
              ))}
            </div>
          </div>
        )}

        {problem && (
          <p className="r-error-text" role="alert">
            {problem}
          </p>
        )}
      </div>
    </Dialog>
  )
}
