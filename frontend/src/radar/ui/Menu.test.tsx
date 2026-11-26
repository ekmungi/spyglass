// Tests for the Menu popover: it opens, it is kept inside the window when it would run off an edge,
// and Escape closes it wherever the focus is.
import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Menu } from './Menu'

afterEach(() => vi.restoreAllMocks())

function renderMenu() {
  render(<Menu label="Engines" items={[{ id: 'a', label: 'Claude Code', onSelect: () => undefined }]} trigger={<button type="button">Engine</button>} />)
  fireEvent.click(screen.getByRole('button', { name: 'Engine' }))
  return screen.getByRole('menu', { name: 'Engines' })
}

describe('Menu', () => {
  it('opens a list of items and leaves one that fits where it is', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1000 })
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ left: 300, right: 560, top: 0, bottom: 0, width: 260, height: 0, x: 300, y: 0, toJSON: () => ({}) })
    const list = renderMenu()
    expect(list).toBeInTheDocument()
    expect(screen.getByRole('menuitem', { name: 'Claude Code' })).toBeInTheDocument()
    expect(list.style.transform).toBe('')
  })

  it('slides left when the list would run off the right edge of the window', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1000 })
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ left: 800, right: 1060, top: 0, bottom: 0, width: 260, height: 0, x: 800, y: 0, toJSON: () => ({}) })
    const list = renderMenu()
    // 1060 is 68px past the 8px margin at 992.
    expect(list.style.transform).toBe('translateX(-68px)')
  })

  it('slides right when the list would run off the left edge', () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1000 })
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ left: -30, right: 230, top: 0, bottom: 0, width: 260, height: 0, x: -30, y: 0, toJSON: () => ({}) })
    const list = renderMenu()
    expect(list.style.transform).toBe('translateX(38px)')
  })

  it('escape closes an open menu with the focus outside', () => {
    render(
      <>
        <button type="button">Elsewhere</button>
        <Menu label="Engines" items={[{ id: 'a', label: 'Claude Code', onSelect: () => undefined }]} trigger={<button type="button">Engine</button>} />
      </>,
    )
    const trigger = screen.getByRole('button', { name: 'Engine' })
    fireEvent.click(trigger)
    expect(trigger).toHaveAttribute('aria-expanded', 'true')
    // The focus leaves the menu without a mousedown outside it (for example with Tab), and then the
    // reader presses Escape.
    const elsewhere = screen.getByRole('button', { name: 'Elsewhere' })
    elsewhere.focus()
    fireEvent.keyDown(elsewhere, { key: 'Escape' })
    expect(trigger).toHaveAttribute('aria-expanded', 'false')
  })
})

describe('Menu rows that carry more than a label', () => {
  const rows = (onSelect = () => undefined) => [
    { id: 'h', label: 'Engines', kind: 'heading' as const, onSelect },
    { id: 'a', label: 'Claude Code', kind: 'radio' as const, checked: true, icon: <span data-testid="mark">CC</span>, keepOpen: true, onSelect },
    { id: 'b', label: 'Gemini', kind: 'radio' as const, checked: false, onSelect },
    { id: 'n', label: 'This is the same setting as Settings.', kind: 'note' as const, onSelect },
    { id: 'l', label: 'Set up another engine', onSelect },
  ]

  it('marks choices as radio entries with their state, and shows the leading mark', () => {
    render(<Menu label="Engines" items={rows()} trigger={<button type="button">Engine</button>} />)
    fireEvent.click(screen.getByRole('button', { name: 'Engine' }))
    expect(screen.getByRole('menuitemradio', { name: /Claude Code/ })).toHaveAttribute('aria-checked', 'true')
    expect(screen.getByRole('menuitemradio', { name: 'Gemini' })).toHaveAttribute('aria-checked', 'false')
    expect(screen.getByTestId('mark')).toBeInTheDocument()
  })

  it('shows a heading and a note as text, not as entries the arrow keys can reach', () => {
    render(<Menu label="Engines" items={rows()} trigger={<button type="button">Engine</button>} />)
    fireEvent.click(screen.getByRole('button', { name: 'Engine' }))
    expect(screen.getByText('Engines', { selector: '.r-menu__heading' })).toBeInTheDocument()
    expect(screen.getByText('This is the same setting as Settings.')).toBeInTheDocument()
    expect(screen.getAllByRole('menuitemradio').length + screen.getAllByRole('menuitem').length).toBe(3)
  })

  it('stays open after an entry that asks to, and closes after one that does not', () => {
    const picked: string[] = []
    const items = rows().map((row) => ({ ...row, onSelect: () => picked.push(row.id) }))
    render(<Menu label="Engines" items={items} trigger={<button type="button">Engine</button>} />)
    const trigger = screen.getByRole('button', { name: 'Engine' })
    fireEvent.click(trigger)
    fireEvent.click(screen.getByRole('menuitemradio', { name: /Claude Code/ }))
    expect(trigger).toHaveAttribute('aria-expanded', 'true')
    fireEvent.click(screen.getByRole('menuitemradio', { name: 'Gemini' }))
    expect(trigger).toHaveAttribute('aria-expanded', 'false')
    expect(picked).toEqual(['a', 'b'])
  })
})

