// Tests for SectionList, the quiet "open all / close all" icon above a list of two or more sections: when it
// shows, which way it points, what a press opens or closes, the section held open because something in it
// needs attention, the remembered state, the keyboard, and the sections that do not belong to the list.
import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { SectionList } from './SectionList'
import { SectionRow } from './SectionRow'
import { readSectionOpen, resetSectionState } from './sectionStore'

afterEach(() => {
  resetSectionState()
})

/** The toggle of a section by its title, and whether it is open. */
const toggle = (title: string) => screen.getByRole('button', { name: title })
const isOpen = (title: string) => toggle(title).getAttribute('aria-expanded') === 'true'

/** The icon while it closes, or while it opens; null when it is not shown that way. */
const closeAll = () => screen.queryByRole('button', { name: 'Close all parts' })
const openAll = () => screen.queryByRole('button', { name: 'Open all parts' })

/** The tooltip text beside the icon (the bubble is hidden from screen readers, so it is read from the page). */
const tipOf = (button: HTMLElement) => button.closest('.r-tip')?.querySelector('.r-tip__bubble')?.textContent

/** Three sections in one list: the first open on a first visit, the other two closed. */
function Three() {
  return (
    <SectionList>
      <SectionRow id="sl-brief" title="Daily brief" defaultOpen>
        <p>Brief body</p>
      </SectionRow>
      <SectionRow id="sl-desktop" title="This computer">
        <p>Desktop body</p>
      </SectionRow>
      <SectionRow id="sl-parts" title="Parts">
        <p>Parts body</p>
      </SectionRow>
    </SectionList>
  )
}

describe('SectionList', () => {
  it('shows no icon for one section', () => {
    render(
      <SectionList>
        <SectionRow id="sl-only" title="Only part" defaultOpen>
          <p>Body</p>
        </SectionRow>
      </SectionList>,
    )
    expect(closeAll()).toBeNull()
    expect(openAll()).toBeNull()
  })

  it('shows the icon for two or more sections, as Close all with its tooltip while one is open', () => {
    render(<Three />)
    const icon = closeAll()
    expect(icon).not.toBeNull()
    expect(tipOf(icon as HTMLElement)).toBe('Close all')
    // Two arrows pointing together.
    expect((icon as HTMLElement).querySelector('svg')).toHaveClass('lucide-chevrons-down-up')
  })

  it('close all closes every section and turns the icon to open all', () => {
    render(<Three />)
    fireEvent.click(closeAll() as HTMLElement)
    expect([isOpen('Daily brief'), isOpen('This computer'), isOpen('Parts')]).toEqual([false, false, false])
    const icon = openAll()
    expect(icon).not.toBeNull()
    expect(tipOf(icon as HTMLElement)).toBe('Open all')
    // Two arrows pointing apart.
    expect((icon as HTMLElement).querySelector('svg')).toHaveClass('lucide-chevrons-up-down')
  })

  it('open all opens every section', () => {
    render(<Three />)
    fireEvent.click(closeAll() as HTMLElement)
    fireEvent.click(openAll() as HTMLElement)
    expect([isOpen('Daily brief'), isOpen('This computer'), isOpen('Parts')]).toEqual([true, true, true])
    expect(closeAll()).not.toBeNull()
  })

  it('a section opened by hand turns the icon back to close all', () => {
    render(<Three />)
    fireEvent.click(closeAll() as HTMLElement)
    fireEvent.click(toggle('Parts'))
    expect(closeAll()).not.toBeNull()
    expect(openAll()).toBeNull()
    // Closing it again by hand turns the icon back to Open all.
    fireEvent.click(toggle('Parts'))
    expect(openAll()).not.toBeNull()
  })

  it('a held-open section stays open and is not counted', () => {
    render(
      <SectionList>
        <SectionRow id="sl-held" title="Unsaved part" keepOpen>
          <p>Typed text</p>
        </SectionRow>
        <SectionRow id="sl-free" title="Free part">
          <p>Body</p>
        </SectionRow>
      </SectionList>,
    )
    // Only the held part is open, and it does not count: the icon offers to open the rest.
    expect(isOpen('Unsaved part')).toBe(true)
    expect(openAll()).not.toBeNull()
    fireEvent.click(openAll() as HTMLElement)
    expect(isOpen('Free part')).toBe(true)
    fireEvent.click(closeAll() as HTMLElement)
    expect(isOpen('Free part')).toBe(false)
    expect(isOpen('Unsaved part')).toBe(true)
    expect(openAll()).not.toBeNull()
  })

  it('a section held open by a problem in it stays open and is not counted', () => {
    render(
      <SectionList>
        <SectionRow id="sl-problem" title="Failing part">
          <p role="alert">The save did not work.</p>
        </SectionRow>
        <SectionRow id="sl-calm" title="Calm part" defaultOpen>
          <p>Body</p>
        </SectionRow>
      </SectionList>,
    )
    fireEvent.click(closeAll() as HTMLElement)
    expect(isOpen('Failing part')).toBe(true)
    expect(isOpen('Calm part')).toBe(false)
    expect(openAll()).not.toBeNull()
  })

  it('disables the icon while every section is held open, since a press could change nothing', () => {
    render(
      <SectionList>
        <SectionRow id="sl-held-a" title="First unsaved part" keepOpen>
          <p>Typed text</p>
        </SectionRow>
        <SectionRow id="sl-held-b" title="Second unsaved part" keepOpen>
          <p>Typed text</p>
        </SectionRow>
      </SectionList>,
    )
    expect(openAll()).toBeDisabled()
  })

  it('the remembered state follows the icon after a reload', () => {
    const first = render(<Three />)
    fireEvent.click(closeAll() as HTMLElement)
    fireEvent.click(openAll() as HTMLElement)
    // Remembered exactly as a press on each section's own arrow would leave it.
    expect([readSectionOpen('sl-brief'), readSectionOpen('sl-desktop'), readSectionOpen('sl-parts')]).toEqual([true, true, true])
    fireEvent.click(closeAll() as HTMLElement)
    first.unmount()
    render(<Three />)
    expect([isOpen('Daily brief'), isOpen('This computer'), isOpen('Parts')]).toEqual([false, false, false])
    expect(openAll()).not.toBeNull()
  })

  it('remembers nothing for a section the icon did not change', () => {
    render(<Three />)
    fireEvent.click(closeAll() as HTMLElement)
    // Only the open section was closed; the two that were already closed keep no stored choice.
    expect([readSectionOpen('sl-brief'), readSectionOpen('sl-desktop'), readSectionOpen('sl-parts')]).toEqual([false, undefined, undefined])
  })

  it('keyboard: the icon is a real button in the tab order, so Enter and Space press it', () => {
    render(<Three />)
    const icon = closeAll() as HTMLElement
    expect(icon.tagName).toBe('BUTTON')
    expect(icon).toHaveAttribute('type', 'button')
    expect(icon.tabIndex).toBe(0)
    icon.focus()
    expect(icon).toHaveFocus()
    // A browser turns Enter and Space on a focused button into a click; jsdom does not, so the click is sent here.
    fireEvent.click(icon)
    expect(isOpen('Daily brief')).toBe(false)
  })

  it('does not count a section inside another section, which belongs to no list of this one', () => {
    render(
      <SectionList>
        <SectionRow id="sl-outer" title="Outer part" defaultOpen>
          <SectionRow id="sl-inner" title="Inner part" as="h3">
            <p>Inner body</p>
          </SectionRow>
        </SectionRow>
      </SectionList>,
    )
    expect(closeAll()).toBeNull()
    expect(openAll()).toBeNull()
  })

  it('drops the icon when a section leaves the page and only one is left', () => {
    const view = render(<Three />)
    expect(closeAll()).not.toBeNull()
    view.rerender(
      <SectionList>
        <SectionRow id="sl-brief" title="Daily brief" defaultOpen>
          <p>Brief body</p>
        </SectionRow>
      </SectionList>,
    )
    expect(closeAll()).toBeNull()
  })

  it('draws no icon while the list is hidden (a tab that is not chosen)', () => {
    render(
      <SectionList hidden>
        <SectionRow id="sl-a" title="First part" defaultOpen>
          <p>Body</p>
        </SectionRow>
        <SectionRow id="sl-b" title="Second part">
          <p>Body</p>
        </SectionRow>
      </SectionList>,
    )
    expect(closeAll()).toBeNull()
    expect(openAll()).toBeNull()
  })
})
