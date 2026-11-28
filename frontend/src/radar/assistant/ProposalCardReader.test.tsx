// Tests for what the reader does to a proposal before the press: rows of their own keep what is typed
// into them, and a value the service cannot take leaves the proposal open so it can be corrected.
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { AgentProposal, ApplyResult } from './agentApi'
import { cleanProposal } from './agentShapes'
import { ProposalCard } from './ProposalCard'

afterEach(cleanup)

const NAME = 'Add an area of your own'
const WANT = 'Add an area of your own: What you want to know'

const areaRow = {
  kind: 'area',
  label: NAME,
  fields: [
    { key: 'label', label: 'Name', kind: 'line', value: '', limit: 200 },
    { key: 'description', label: 'What you want to know', kind: 'note', value: '', limit: 600 },
  ],
}

const statement = {
  index: 0,
  label: 'Write the text about you',
  detail: null,
  selected: true,
  fields: [{ key: 'statement', label: 'About you', kind: 'text', value: 'I build batteries.', limit: 2000 }],
}

const avoid = { index: 1, label: 'Leave out Celebrity news', detail: null, selected: true }

/** A proposal of one group; `add` gives the group an empty row of the reader's own. */
function proposal(items: Array<Record<string, unknown>>, add?: Record<string, unknown>): AgentProposal {
  const clean = cleanProposal({ id: 3, intro: '', button: 'Apply', applied: false, applied_steps: [], groups: [{ label: 'Group', items, add }] })
  if (!clean) throw new Error('the test proposal was refused')
  return clean
}

const type = (box: HTMLElement, value: string) => fireEvent.change(box, { target: { value } })
const names = () => screen.getAllByRole('textbox', { name: NAME })
const wants = () => screen.getAllByRole('textbox', { name: WANT })

describe('a row of the reader\'s own', () => {
  it('keeps what is typed into its second field before the first', () => {
    render(<ProposalCard proposal={proposal([avoid], areaRow)} onApply={vi.fn()} />)
    type(wants()[0], 'Recycling plants in Europe')
    expect(wants()[0]).toHaveValue('Recycling plants in Europe')
    type(names()[0], 'Battery recycling')
    expect(names()[0]).toHaveValue('Battery recycling')
    expect(wants()[0]).toHaveValue('Recycling plants in Europe')
  })

  it('keeps its second field when the first is cleared', () => {
    render(<ProposalCard proposal={proposal([avoid], areaRow)} onApply={vi.fn()} />)
    type(names()[0], 'Battery recycling')
    type(wants()[0], 'Recycling plants in Europe')
    type(names()[0], '')
    expect(wants()[0]).toHaveValue('Recycling plants in Europe')
  })

  it('leaves the next row where it is when the row above is cleared', () => {
    render(<ProposalCard proposal={proposal([avoid], areaRow)} onApply={vi.fn()} />)
    type(names()[0], 'First area')
    type(names()[1], 'Second area')
    const first = names()[0]
    type(first, '')
    // The box the reader is in is still the first row, and it is empty; the second row did not move up.
    expect(names()[0]).toBe(first)
    expect(first).toHaveValue('')
    expect(names()[1]).toHaveValue('Second area')
  })

  it('keeps one empty row at the end, and no more', () => {
    render(<ProposalCard proposal={proposal([avoid], areaRow)} onApply={vi.fn()} />)
    expect(names()).toHaveLength(1)
    type(names()[0], 'First area')
    expect(names()).toHaveLength(2)
    type(names()[0], '')
    expect(names()).toHaveLength(1)
  })

  it('counts and sends a row that holds any text, so the service can say what is missing', async () => {
    const onApply = vi.fn().mockResolvedValue({ applied: true, steps: [], message: '' })
    render(<ProposalCard proposal={proposal([avoid], areaRow)} onApply={onApply} />)
    type(wants()[0], 'Recycling plants in Europe')
    fireEvent.click(screen.getByRole('button', { name: 'Apply (2)' }))
    await vi.waitFor(() =>
      expect(onApply).toHaveBeenCalledWith({ selected: [1], edits: {}, added: [{ group: 0, values: { description: 'Recycling plants in Europe' } }] }),
    )
  })
})

describe('a value the service cannot take', () => {
  const refusal: ApplyResult = {
    applied: false,
    message: 'Nothing was written, because a value you changed or added cannot be taken. Correct it and press again.',
    steps: [{ action: 'profile_set_statement', label: 'Did not write the text about you', detail: 'The text is too long.', ok: false, refused: true, writes: false }],
  }

  it('leaves the proposal open, says why, and takes a second press', async () => {
    const onApply = vi.fn().mockResolvedValueOnce(refusal).mockResolvedValueOnce({ applied: true, steps: [], message: '' })
    render(<ProposalCard proposal={proposal([statement, avoid])} onApply={onApply} />)
    const box = screen.getByRole('textbox', { name: 'About you of Write the text about you' })
    type(box, 'I design battery cells.')
    fireEvent.click(screen.getByRole('button', { name: 'Apply (2)' }))
    const alert = await screen.findByRole('alert')
    expect(within(alert).getByText(refusal.message)).toBeInTheDocument()
    expect(within(alert).getByText('The text is too long.')).toBeInTheDocument()
    // Nothing is locked: the box can be changed and the button pressed again.
    expect(box).toBeEnabled()
    type(box, 'I design cells.')
    fireEvent.click(screen.getByRole('button', { name: 'Apply (2)' }))
    await vi.waitFor(() => expect(onApply).toHaveBeenCalledTimes(2))
    await vi.waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  })

  it('is not sent while the text about the reader is over its limit', () => {
    const onApply = vi.fn()
    render(<ProposalCard proposal={proposal([statement, avoid])} onApply={onApply} />)
    const box = screen.getByRole('textbox', { name: 'About you of Write the text about you' })
    type(box, 'x'.repeat(2003))
    expect(box).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByText('2,003 of 2,000 characters, 3 too many')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Apply (2)' })).toBeDisabled()
    // Switching the row off takes its text out of the press, so the rest can be applied.
    fireEvent.click(screen.getByRole('checkbox', { name: 'Write the text about you' }))
    expect(screen.getByRole('button', { name: 'Apply (1)' })).toBeEnabled()
  })
})
