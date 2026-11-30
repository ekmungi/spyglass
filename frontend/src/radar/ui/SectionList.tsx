// SectionList: a list of sections that open (SectionRow) with one quiet icon on a slim line above the first,
// which closes every section while any is open and opens them all when none is. The icon shows only for two
// or more sections, counted as drawn; a section held open because something in it needs attention stays
// open and does not count. Each press goes through the section's own remembered setter.
import './sectionRow.css'
import { useCallback, useState, type ReactNode } from 'react'
import { IconButton } from './IconButton'
import { IconCloseAll, IconOpenAll } from './icons'
import { SectionListContext, type ListMember, type ReportMember } from './sectionListContext'
import { Tooltip } from './Tooltip'

/** The fewest sections a list needs before its icon is drawn: with one, opening or closing all changes nothing a press on its arrow would not. */
const MIN_SECTIONS = 2

export interface SectionListProps {
  /** True while the list is out of sight (a tab that is not chosen keeps its sections in the page): no icon is drawn. */
  hidden?: boolean
  children: ReactNode
}

/** Two reports of one section that would draw the same icon and press the same way. */
function sameMember(a: ListMember | undefined, b: ListMember): boolean {
  return a !== undefined && a.open === b.open && a.held === b.held && a.setOpen === b.setOpen
}

/** The sections of one list, with the open-all and close-all icon above the first when there are two or more. */
export function SectionList({ hidden = false, children }: SectionListProps) {
  const [members, setMembers] = useState<ReadonlyMap<string, ListMember>>(() => new Map())

  // Stable, so a section re-reports only when its own state changes. An unchanged report keeps the same map,
  // so it does not draw the list again.
  const report = useCallback<ReportMember>((key, member) => {
    setMembers((current) => {
      if (member === null ? !current.has(key) : sameMember(current.get(key), member)) return current
      const next = new Map(current)
      if (member === null) next.delete(key)
      else next.set(key, member)
      return next
    })
  }, [])

  const counted = [...members.values()].filter((member) => !member.held)
  const anyOpen = counted.some((member) => member.open)
  // Only the sections the press changes are set, so a section already as wanted keeps no stored choice of its own.
  const press = () =>
    counted.filter((member) => member.open === anyOpen).forEach((member) => member.setOpen(!anyOpen))

  return (
    <SectionListContext.Provider value={report}>
      {!hidden && members.size >= MIN_SECTIONS && (
        <div className="r-srow-all">
          {/* The tooltip is the short word; the button's name says what it acts on. It says "parts", the word the
              rows' own hint uses, because the reader never sees "section" (it was the old name of an area). */}
          <Tooltip label={anyOpen ? 'Close all' : 'Open all'} side="bottom">
            <IconButton
              size="sm"
              tooltip={false}
              label={anyOpen ? 'Close all parts' : 'Open all parts'}
              icon={anyOpen ? <IconCloseAll size={16} /> : <IconOpenAll size={16} />}
              // Every section held open: a press could change nothing. Kept in place, so the page does not jump.
              disabled={counted.length === 0}
              onClick={press}
            />
          </Tooltip>
        </div>
      )}
      {children}
    </SectionListContext.Provider>
  )
}
