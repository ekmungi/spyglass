// SourceRow: one source on the Following page: its name, a small tag for its kind, its state in words
// with the sentence about it, its two counts, an on/off switch and the menu of actions.
import { IconAlert, IconButton, IconMore, Menu } from '../../ui'
import { Switch } from '../sources/Switch'
import type { TestNote } from './useFollowingChanges'
import { KIND_LABELS, KIND_MEANING, type FollowingSource } from './types'
import { countsLine, sourceSentence, stateLabel } from './words'

/** What the menu of a source can ask for. */
export type SourceAction = 'areas' | 'general' | 'kind' | 'test' | 'rename' | 'remove'

export interface SourceRowProps {
  source: FollowingSource
  /** True while a change to this source is on its way to the service. The controls stay enabled, so focus is never lost. */
  busy: boolean
  /** What the last test of this source found, shown under its counts. */
  note?: TestNote
  onToggle: (source: FollowingSource, enabled: boolean) => void
  onAction: (action: SourceAction, source: FollowingSource) => void
}

const STATE_CLASS = { working: 'rs-ok', failing: 'rs-problem', quiet: 'r-meta', off: 'r-meta' } as const

/** One row of a list of sources. A failing source carries a red alert mark before its name. */
export function SourceRow({ source, busy, note, onToggle, onAction }: SourceRowProps) {
  const failing = source.state === 'failing'
  const items: Array<{ id: SourceAction; label: string }> = [
    { id: 'areas', label: 'Change its areas…' },
    { id: 'general', label: 'Make it general' },
    { id: 'kind', label: 'Set its kind…' },
    { id: 'test', label: 'Test now' },
    // A ready-made source has a fixed name.
    ...(source.builtin === null ? [{ id: 'rename' as const, label: 'Rename…' }] : []),
    { id: 'remove', label: 'Remove…' },
  ]
  return (
    <li className="rs-row" aria-busy={busy || undefined}>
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
          <span className={STATE_CLASS[source.state]}>{stateLabel(source)}</span>
        </div>
        <p className={failing ? 'rs-problem' : 'r-meta'}>{sourceSentence(source)}</p>
        <p className="r-meta">{countsLine(source)}</p>
        {note && (
          <p className={note.ok ? 'rf-testnote' : 'rs-problem'} aria-live="polite">
            {note.text}
          </p>
        )}
      </div>
      <div className="rs-actions">
        <Switch label={`${source.name} on or off`} checked={source.enabled} onChange={(next) => onToggle(source, next)} />
        <Menu
          label={`Actions for ${source.name}`}
          items={items.map((item) => ({ id: item.id, label: item.label, onSelect: () => onAction(item.id, source) }))}
          trigger={<IconButton label={`Actions for ${source.name}`} icon={<IconMore size={16} />} size="sm" />}
        />
      </div>
    </li>
  )
}
