// Tests for the strip of tabs: one selected tab, a click or an arrow key chooses another, an alert mark is
// read out by its own text, and a strip wider than its space shows arrows, answers the mouse wheel and keeps
// the chosen tab in view.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Tabs, type TabItem } from './Tabs'

const TABS: TabItem[] = [
  { key: 'everything', label: 'Everything' },
  { key: 'missed', label: 'Missed', count: 12 },
  { key: 'saved', label: 'Saved' },
]

describe('Tabs', () => {
  it('is a named tab list with exactly the chosen tab selected', () => {
    render(<Tabs tabs={TABS} value="missed" onChange={() => undefined} label="Views" />)
    const list = screen.getByRole('tablist', { name: 'Views' })
    expect(list).toBeInTheDocument()
    const selected = screen.getAllByRole('tab').filter((tab) => tab.getAttribute('aria-selected') === 'true')
    expect(selected).toHaveLength(1)
    expect(selected[0]).toHaveAccessibleName('Missed 12')
    // Only the selected tab is a tab stop; the arrows move between the others.
    expect(selected[0]).toHaveAttribute('tabindex', '0')
    expect(screen.getByRole('tab', { name: 'Saved' })).toHaveAttribute('tabindex', '-1')
  })

  it('keeps the first tab as the tab stop when no tab matches the value', () => {
    render(<Tabs tabs={TABS} value="watch" onChange={() => undefined} label="Views" />)
    expect(screen.getAllByRole('tab').filter((tab) => tab.getAttribute('aria-selected') === 'true')).toHaveLength(0)
    expect(screen.getByRole('tab', { name: 'Everything' })).toHaveAttribute('tabindex', '0')
  })

  it('calls onChange with the key of the clicked tab', () => {
    const onChange = vi.fn()
    render(<Tabs tabs={TABS} value="everything" onChange={onChange} label="Views" />)
    fireEvent.click(screen.getByRole('tab', { name: 'Saved' }))
    expect(onChange).toHaveBeenCalledWith('saved')
  })

  it('moves the selection to the next tab with ArrowRight and back with ArrowLeft', () => {
    const onChange = vi.fn()
    render(<Tabs tabs={TABS} value="everything" onChange={onChange} label="Views" />)
    const first = screen.getByRole('tab', { name: 'Everything' })
    fireEvent.keyDown(first, { key: 'ArrowRight' })
    expect(onChange).toHaveBeenLastCalledWith('missed')
    expect(screen.getByRole('tab', { name: /^Missed/ })).toHaveFocus()
    fireEvent.keyDown(first, { key: 'ArrowLeft' })
    // From the first tab, the left arrow wraps round to the last.
    expect(onChange).toHaveBeenLastCalledWith('saved')
  })

  it('gives an alert mark its text as accessible name', () => {
    const tabs: TabItem[] = [...TABS, { key: 'feeds', label: 'Feeds', alert: 'One feed is failing' }]
    render(<Tabs tabs={tabs} value="everything" onChange={() => undefined} label="Sources" />)
    expect(screen.getByRole('img', { name: 'One feed is failing' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /^Feeds/ })).toContainElement(screen.getByRole('img', { name: 'One feed is failing' }))
  })

  it('puts the title of a tab on its button as hover text, and leaves the others without one', () => {
    const tabs: TabItem[] = [{ key: 'a', label: 'First', title: 'The first one' }, { key: 'b', label: 'Second' }]
    render(<Tabs tabs={tabs} value="a" onChange={() => undefined} label="Views" />)
    expect(screen.getByRole('tab', { name: 'First' })).toHaveAttribute('title', 'The first one')
    expect(screen.getByRole('tab', { name: 'Second' })).not.toHaveAttribute('title')
  })

  it('draws the lighter look of a second strip when quiet', () => {
    const { container } = render(<Tabs tabs={TABS} value="saved" onChange={() => undefined} label="Sections" quiet />)
    expect(container.firstElementChild).toHaveClass('r-tabs', 'r-tabs--quiet')
  })
})

/** A strip of eight tabs, each 90px wide with a 10px gap, for the tests of a strip that overflows. */
const MANY: TabItem[] = Array.from({ length: 8 }, (_, index) => ({ key: `t${index}`, label: `Tab ${index}` }))

/**
 * jsdom has no layout, so these tests give the strip a size: the list is `clientWidth` wide and its tabs add up
 * to `scrollWidth`. Scrolling is simulated on the element and answers with a scroll event, as a browser does.
 */
function mockLayout(geometry: { scrollWidth: number; clientWidth: number }) {
  const state = { left: 0, scrolls: [] as { left: number; behavior?: string; by: boolean }[] }
  const isList = (el: HTMLElement) => el.getAttribute('role') === 'tablist'
  const proto = HTMLElement.prototype
  const define = (name: string, descriptor: PropertyDescriptor) => Object.defineProperty(proto, name, { configurable: true, ...descriptor })
  define('scrollWidth', { get() { return isList(this as HTMLElement) ? geometry.scrollWidth : 0 } })
  define('clientWidth', { get() { return isList(this as HTMLElement) ? geometry.clientWidth : 0 } })
  define('scrollLeft', {
    get() { return isList(this as HTMLElement) ? state.left : 0 },
    set(value: number) { if (isList(this as HTMLElement)) state.left = Math.max(0, Math.min(value, geometry.scrollWidth - geometry.clientWidth)) },
  })
  define('offsetLeft', { get() { const el = this as HTMLElement; return Array.from(el.parentElement?.children ?? []).indexOf(el) * 100 } })
  define('offsetWidth', { get() { return 90 } })
  const move = (el: HTMLElement, left: number, behavior: string | undefined, by: boolean) => {
    state.scrolls.push({ left, behavior, by })
    el.scrollLeft = by ? el.scrollLeft + left : left
    el.dispatchEvent(new Event('scroll'))
  }
  define('scrollBy', { value(this: HTMLElement, options: ScrollToOptions) { move(this, options.left ?? 0, options.behavior, true) } })
  define('scrollTo', { value(this: HTMLElement, options: ScrollToOptions) { move(this, options.left ?? 0, options.behavior, false) } })
  return state
}

/** Answers the reader's "reduce motion" setting the way the browser's media query does. */
function mockReducedMotion(reduced: boolean) {
  window.matchMedia = vi.fn((query: string) => ({ matches: reduced && query.includes('reduce'), media: query, addEventListener: () => undefined, removeEventListener: () => undefined })) as unknown as typeof window.matchMedia
}

describe('Tabs that are wider than their space', () => {
  beforeEach(() => mockReducedMotion(false))
  afterEach(() => {
    cleanup()
    for (const name of ['scrollWidth', 'clientWidth', 'scrollLeft', 'offsetLeft', 'offsetWidth', 'scrollBy', 'scrollTo']) {
      Reflect.deleteProperty(HTMLElement.prototype, name)
    }
    Reflect.deleteProperty(window, 'matchMedia')
  })

  it('shows no arrow when every tab fits', () => {
    mockLayout({ scrollWidth: 300, clientWidth: 300 })
    render(<Tabs tabs={MANY.slice(0, 3)} value="t0" onChange={() => undefined} label="Views" />)
    expect(screen.queryByRole('button', { name: 'Show more tabs' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Show earlier tabs' })).toBeNull()
  })

  it('shows the arrow for the hidden right side only, and scrolls most of the visible width smoothly on a click', () => {
    const state = mockLayout({ scrollWidth: 800, clientWidth: 300 })
    render(<Tabs tabs={MANY} value="t0" onChange={() => undefined} label="Views" />)
    expect(screen.queryByRole('button', { name: 'Show earlier tabs' })).toBeNull()
    const more = screen.getByRole('button', { name: 'Show more tabs' })
    expect(more.tagName).toBe('BUTTON')
    expect(more).not.toHaveAttribute('tabindex', '-1')
    fireEvent.click(more)
    const last = state.scrolls[state.scrolls.length - 1]
    expect(last).toEqual({ left: 240, behavior: 'smooth', by: true })
    // Having moved, tabs are hidden on the left too, so that arrow appears.
    expect(screen.getByRole('button', { name: 'Show earlier tabs' })).toBeInTheDocument()
  })

  it('shows only the left arrow at the far end, and scrolls back on a click', () => {
    const state = mockLayout({ scrollWidth: 800, clientWidth: 300 })
    render(<Tabs tabs={MANY} value="t0" onChange={() => undefined} label="Views" />)
    const list = screen.getByRole('tablist')
    act(() => {
      list.scrollLeft = 500
      list.dispatchEvent(new Event('scroll'))
    })
    expect(screen.queryByRole('button', { name: 'Show more tabs' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Show earlier tabs' }))
    expect(state.scrolls[state.scrolls.length - 1]).toEqual({ left: -240, behavior: 'smooth', by: true })
  })

  it('scrolls without animation when the reader asked for reduced motion', () => {
    const state = mockLayout({ scrollWidth: 800, clientWidth: 300 })
    mockReducedMotion(true)
    render(<Tabs tabs={MANY} value="t0" onChange={() => undefined} label="Views" />)
    fireEvent.click(screen.getByRole('button', { name: 'Show more tabs' }))
    expect(state.scrolls[state.scrolls.length - 1].behavior).toBe('auto')
  })

  it('turns the mouse wheel over the strip into sideways scrolling, and leaves the page alone when nothing overflows', () => {
    mockLayout({ scrollWidth: 800, clientWidth: 300 })
    render(<Tabs tabs={MANY} value="t0" onChange={() => undefined} label="Views" />)
    const list = screen.getByRole('tablist')
    const wheel = new WheelEvent('wheel', { deltaY: 120, cancelable: true, bubbles: true })
    list.dispatchEvent(wheel)
    expect(list.scrollLeft).toBe(120)
    expect(wheel.defaultPrevented).toBe(true)
    cleanup()
    mockLayout({ scrollWidth: 300, clientWidth: 300 })
    render(<Tabs tabs={MANY.slice(0, 3)} value="t0" onChange={() => undefined} label="Views" />)
    const fits = new WheelEvent('wheel', { deltaY: 120, cancelable: true, bubbles: true })
    screen.getByRole('tablist').dispatchEvent(fits)
    expect(fits.defaultPrevented).toBe(false)
  })

  it('lets the page scroll once the strip is at its end in the wheel direction', () => {
    mockLayout({ scrollWidth: 800, clientWidth: 300 })
    render(<Tabs tabs={MANY} value="t0" onChange={() => undefined} label="Views" />)
    const list = screen.getByRole('tablist')
    const up = new WheelEvent('wheel', { deltaY: -120, cancelable: true, bubbles: true })
    list.dispatchEvent(up)
    expect(up.defaultPrevented).toBe(false)
  })

  it('scrolls the chosen tab into view when the page opens on a hidden tab, and again when the choice changes', () => {
    const state = mockLayout({ scrollWidth: 800, clientWidth: 300 })
    const { rerender } = render(<Tabs tabs={MANY} value="t6" onChange={() => undefined} label="Views" />)
    const list = screen.getByRole('tablist')
    // Tab 6 spans 600 to 690, so the strip must have moved right to show it; the first move is not animated.
    expect(list.scrollLeft).toBeGreaterThanOrEqual(690 - 300)
    expect(state.scrolls[0].behavior).toBe('auto')
    rerender(<Tabs tabs={MANY} value="t0" onChange={() => undefined} label="Views" />)
    expect(list.scrollLeft).toBe(0)
    expect(state.scrolls[state.scrolls.length - 1].behavior).toBe('smooth')
  })

  it('does not move a strip whose chosen tab is already in view', () => {
    const state = mockLayout({ scrollWidth: 800, clientWidth: 300 })
    render(<Tabs tabs={MANY} value="t1" onChange={() => undefined} label="Views" />)
    expect(state.scrolls).toHaveLength(0)
  })

  it('keeps the arrow keys moving between tabs and the arrows out of the tab list', () => {
    mockLayout({ scrollWidth: 800, clientWidth: 300 })
    const onChange = vi.fn()
    render(<Tabs tabs={MANY} value="t0" onChange={onChange} label="Views" />)
    fireEvent.keyDown(screen.getByRole('tab', { name: 'Tab 0' }), { key: 'ArrowRight' })
    expect(onChange).toHaveBeenLastCalledWith('t1')
    expect(screen.getByRole('tablist')).not.toContainElement(screen.getByRole('button', { name: 'Show more tabs' }))
  })

  it('paints the arrows above the strip, whose mask would otherwise hide the one at the start', () => {
    const css = readFileSync(resolve(__dirname, 'primitives.css'), 'utf8')
    expect(css).toMatch(/\.r-tabs__arrow\s*\{[^}]*z-index:\s*1/)
  })

  it('hides the scroll bar of the strip', () => {
    const css = readFileSync(resolve(__dirname, 'primitives.css'), 'utf8')
    expect(css).toMatch(/\.r-tabs__list\s*\{[^}]*scrollbar-width:\s*none/)
    expect(css).toMatch(/\.r-tabs__list::-webkit-scrollbar\s*\{[^}]*display:\s*none/)
  })
})
