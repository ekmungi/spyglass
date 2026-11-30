// SourceRow: one source on the Following page: its name, a small tag for its kind, its state in words
// with the sentence about it, its two counts, an on/off switch and a down arrow that opens the row in
// place. Opened, the row shows everything about the source and what can be done with it.
import { useId, useState } from 'react'
import { Button, IconAlert, IconButton, IconExpand } from '../../ui'
import { Switch } from '../sources/Switch'
import { SourceEditor } from './SourceEditor'
import type { TestNote } from './useFollowingChanges'
import { KIND_LABELS, KIND_MEANING, type FollowingSource } from './types'
import { countsLine, lastGoodLine, sourceSentence, stateLabel } from './words'

/**
 * What a source row can ask the page for: test it, try its fixes, forget its note once a change was saved, or
 * remove it. Address, name, kind and areas are saved by the row itself.
 */
export type SourceAction = 'test' | 'fix' | 'clear' | 'remove'

export interface SourceRowProps {
  source: FollowingSource
  /** The reader's areas, for the choice of what the source is read for. */
  areas: ReadonlyArray<{ key: string; label: string }>
  /** True while a change to this source is on its way to the service. The controls stay enabled, so focus is never lost. */
  busy: boolean
  /** What the last test of this source found. */
  note?: TestNote
  onToggle: (source: FollowingSource, enabled: boolean) => void
  onAction: (action: SourceAction, source: FollowingSource) => void
  /** Called after the row stored a change; the page loads again. */
  onChanged: () => void
}

/** The tip of the tag a page source carries. */
const PAGE_MEANING = 'A site without a feed. Spyglass reads its page for new articles.'
/** The tip of the tag a built-in source carries. */
const BUILTIN_MEANING = 'A ready-made source that Spyglass reads with its own reader for one service.'

const STATE_CLASS = { working: 'rs-ok', failing: 'rs-problem', quiet: 'r-meta', off: 'r-meta' } as const

/** One row of a list of sources. A failing source carries a red alert mark before its name. */
export function SourceRow({ source, areas, busy, note, onToggle, onAction, onChanged }: SourceRowProps) {
  const editorId = useId()
  const arrowId = useId()
  const [open, setOpen] = useState(false)
  // What the last save could not store; kept here so it outlives the fields, which start again
  // from the source whenever the source changes.
  const [problem, setProblem] = useState<string | null>(null)
  // A new number for each opening, so the fields start from the source as it is now.
  const [opening, setOpening] = useState(0)
  const failing = source.state === 'failing'
  const toggleOpen = () => {
    if (!open) {
      setOpening((count) => count + 1)
      setProblem(null)
    }
    setOpen(!open)
  }
  /** Close the opened part and hand the keyboard back to the arrow that opened it. */
  const close = () => {
    document.getElementById(arrowId)?.focus()
    setOpen(false)
  }
  return (
    <li className={open ? 'rs-row rf-row rf-row--open' : 'rs-row rf-row'} aria-busy={busy || undefined}>
      <div className="rf-row__head">
        <div className="rs-main">
          <div className="rs-line">
            <span className="rs-name">
              {failing && (
                <span className="rs-alert">
                  <IconAlert size={14} label="This source is failing" />
                </span>
              )}
              {source.name}
            </span>
            {source.kind && (
              <span className="rf-kind" title={KIND_MEANING[source.kind]}>
                {KIND_LABELS[source.kind]}
              </span>
            )}
            {source.page && (
              <span className="rf-kind" title={PAGE_MEANING}>
                Page
              </span>
            )}
            {source.builtin && (
              <span className="rf-kind" title={BUILTIN_MEANING}>
                Built-in
              </span>
            )}
            <span className={STATE_CLASS[source.state]}>{stateLabel(source)}</span>
          </div>
          <p className={failing ? 'rs-problem' : 'r-meta'}>{sourceSentence(source)}</p>
          <p className="r-meta">{countsLine(source)}</p>
          {/* A failing row says when the source last worked, so a one-off reads differently from a dead source. */}
          {failing && <p className="r-meta">{lastGoodLine(source)}</p>}
          {/* Closed, the row says what the last test found; opened, the same words stand beside the test button. */}
          {note && !open && (
            <p className={note.ok ? 'rf-testnote' : 'rs-problem'} aria-live="polite">
              {note.text}
            </p>
          )}
        </div>
        <div className="rs-actions">
          {/* A failing source is the one case where a test is wanted at once, so it is one press away. */}
          {failing && !open && (
            <Button variant="secondary" size="sm" disabled={note?.testing === true} onClick={() => onAction('test', source)}>
              Test again
            </Button>
          )}
          <Switch label={`${source.name} on or off`} checked={source.enabled} onChange={(next) => onToggle(source, next)} />
          <IconButton
            id={arrowId}
            label={`Details of ${source.name}`}
            icon={<IconExpand size={16} className="rf-row__arrow" />}
            size="sm"
            aria-expanded={open}
            aria-controls={open ? editorId : undefined}
            onClick={toggleOpen}
          />
        </div>
      </div>
      {open && (
        <SourceEditor
          // New fields for each opening, and whenever the source itself changed: a second open row
          // of the same source, or a half-stored save, must not keep values that are no longer true.
          key={`${opening}|${source.name}|${source.address}|${source.kind}|${source.general}|${source.areas.join(',')}|${source.search_words}`}
          id={editorId}
          problem={problem}
          onProblem={setProblem}
          onPartlySaved={onChanged}
          source={source}
          areas={areas}
          note={note}
          onTest={() => onAction('test', source)}
          onFix={() => onAction('fix', source)}
          onRemove={() => onAction('remove', source)}
          onCancel={close}
          onSaved={() => {
            onAction('clear', source)
            close()
            onChanged()
          }}
        />
      )}
    </li>
  )
}
