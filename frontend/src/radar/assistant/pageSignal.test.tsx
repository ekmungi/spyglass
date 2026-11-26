// Tests for the shared "this page was changed by its assistant" signal: a page loads its data again,
// only for its own agent, and says so quietly when the reader has unsaved edits.
import { act, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { PageChangedNote } from './PageChangedNote'
import { notifyPageChanged, useReloadOnAgentChange } from './pageSignal'

function Probe({ reload, edits }: { reload: () => void; edits: boolean }) {
  const { changed } = useReloadOnAgentChange('profile', reload, edits)
  return <PageChangedNote show={changed} />
}

describe('useReloadOnAgentChange', () => {
  it('loads again when its page changed, and not for another page or at the start', () => {
    const reload = vi.fn()
    render(<Probe reload={reload} edits={false} />)
    expect(reload).not.toHaveBeenCalled()
    act(() => notifyPageChanged('sources'))
    expect(reload).not.toHaveBeenCalled()
    act(() => notifyPageChanged('profile'))
    expect(reload).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole('status')).toBeNull()
  })

  it('keeps unsaved edits and says quietly that the page changed, until the edits are gone', () => {
    const reload = vi.fn()
    const { rerender } = render(<Probe reload={reload} edits />)
    act(() => notifyPageChanged('profile'))
    expect(reload).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('status')).toHaveTextContent('The assistant changed this page. Your unsaved edits are kept.')
    rerender(<Probe reload={reload} edits={false} />)
    expect(screen.queryByRole('status')).toBeNull()
  })
})
