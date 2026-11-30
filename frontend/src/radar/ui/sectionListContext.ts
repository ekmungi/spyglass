// sectionListContext: how a SectionRow tells the nearest SectionList whether it is open, whether something in
// it holds it open, and how to open or close it. SectionList provides the context; a row joins with
// useSectionListMember. A row's own content gets no list (SectionRow provides null), so a section inside
// another section never counts for the outer list.
import { createContext, useContext, useId, useLayoutEffect } from 'react'

/** What a list knows of one of its sections. */
export interface ListMember {
  /** Whether the section is open now, as drawn. */
  open: boolean
  /** True while something in the section needs attention and keeps it open: it is not counted and not closed. */
  held: boolean
  /** The section's remembered setter: a call is the same as a press on the section's own arrow. */
  setOpen: (open: boolean) => void
}

/** Tell the list about a section under its key, or (with null) that the section has left the page. */
export type ReportMember = (key: string, member: ListMember | null) => void

/** Provided by SectionList; null outside a list and inside a section's content. */
export const SectionListContext = createContext<ReportMember | null>(null)

/**
 * Join the nearest SectionList with this section's state, kept up to date on every change, and leave it when
 * the section leaves the page. Does nothing outside a list. A layout effect, so the icon is drawn in the same
 * paint as the sections and never flashes in late.
 */
export function useSectionListMember(open: boolean, held: boolean, setOpen: (open: boolean) => void): void {
  const report = useContext(SectionListContext)
  const key = useId()
  useLayoutEffect(() => {
    if (!report) return
    report(key, { open, held, setOpen })
    return () => report(key, null)
  }, [report, key, open, held, setOpen])
}
