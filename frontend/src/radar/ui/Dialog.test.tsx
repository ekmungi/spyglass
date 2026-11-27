// Tests for the shared dialog's hold on the keyboard: Tab and Shift+Tab stay inside it, the page behind
// is inert while it is open, Escape closes it, and focus goes back to the control that opened it, or to
// the page heading when that control is gone.
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { useCallback, useState } from 'react'
import { afterEach, describe, expect, it } from 'vitest'
import { Dialog } from './Dialog'

afterEach(cleanup)

/** A page with a heading, an opener, another control, and a dialog with two fields and a footer. */
function Page({ vanish = false, returnFocus }: { vanish?: boolean; returnFocus?: () => HTMLElement | null }) {
  const [open, setOpen] = useState(false)
  const close = useCallback(() => setOpen(false), [])
  return (
    <>
      <main>
        <h1>Following</h1>
        {!(vanish && open) && <button onClick={() => setOpen(true)}>Open it</button>}
        <button>Behind the dialog</button>
        <button id="elsewhere">Elsewhere</button>
      </main>
      <Dialog open={open} onClose={close} title="A dialog" returnFocus={returnFocus} footer={<button>Save</button>}>
        <input aria-label="First field" />
        <input aria-label="Second field" />
      </Dialog>
    </>
  )
}

const openIt = () => {
  const opener = screen.getByRole('button', { name: 'Open it' })
  opener.focus()
  fireEvent.click(opener)
  return opener
}

describe('Dialog keyboard hold', () => {
  it('focuses the first field when it opens', () => {
    render(<Page />)
    openIt()
    expect(screen.getByLabelText('First field')).toHaveFocus()
  })

  it('keeps Tab inside: from the last control it goes to the first, and Shift+Tab from the first goes to the last', () => {
    render(<Page />)
    openIt()
    const dialog = screen.getByRole('dialog')
    const controls = Array.from(dialog.querySelectorAll<HTMLElement>('input, button'))
    const first = controls[0]
    const last = controls[controls.length - 1]
    last.focus()
    const forward = fireEvent.keyDown(last, { key: 'Tab' })
    expect(forward).toBe(false)
    expect(first).toHaveFocus()
    const backward = fireEvent.keyDown(first, { key: 'Tab', shiftKey: true })
    expect(backward).toBe(false)
    expect(last).toHaveFocus()
  })

  it('does not interfere with Tab between two controls inside it', () => {
    render(<Page />)
    openIt()
    const first = screen.getByLabelText('First field')
    expect(fireEvent.keyDown(first, { key: 'Tab' })).toBe(true)
  })

  it('brings focus back inside when it is outside and Tab is pressed', () => {
    render(<Page />)
    openIt()
    document.getElementById('elsewhere')?.focus()
    fireEvent.keyDown(document.body, { key: 'Tab' })
    expect(screen.getByRole('dialog').contains(document.activeElement)).toBe(true)
  })

  it('makes the page behind inert while it is open, and gives it back when it closes', () => {
    render(<Page />)
    const main = document.querySelector('main') as HTMLElement
    expect(main).not.toHaveAttribute('inert')
    openIt()
    expect(main).toHaveAttribute('inert')
    expect(screen.getByRole('dialog').closest('[inert]')).toBeNull()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(main).not.toHaveAttribute('inert')
  })

  it('keeps something that was inert before inert after it closes', () => {
    render(<Page />)
    const main = document.querySelector('main') as HTMLElement
    main.setAttribute('inert', '')
    openIt()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(main).toHaveAttribute('inert')
  })

  it('closes on Escape and returns focus to the control that opened it', () => {
    render(<Page />)
    const opener = openIt()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(opener).toHaveFocus()
  })

  it('returns focus to the page heading when the control that opened it is gone', () => {
    render(<Page vanish />)
    openIt()
    expect(screen.queryByRole('button', { name: 'Open it' })).toBeNull()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.getByRole('heading', { name: 'Following' })).toHaveFocus()
  })

  it('returns focus to the control it was told to, when it was not opened from a focused control', () => {
    render(<Page returnFocus={() => document.getElementById('elsewhere')} />)
    openIt()
    act(() => document.body.focus())
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(document.getElementById('elsewhere')).toHaveFocus()
  })

  it('stays labelled by its title and modal', () => {
    render(<Page />)
    openIt()
    const dialog = screen.getByRole('dialog', { name: 'A dialog' })
    expect(dialog).toHaveAttribute('aria-modal', 'true')
  })
})
