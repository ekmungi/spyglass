// SectionRow: one section of a page drawn as a row that opens in place. Every page that groups its content
// into sections (Sources, Profile, Settings) uses it. The closed row shows the heading, an optional short
// note and an arrow; the open row shows its content under the heading. Open or closed is remembered per
// section, and a row never hides a problem (see below).
import './sectionRow.css'
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { IconExpand } from './icons'
import { HoldContext, type Hold } from './keepOpen'
import { SectionListContext, useSectionListMember } from './sectionListContext'
import { takePendingScroll, subscribeSections, useSectionOpen } from './sectionStore'

/**
 * What counts as a problem inside a row: an error message, an alert, a field marked invalid, a line that says
 * something is not working. A row with one of these in it is open, and cannot be closed, until it is gone.
 */
const PROBLEM = '[role="alert"], .r-error-text, .rs-problem, .rpl-problem, [aria-invalid="true"]'

export interface SectionRowProps {
  /** A stable name for the section, unique in the interface. It is the id of the title and the key of the remembered state. */
  id: string
  /** The section's own name. */
  title: string
  /** A short quiet line shown on the closed row too ("3 working"); read out as the button's description. */
  note?: ReactNode
  /** Whether the row is open on the reader's first visit, before any choice is remembered. */
  defaultOpen?: boolean
  /** True while the page knows of something here that must stay in view (unsaved edits). */
  keepOpen?: boolean
  /** Controls shown beside the heading (a menu of actions for this section); they sit outside the toggle, so a closed row keeps them. */
  actions?: ReactNode
  /** The heading level; h2 on a page, h3 for a row inside another section. */
  as?: 'h2' | 'h3'
  children: ReactNode
}

/** A section as a row that opens. The content stays in the page when the row is closed, only hidden, so typed text is kept. */
export function SectionRow({ id, title, note, defaultOpen = false, keepOpen = false, actions, as: Heading = 'h2', children }: SectionRowProps) {
  const [stored, setStored] = useSectionOpen(id, defaultOpen)
  const [holds, setHolds] = useState<ReadonlySet<string>>(() => new Set())
  const [problem, setProblem] = useState(false)
  const rowRef = useRef<HTMLElement>(null)
  const bodyRef = useRef<HTMLDivElement>(null)
  // The title keeps the section's own id (the heading id the pages and their tests have always used); the
  // other parts are named from it with a prefix, so no other id starts the way a section's id does.
  const titleId = id
  const noteId = `note-${id}`
  const bodyId = `body-${id}`
  const hintId = `hint-${id}`

  const hold = useCallback<Hold>((token, active) => {
    setHolds((current) => {
      if (current.has(token) === active) return current
      const next = new Set(current)
      if (active) next.add(token)
      else next.delete(token)
      return next
    })
  }, [])

  // A problem anywhere in the content is found when the content changes, also while the row is closed.
  useLayoutEffect(() => {
    const body = bodyRef.current
    if (!body) return
    const look = () => setProblem(body.querySelector(PROBLEM) !== null)
    look()
    const watcher = new MutationObserver(look)
    watcher.observe(body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['class', 'role', 'aria-invalid'] })
    return () => watcher.disconnect()
  }, [])

  const pinned = keepOpen || holds.size > 0 || problem
  const open = stored || pinned
  // A pinned row is also remembered as open, so the page does not fold up under the reader once the problem is solved.
  useEffect(() => {
    if (pinned && !stored) setStored(true)
  }, [pinned, stored, setStored])
  // Inside a SectionList, the list's open-all icon counts this row (unless pinned) and sets it as the arrow would.
  useSectionListMember(open, pinned, setStored)

  // A link that points into this section: scroll to it (even while the row is still closed, its heading shows).
  // Runs after every render, because the row may only become visible later (its tab was chosen).
  useEffect(() => {
    const scroll = () => {
      const row = rowRef.current
      if (row && !row.closest('[hidden]') && takePendingScroll(id)) row.scrollIntoView?.({ block: 'start' })
    }
    scroll()
    return subscribeSections(scroll)
  })

  return (
    <section ref={rowRef} className={`r-srow${open ? ' r-srow--open' : ''}${actions ? ' r-srow--actions' : ''}`}>
      <Heading className="r-srow__heading">
        <button
          type="button"
          className="r-srow__toggle"
          aria-expanded={open}
          aria-controls={bodyId}
          aria-labelledby={titleId}
          aria-describedby={[note ? noteId : '', pinned ? hintId : ''].filter(Boolean).join(' ') || undefined}
          aria-disabled={pinned || undefined}
          onClick={() => {
            if (!pinned) setStored(!open)
          }}
        >
          <span id={titleId} className="r-srow__title">
            {title}
          </span>
          {note && (
            <span id={noteId} className="r-srow__note">
              {note}
            </span>
          )}
          {actions && <span className="r-srow__reserve" aria-hidden="true" />}
          <IconExpand size={16} className="r-srow__chevron" />
        </button>
      </Heading>
      {actions && <div className="r-srow__actions">{actions}</div>}
      {pinned && (
        <span id={hintId} className="r-sr-only">
          This part stays open while something here needs your attention.
        </span>
      )}
      <div ref={bodyRef} id={bodyId} role="region" aria-labelledby={titleId} className="r-srow__body" hidden={!open}>
        <HoldContext.Provider value={hold}>
          {/* A section inside this one belongs to no list of the page's: the page's icon leaves it alone. */}
          <SectionListContext.Provider value={null}>{children}</SectionListContext.Provider>
        </HoldContext.Provider>
      </div>
    </section>
  )
}
