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

describe('a press that wrote part of the proposal', () => {
  const LINE = 'Add a line of your own'
  const avoidRow = { kind: 'avoid', label: LINE, fields: [{ key: 'text', label: 'Leave out', kind: 'line', value: '', limit: 200 }] }
  const lines = () => screen.getAllByRole('textbox', { name: LINE })
  const step = (label: string, ok: boolean) => ({ action: 'profile_add_avoid', label, detail: ok ? null : 'That line is already listed.', ok, refused: false, writes: ok })
  const partly = (done: number[], added_done: number[]): ApplyResult => ({
    applied: false,
    message: 'Made 1 change. 1 could not be made; the steps say why. Correct the value the steps name and press again, or switch it off.',
    steps: [step('Added a line to leave out', true), step('Could not add a line to leave out', false)],
    done,
    added_done,
  })

  it('locks what was written, keeps the refused row, and sends only what is still to do', async () => {
    const onApply = vi.fn().mockResolvedValueOnce(partly([1], [])).mockResolvedValueOnce({ applied: true, steps: [], message: '' })
    render(<ProposalCard proposal={proposal([avoid], avoidRow)} onApply={onApply} />)
    type(lines()[0], 'Stock tips')
    fireEvent.click(screen.getByRole('button', { name: 'Apply (2)' }))
    expect(await screen.findByText('That line is already listed.')).toBeInTheDocument()
    // The chip that was written is locked and no longer counted; the reader's row is still there.
    const chip = screen.getByRole('button', { name: 'Leave out Celebrity news' })
    expect(chip).toBeDisabled()
    expect(chip).toHaveAttribute('aria-pressed', 'true')
    expect(lines()[0]).toHaveValue('Stock tips')
    type(lines()[0], 'Horoscopes')
    fireEvent.click(screen.getByRole('button', { name: 'Apply (1)' }))
    await vi.waitFor(() => expect(onApply).toHaveBeenLastCalledWith({ selected: [], edits: {}, added: [{ group: 0, values: { text: 'Horoscopes' } }] }))
  })

  it('takes away the rows of the reader that were written and keeps the one that was not', async () => {
    const onApply = vi.fn().mockResolvedValue(partly([1], [1]))
    render(<ProposalCard proposal={proposal([avoid], avoidRow)} onApply={onApply} />)
    type(lines()[0], 'Stock tips')
    type(lines()[1], 'Horoscopes')
    fireEvent.click(screen.getByRole('button', { name: 'Apply (3)' }))
    await screen.findByText('That line is already listed.')
    expect(lines().map((box) => (box as HTMLInputElement).value)).toEqual(['Stock tips', ''])
    expect(screen.getByRole('button', { name: 'Apply (1)' })).toBeEnabled()
  })

  it('offers Done when the reader gives up the refused row, and that press closes the proposal', async () => {
    const onApply = vi.fn().mockResolvedValueOnce(partly([1], [])).mockResolvedValueOnce({ applied: true, steps: [], message: '' })
    render(<ProposalCard proposal={proposal([avoid], avoidRow)} onApply={onApply} />)
    type(lines()[0], 'Stock tips')
    fireEvent.click(screen.getByRole('button', { name: 'Apply (2)' }))
    await screen.findByText('That line is already listed.')
    type(lines()[0], '')
    fireEvent.click(screen.getByRole('button', { name: 'Done' }))
    await vi.waitFor(() => expect(onApply).toHaveBeenLastCalledWith({ selected: [], edits: {}, added: [] }))
  })

  it('shows an item the service reports as written as locked after the page is loaded again', () => {
    render(<ProposalCard proposal={proposal([statement, { ...avoid, done: true }])} onApply={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Leave out Celebrity news' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Apply (1)' })).toBeEnabled()
  })
})

describe('the two smaller points an independent review found', () => {
  it('keeps the box the reader is in when two rows are emptied one after the other', () => {
    render(<ProposalCard proposal={proposal([avoid], areaRow)} onApply={vi.fn()} />)
    type(names()[0], 'First area')
    type(names()[1], 'Second area')
    type(names()[0], '')
    const second = names()[1]
    type(second, '')
    expect(second).toBeInTheDocument()
    expect(names()).toEqual([second])
  })

  it('counts characters as the service does, so emoji are not counted twice', () => {
    render(<ProposalCard proposal={proposal([statement])} onApply={vi.fn()} />)
    type(screen.getByRole('textbox', { name: 'About you of Write the text about you' }), '🔋'.repeat(1100))
    expect(screen.getByText('1,100 of 2,000 characters')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Apply (1)' })).toBeEnabled()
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
