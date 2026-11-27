// Tests for SectionRow, the one "row that opens" every page uses for its sections: a real button with
// aria-expanded and aria-controls, a labelled region, open state remembered per section, a row that
// never hides a problem, and a link that opens a section and scrolls to it.
import { act, fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useKeepOpen } from './keepOpen'
import { SectionRow } from './SectionRow'
import { readSectionOpen, resetSectionState, revealSection, writeSectionOpen } from './sectionStore'

afterEach(() => {
  resetSectionState()
  vi.restoreAllMocks()
})

/** A child that holds its row open while its text box has unsaved text, as a form does. */
function Draft() {
  const [text, setText] = useState('')
  useKeepOpen(text.trim() !== '')
  return <input aria-label="Draft" value={text} onChange={(event) => setText(event.target.value)} />
}

describe('SectionRow', () => {
  it('is a real button with aria-expanded and aria-controls, and a labelled region', () => {
    render(
      <SectionRow id="demo" title="Daily brief" defaultOpen>
        <p>Body text</p>
      </SectionRow>,
    )
    const toggle = screen.getByRole('button', { name: 'Daily brief' })
    expect(toggle.tagName).toBe('BUTTON')
    expect(toggle).toHaveAttribute('type', 'button')
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    const region = screen.getByRole('region', { name: 'Daily brief' })
    expect(toggle).toHaveAttribute('aria-controls', region.id)
    expect(region).toHaveTextContent('Body text')
    // The heading carries the section's name for a reader who moves by headings.
    expect(screen.getByRole('heading', { name: 'Daily brief' })).toBeInTheDocument()
  })

  it('shows its actions beside the heading, outside the toggle, and keeps them reachable while the row is closed', () => {
    render(
      <SectionRow id="demo" title="Medical imaging" actions={<button type="button">Actions for Medical imaging</button>}>
        <p>Body text</p>
      </SectionRow>,
    )
    const toggle = screen.getByRole('button', { name: 'Medical imaging' })
    const actions = screen.getByRole('button', { name: 'Actions for Medical imaging' })
    // A button inside a button is not allowed: the actions sit beside the toggle, never in it.
    expect(toggle.contains(actions)).toBe(false)
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(actions).toBeVisible()
    // Using the actions does not open or close the row.
    fireEvent.click(actions)
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
  })

  it('starts closed unless it is told to start open, and keeps its content in the page when closed', () => {
    render(
      <SectionRow id="demo" title="Parts">
        <p>Body text</p>
      </SectionRow>,
    )
    expect(screen.getByRole('button', { name: 'Parts' })).toHaveAttribute('aria-expanded', 'false')
    // Closed content stays mounted (so typed text survives) but is hidden from sight and from screen readers.
    expect(screen.getByText('Body text')).not.toBeVisible()
    expect(screen.queryByRole('region')).not.toBeInTheDocument()
  })

  it('opens and closes on a click', () => {
    render(
      <SectionRow id="demo" title="Parts">
        <p>Body text</p>
      </SectionRow>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Parts' }))
    expect(screen.getByRole('button', { name: 'Parts' })).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Body text')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Parts' }))
    expect(screen.getByText('Body text')).not.toBeVisible()
  })

  it('reads the note as a description and not as part of the name', () => {
    render(
      <SectionRow id="demo" title="Feeds" note="3 working">
        <p>Body text</p>
      </SectionRow>,
    )
    const toggle = screen.getByRole('button', { name: 'Feeds' })
    expect(toggle).toHaveAccessibleDescription('3 working')
    expect(toggle).toHaveTextContent('3 working')
  })

  it('remembers the open state of each section by its id, across a reload of the page', () => {
    const { unmount } = render(
      <SectionRow id="remembered" title="Vault">
        <p>Body text</p>
      </SectionRow>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Vault' }))
    expect(readSectionOpen('remembered')).toBe(true)
    unmount()
    render(
      <SectionRow id="remembered" title="Vault">
        <p>Body text</p>
      </SectionRow>,
    )
    expect(screen.getByRole('button', { name: 'Vault' })).toHaveAttribute('aria-expanded', 'true')
    // A different section is not affected.
    render(
      <SectionRow id="other" title="Other">
        <p>Other body</p>
      </SectionRow>,
    )
    expect(screen.getByRole('button', { name: 'Other' })).toHaveAttribute('aria-expanded', 'false')
  })

  it('lets a stored choice win over the first-visit default, in both directions', () => {
    writeSectionOpen('first', false)
    writeSectionOpen('second', true)
    render(
      <>
        <SectionRow id="first" title="First" defaultOpen>
          <p>a</p>
        </SectionRow>
        <SectionRow id="second" title="Second">
          <p>b</p>
        </SectionRow>
      </>,
    )
    expect(screen.getByRole('button', { name: 'First' })).toHaveAttribute('aria-expanded', 'false')
    expect(screen.getByRole('button', { name: 'Second' })).toHaveAttribute('aria-expanded', 'true')
  })

  it('still works when the browser refuses to store anything', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    render(
      <SectionRow id="blocked" title="Vault">
        <p>Body text</p>
      </SectionRow>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Vault' }))
    expect(screen.getByRole('button', { name: 'Vault' })).toHaveAttribute('aria-expanded', 'true')
  })

  it('tells a screen reader that this part stays open, without the word section', () => {
    render(
      <SectionRow id="demo" title="Vault" keepOpen>
        <p>Body text</p>
      </SectionRow>,
    )
    expect(screen.getByText('This part stays open while something here needs your attention.')).toBeInTheDocument()
  })

  it('stays open, and ignores a click, while keepOpen says there is something unsaved', () => {
    const { rerender } = render(
      <SectionRow id="demo" title="Vault" keepOpen>
        <p>Body text</p>
      </SectionRow>,
    )
    const toggle = screen.getByRole('button', { name: 'Vault' })
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(toggle).toHaveAttribute('aria-disabled', 'true')
    fireEvent.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    // Once the problem is gone the row stays as the reader now sees it (open) until the reader closes it.
    rerender(
      <SectionRow id="demo" title="Vault">
        <p>Body text</p>
      </SectionRow>,
    )
    expect(screen.getByRole('button', { name: 'Vault' })).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('button', { name: 'Vault' })).not.toHaveAttribute('aria-disabled')
    fireEvent.click(screen.getByRole('button', { name: 'Vault' }))
    expect(screen.getByRole('button', { name: 'Vault' })).toHaveAttribute('aria-expanded', 'false')
  })

  it('opens at once when its content holds an error message, and stays open while it does', async () => {
    function Failing({ failed }: { failed: boolean }) {
      return <SectionRow id="demo" title="Usage">{failed ? <p className="r-error-text">Usage could not be loaded.</p> : <p>Fine</p>}</SectionRow>
    }
    const { rerender } = render(<Failing failed />)
    expect(await screen.findByRole('button', { name: 'Usage' })).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Usage could not be loaded.')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Usage' }))
    expect(screen.getByRole('button', { name: 'Usage' })).toHaveAttribute('aria-expanded', 'true')
    rerender(<Failing failed={false} />)
    // The error is gone, so the row may be closed again.
    await act(async () => undefined)
    fireEvent.click(screen.getByRole('button', { name: 'Usage' }))
    expect(screen.getByRole('button', { name: 'Usage' })).toHaveAttribute('aria-expanded', 'false')
  })

  it('treats an alert, a failing field and a failing line as problems too', async () => {
    render(
      <>
        <SectionRow id="a" title="Alert">
          <div role="alert">It broke</div>
        </SectionRow>
        <SectionRow id="b" title="Field">
          <input aria-label="x" aria-invalid="true" />
        </SectionRow>
        <SectionRow id="c" title="Line">
          <p className="rs-problem">Not working</p>
        </SectionRow>
        <SectionRow id="d" title="Fine">
          <p>All good</p>
        </SectionRow>
      </>,
    )
    expect(await screen.findByRole('button', { name: 'Alert' })).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('button', { name: 'Field' })).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('button', { name: 'Line' })).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('button', { name: 'Fine' })).toHaveAttribute('aria-expanded', 'false')
  })

  it('stays open while a child holds it open with text that was typed and not saved', () => {
    render(
      <SectionRow id="demo" title="Add a link" defaultOpen>
        <Draft />
      </SectionRow>,
    )
    fireEvent.change(screen.getByLabelText('Draft'), { target: { value: 'https://example.org' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add a link' }))
    expect(screen.getByRole('button', { name: 'Add a link' })).toHaveAttribute('aria-expanded', 'true')
    // Emptied again: nothing is held, so a click closes it.
    fireEvent.change(screen.getByLabelText('Draft'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add a link' }))
    expect(screen.getByRole('button', { name: 'Add a link' })).toHaveAttribute('aria-expanded', 'false')
  })

  it('opens a section and scrolls to it when a link points into it, even from closed', () => {
    const scroll = vi.fn()
    Element.prototype.scrollIntoView = scroll
    render(
      <SectionRow id="settings-vault" title="Vault">
        <p>Body text</p>
      </SectionRow>,
    )
    expect(screen.getByRole('button', { name: 'Vault' })).toHaveAttribute('aria-expanded', 'false')
    act(() => revealSection('settings-vault'))
    expect(screen.getByRole('button', { name: 'Vault' })).toHaveAttribute('aria-expanded', 'true')
    expect(scroll).toHaveBeenCalledTimes(1)
    expect(scroll.mock.contexts[0]).toBe(screen.getByRole('button', { name: 'Vault' }).closest('section'))
  })

  it('opens and scrolls to a section that is built after the link was followed', () => {
    const scroll = vi.fn()
    Element.prototype.scrollIntoView = scroll
    revealSection('late')
    render(
      <SectionRow id="late" title="Late">
        <p>Body text</p>
      </SectionRow>,
    )
    expect(screen.getByRole('button', { name: 'Late' })).toHaveAttribute('aria-expanded', 'true')
    expect(scroll).toHaveBeenCalledTimes(1)
  })
})
