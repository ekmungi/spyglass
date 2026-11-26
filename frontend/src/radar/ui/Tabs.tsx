// Tabs: a strip of text tabs with a line under the selected one. It never wraps; a strip wider than its space
// scrolls sideways, with an arrow button at each end that has hidden tabs, the mouse wheel turned into sideways
// scrolling, and the chosen tab kept in view. Each tab may carry small text (a count) and a red alert mark. The
// selected tab is the caller's state: the strip only reports which tab the reader chose.
import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from 'react'
import { IconAlert, IconNext, IconPrevious } from './icons'

export interface TabItem {
  key: string
  label: string
  /** Small text after the label, such as a count. */
  count?: string | number
  /** When set, a red exclamation mark follows the label; this text is its accessible name. */
  alert?: string
  /** Hover text for the tab, for a longer explanation than its label. */
  title?: string
}

export interface TabsProps {
  tabs: TabItem[]
  /** The key of the selected tab. */
  value: string
  onChange: (key: string) => void
  /** The accessible name of the tab list. */
  label: string
  /** The lighter look of a second strip under a first one: no line, the selected tab in the accent. */
  quiet?: boolean
}

/** The share of the visible width that one click on an arrow scrolls; the rest keeps the reader's place. */
const ARROW_STEP = 0.8
/** The room an arrow button takes at an edge, in pixels: a tab that is scrolled into view keeps clear of it. */
const ARROW_ROOM = 40
/** Pixels of rounding error in the scroll position that do not count as a hidden tab. */
const EDGE_SLACK = 1

/** Which ends of the strip hide tabs. */
interface Edges {
  start: boolean
  end: boolean
}

/** How to move: not animated when the reader asked for reduced motion, smooth otherwise. */
function scrollBehavior(): ScrollBehavior {
  const reduced = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
  return reduced ? 'auto' : 'smooth'
}

/** Which ends of `list` hide tabs, from its width, its content width and its scroll position. */
function edgesOf(list: HTMLElement): Edges {
  const room = list.scrollWidth - list.clientWidth
  return { start: list.scrollLeft > EDGE_SLACK, end: room > EDGE_SLACK && list.scrollLeft < room - EDGE_SLACK }
}

/**
 * A strip of tabs (role="tablist"). A click, or the left and right arrow keys, choose a tab and call
 * `onChange` with its key; the arrows wrap round at the ends and move the focus with the selection.
 * Only the selected tab is a tab stop, as in the ARIA tabs pattern.
 * `label` names the list for screen readers; `quiet` gives it the look of a second strip.
 * When the tabs run wider than the space, an arrow button appears at each end that hides tabs, and the mouse
 * wheel over the strip scrolls it sideways.
 */
export function Tabs({ tabs, value, onChange, label, quiet = false }: TabsProps) {
  const buttons = useRef<(HTMLButtonElement | null)[]>([])
  const list = useRef<HTMLDivElement | null>(null)
  const placed = useRef(false)
  const [edges, setEdges] = useState<Edges>({ start: false, end: false })

  /** Reads which ends hide tabs, and renders again only when that changed. */
  const measure = () => {
    const element = list.current
    if (!element) return
    const next = edgesOf(element)
    setEdges((previous) => (previous.start === next.start && previous.end === next.end ? previous : next))
  }

  // Measure after every render that can change the strip's width, and whenever it is scrolled or resized.
  useLayoutEffect(measure)
  useEffect(() => {
    const element = list.current
    if (!element) return undefined
    element.addEventListener('scroll', measure)
    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(measure) : null
    observer?.observe(element)
    return () => {
      element.removeEventListener('scroll', measure)
      observer?.disconnect()
    }
  }, [])

  // The wheel turns sideways only while the strip can move that way; at its end the page scrolls as usual.
  // It is a native listener because React's wheel handlers are passive and could not stop the page.
  useEffect(() => {
    const element = list.current
    if (!element) return undefined
    const onWheel = (event: WheelEvent) => {
      if (Math.abs(event.deltaY) < Math.abs(event.deltaX) || event.deltaY === 0) return
      const room = element.scrollWidth - element.clientWidth
      const movesRight = event.deltaY > 0
      const canMove = room > EDGE_SLACK && (movesRight ? element.scrollLeft < room - EDGE_SLACK : element.scrollLeft > EDGE_SLACK)
      if (!canMove) return
      event.preventDefault()
      element.scrollLeft += event.deltaY * (event.deltaMode === 1 ? 16 : 1)
    }
    element.addEventListener('wheel', onWheel, { passive: false })
    return () => element.removeEventListener('wheel', onWheel)
  }, [])

  // Keep the chosen tab in view: the first time without animation, so a page that opens on a hidden tab
  // already shows it, and afterwards in the way the reader's motion setting allows.
  useEffect(() => {
    const element = list.current
    const tab = buttons.current[tabs.findIndex((item) => item.key === value)]
    if (!element || !tab) return
    const room = Math.max(0, element.scrollWidth - element.clientWidth)
    let target = element.scrollLeft
    if (tab.offsetLeft - ARROW_ROOM < element.scrollLeft) target = tab.offsetLeft - ARROW_ROOM
    else if (tab.offsetLeft + tab.offsetWidth + ARROW_ROOM > element.scrollLeft + element.clientWidth) target = tab.offsetLeft + tab.offsetWidth + ARROW_ROOM - element.clientWidth
    target = Math.min(room, Math.max(0, target))
    const behavior = placed.current ? scrollBehavior() : 'auto'
    placed.current = true
    if (Math.abs(target - element.scrollLeft) < EDGE_SLACK) return
    if (typeof element.scrollTo === 'function') element.scrollTo({ left: target, behavior })
    else element.scrollLeft = target
  }, [value, tabs])

  /** Scrolls the strip by most of its visible width, to the right (1) or to the left (-1). */
  const scrollByStep = (direction: 1 | -1) => {
    const element = list.current
    if (!element) return
    const left = direction * Math.round(element.clientWidth * ARROW_STEP)
    if (typeof element.scrollBy === 'function') element.scrollBy({ left, behavior: scrollBehavior() })
    else element.scrollLeft += left
  }

  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
    if (!step || tabs.length === 0) return
    event.preventDefault()
    const next = (index + step + tabs.length) % tabs.length
    onChange(tabs[next].key)
    buttons.current[next]?.focus()
  }

  // When no tab matches `value`, the first one is the tab stop, so the strip stays reachable by keyboard.
  const stop = Math.max(0, tabs.findIndex((tab) => tab.key === value))

  return (
    <div className={`r-tabs${quiet ? ' r-tabs--quiet' : ''}`}>
      {edges.start && (
        <button type="button" className="r-tabs__arrow r-tabs__arrow--start" aria-label="Show earlier tabs" onClick={() => scrollByStep(-1)}>
          <IconPrevious size={16} />
        </button>
      )}
      <div ref={list} className="r-tabs__list" role="tablist" aria-label={label}>
        {tabs.map((tab, index) => {
          const selected = tab.key === value
          return (
            <button
              key={tab.key}
              ref={(element) => {
                buttons.current[index] = element
              }}
              type="button"
              role="tab"
              className="r-tabs__tab"
              aria-selected={selected}
              tabIndex={index === stop ? 0 : -1}
              title={tab.title}
              onClick={() => onChange(tab.key)}
              onKeyDown={(event) => onKeyDown(event, index)}
            >
              {tab.label}
              {/* The space keeps the label and the count apart for a screen reader; the flex gap spaces them on screen. */}
              {tab.count !== undefined && (
                <>
                  {' '}
                  <span className="r-tabs__count">{tab.count}</span>
                </>
              )}
              {tab.alert && (
                <span className="r-tabs__alert">
                  <IconAlert size={14} label={tab.alert} />
                </span>
              )}
            </button>
          )
        })}
      </div>
      {edges.end && (
        <button type="button" className="r-tabs__arrow r-tabs__arrow--end" aria-label="Show more tabs" onClick={() => scrollByStep(1)}>
          <IconNext size={16} />
        </button>
      )}
    </div>
  )
}
