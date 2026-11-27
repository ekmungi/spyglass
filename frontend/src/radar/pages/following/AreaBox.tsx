// AreaBox: one area of interest as the shared row that opens. The closed row shows the name, how many
// sources read for the area and its stories of 30 days, with the area's menu beside it; the open row
// shows what the reader wants to know, the details as chips, and the sources one row each. An area
// that nothing reads for says so and offers "Find sources", which hands the request to the assistant.
import { Button, IconButton, IconMore, Menu, Pill, SectionRow } from '../../ui'
import { SourceRow, type SourceAction } from './SourceRow'
import type { TestNote } from './useFollowingChanges'
import type { FollowingArea, FollowingSource } from './types'
import { plural } from './words'

/** What the menu of an area can ask for. */
export type AreaAction = 'edit' | 'up' | 'down' | 'remove'

export interface AreaBoxProps {
  area: FollowingArea
  /** Where the area stands in the list, to disable "Move up" at the top and "Move down" at the bottom. */
  index: number
  total: number
  /** The sources that have a change on their way, and what the last test of each found. */
  busy: ReadonlySet<number>
  notes: Readonly<Record<number, TestNote>>
  onAreaAction: (action: AreaAction, area: FollowingArea) => void
  onFindSources: (area: FollowingArea) => void
  onToggle: (source: FollowingSource, enabled: boolean) => void
  onSourceAction: (action: SourceAction, source: FollowingSource) => void
  /** The reader's areas, for the choice inside an opened source row. */
  areaChoices: ReadonlyArray<{ key: string; label: string }>
  /** Called after a source row stored a change. */
  onSourceChanged: () => void
}

/** The box of one area; it is open at first, and the reader's choice is remembered. */
export function AreaBox({ area, index, total, busy, notes, onAreaAction, onFindSources, onToggle, onSourceAction, areaChoices, onSourceChanged }: AreaBoxProps) {
  const note = `${plural(area.sources.length, 'source', 'sources')} · ${plural(area.stories_30d, 'story', 'stories')} in 30 days`
  const items: Array<{ id: AreaAction; label: string; disabled?: boolean }> = [
    { id: 'edit', label: 'Edit…' },
    { id: 'up', label: 'Move up', disabled: index === 0 },
    { id: 'down', label: 'Move down', disabled: index === total - 1 },
    { id: 'remove', label: 'Remove…' },
  ]
  return (
    <SectionRow
      id={`following-area-${area.key}`}
      title={area.label}
      note={note}
      defaultOpen
      actions={
        <Menu
          label={`Actions for ${area.label}`}
          items={items.map((item) => ({ ...item, onSelect: () => onAreaAction(item.id, area) }))}
          trigger={<IconButton label={`Actions for ${area.label}`} icon={<IconMore size={16} />} size="sm" />}
        />
      }
    >
      {area.description && <p className="rf-description">{area.description}</p>}
      {area.details.length > 0 && (
        <ul className="rf-details" aria-label={`Details of ${area.label}`}>
          {area.details.map((detail) => (
            <li key={detail}>
              <Pill>{detail}</Pill>
            </li>
          ))}
        </ul>
      )}
      {area.sources.length === 0 ? (
        <div className="rf-nothing">
          <p className="r-meta">Nothing reads for this area yet</p>
          <Button variant="secondary" size="sm" onClick={() => onFindSources(area)}>
            Find sources
          </Button>
        </div>
      ) : (
        <ul className="r-rows">
          {area.sources.map((source) => (
            <SourceRow key={source.id} source={source} areas={areaChoices} busy={busy.has(source.id)} note={notes[source.id]} onToggle={onToggle} onAction={onSourceAction} onChanged={onSourceChanged} />
          ))}
        </ul>
      )}
    </SectionRow>
  )
}
