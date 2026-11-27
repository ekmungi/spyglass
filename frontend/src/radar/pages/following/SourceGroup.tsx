// SourceGroup: a box of sources that belong to no single area: the general outlets, which serve every
// area, and the sources not yet assigned, whose stories are still judged against every area.
import { SectionRow } from '../../ui'
import { SourceRow, type SourceAction } from './SourceRow'
import type { FollowingSource } from './types'
import type { TestNote } from './useFollowingChanges'

export interface SourceGroupProps {
  id: string
  title: string
  /** One sentence under the heading that says what the box holds. */
  intro: string
  /** What the box says while it holds no source; without it, an empty group is not shown at all. */
  emptyText?: string
  sources: readonly FollowingSource[]
  busy: ReadonlySet<number>
  notes: Readonly<Record<number, TestNote>>
  onToggle: (source: FollowingSource, enabled: boolean) => void
  onAction: (action: SourceAction, source: FollowingSource) => void
}

/** A box with a sentence about it and its sources, one row each; nothing at all when it holds none. */
export function SourceGroup({ id, title, intro, emptyText, sources, busy, notes, onToggle, onAction }: SourceGroupProps) {
  if (sources.length === 0 && !emptyText) return null
  return (
    <SectionRow id={id} title={title} note={sources.length > 0 ? `${sources.length}` : undefined} defaultOpen>
      <p className="rf-description">{sources.length === 0 ? emptyText : intro}</p>
      <ul className="r-rows">
        {sources.map((source) => (
          <SourceRow key={source.id} source={source} busy={busy.has(source.id)} note={notes[source.id]} onToggle={onToggle} onAction={onAction} />
        ))}
      </ul>
    </SectionRow>
  )
}
