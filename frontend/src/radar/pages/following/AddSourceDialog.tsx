// AddSourceDialog: add a source of the reader's own. The reader types the address of a site or of a feed
// and presses Find; Spyglass shows what it checked; then the reader gives it a name, says what it is for
// (some areas, or general) and its kind, and adds it. A page that has no feed but lists articles is
// offered with the titles it lists, and is added with the same button. Ready-made sources (Hacker News,
// the community paper picks) are added by name. A refusal is shown in the dialog and adds nothing.
import { useId, useState } from 'react'
import { errorMessage } from '../../api/errors'
import { Button, Dialog, IconSelected, IconWarning } from '../../ui'
import { BUILTIN_SOURCES } from '../sources/builtinSources'
import { addBuiltinSource, addSource, type NewSource } from './api'
import { AreaChoice } from './AreaChoice'
import { choiceToPatch, type AreaChoiceValue } from './choiceValue'
import { KindChoice } from './KindChoice'
import type { SourceKind } from './types'
import { checksFor, useFeedFinder } from './useFeedFinder'

export interface AddSourceDialogProps {
  open: boolean
  areas: ReadonlyArray<{ key: string; label: string }>
  /** The built-in sources already in the list, so only the missing ones are offered. */
  haveBuiltins: readonly string[]
  onClose: () => void
  /** The control focus goes back to when the dialog closes. */
  returnFocus?: () => HTMLElement | null
  /** Called with the name and number of the source once it is added. */
  onAdded: (name: string, id: number) => void
}

/** The dialog. Mount it again for each opening (a new `key`), so it starts empty. */
export function AddSourceDialog({ open, areas, haveBuiltins, onClose, returnFocus, onAdded }: AddSourceDialogProps) {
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
    const body: NewSource = {
      url: chosen.url,
      ...(name.trim() ? { name: name.trim() } : {}),
      ...patch,
      ...(kind ? { kind: kind as SourceKind } : {}),
      ...(chosen.page ? { page: true } : {}),
    }
    setBusy(true)
    setProblem(null)
    try {
      const added = await addSource(body)
      onAdded(added?.name || name.trim() || chosen.name, added?.id ?? 0)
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
      onAdded(added?.name || label, added?.id ?? 0)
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
    <Dialog open={open} onClose={onClose} returnFocus={returnFocus} title="Add a source" footer={footer}>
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
              {finding ? 'Finding…' : 'Find'}
            </Button>
          </div>
        </form>

        <div role="status" aria-live="polite" className="rf-checks">
          {findProblem && <p className="r-error-text">{findProblem}</p>}
          {canTryAddress && (
            <Button variant="quiet" size="sm" onClick={finder.tryAddress}>
              Test as feed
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
          {chosen?.page && chosen.page.titles.length > 0 && (
            <ul className="rf-titles" aria-label="Articles on the page">
              {chosen.page.titles.map((title, index) => (
                <li key={`${index}:${title}`}>{title}</li>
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
              <KindChoice value={kind} onChange={setTypedKind} />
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
