// Tests for the proposal card's chips: the kind tag and the checks that Spyglass wrote for a source are shown
// on the chip when they are present, and nothing extra shows for a chip that has neither.
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { AgentProposal } from './agentApi'
import { cleanProposal } from './agentShapes'
import { ProposalCard } from './ProposalCard'

afterEach(cleanup)

function proposal(items: Array<Record<string, unknown>>): AgentProposal {
  const clean = cleanProposal({
    id: 1,
    intro: 'Sources for your areas.',
    button: 'Add the sources',
    applied: false,
    applied_steps: [],
    groups: [{ label: 'Battery rules', items }],
  })
  if (!clean) throw new Error('the test proposal was refused')
  return clean
}

const feed = { index: 1, label: 'Agency news', detail: 'for Battery rules', selected: true, tag: 'Authorities', checks: ['feed found', '12 items', 'newest 3 hours ago'] }

describe('a chip with a tag and checks', () => {
  it('shows the kind as a small tag and the checks as one muted line', () => {
    render(<ProposalCard proposal={proposal([feed])} onApply={vi.fn()} />)
    const chip = screen.getByRole('button', { name: /^Agency news/ })
    expect(within(chip).getByText('Authorities')).toHaveClass('r-prop__tag')
    expect(within(chip).getByText('feed found, 12 items, newest 3 hours ago')).toHaveClass('r-prop__checks')
  })

  it('keeps the tag and the checks through the cleaning of the service answer', () => {
    const item = proposal([feed]).groups[0].items[0]
    expect(item.tag).toBe('Authorities')
    expect(item.checks).toEqual(['feed found', '12 items', 'newest 3 hours ago'])
  })

  it('keeps pressing, the choice and the count working as before', () => {
    render(<ProposalCard proposal={proposal([feed])} onApply={vi.fn()} />)
    const chip = screen.getByRole('button', { name: /^Agency news/ })
    expect(chip).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Add the sources (1)' })).toBeEnabled()
  })
})

describe('a chip with more to read', () => {
  const text = 'text: A researcher and product manager with many years in healthcare technology.'
  const about = { index: 0, label: 'Write the text about you', detail: text, selected: true }
  const more = (label: string) => screen.getByRole('button', { name: `Details of ${label}` })

  it('shows the words of the only item of a group unfolded, and folds them away at a click on the arrow', () => {
    render(<ProposalCard proposal={proposal([about])} onApply={vi.fn()} />)
    const chip = screen.getByRole('button', { name: 'Write the text about you' })
    // The words are on the page, so no hover tip hides them.
    expect(chip).not.toHaveAttribute('title')
    expect(more(about.label)).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText(text)).toBeVisible()
    fireEvent.click(more(about.label))
    expect(more(about.label)).toHaveAttribute('aria-expanded', 'false')
    expect(screen.getByText(text)).not.toBeVisible()
    // Folding is reading, not choosing: the item stays switched on.
    expect(chip).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Add the sources (1)' })).toBeEnabled()
  })

  it('keeps the words of each item folded in a group of several, until the reader opens one', () => {
    const second = { ...feed, index: 2, label: 'Standards body', detail: 'for Cell safety' }
    render(<ProposalCard proposal={proposal([feed, second])} onApply={vi.fn()} />)
    expect(more('Agency news')).toHaveAttribute('aria-expanded', 'false')
    expect(screen.getByText('for Battery rules')).not.toBeVisible()
    fireEvent.click(more('Standards body'))
    expect(screen.getByText('for Cell safety')).toBeVisible()
    expect(screen.getByText('for Battery rules')).not.toBeVisible()
  })

  it('lets the reader still read the words after the proposal was applied', () => {
    render(<ProposalCard proposal={{ ...proposal([about]), applied: true }} onApply={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Write the text about you' })).toBeDisabled()
    expect(more(about.label)).toBeEnabled()
    expect(screen.getByText(text)).toBeVisible()
  })
})

describe('a chip without them', () => {
  it('shows only its name', () => {
    render(<ProposalCard proposal={proposal([{ index: 1, label: 'A line to leave out', detail: null, selected: true }])} onApply={vi.fn()} />)
    const chip = screen.getByRole('button', { name: 'A line to leave out' })
    expect(chip.querySelector('.r-prop__tag')).toBeNull()
    expect(chip.querySelector('.r-prop__checks')).toBeNull()
    // Nothing more to read, so no arrow beside it.
    expect(screen.queryByRole('button', { name: /^Details of/ })).toBeNull()
  })

  it('ignores a tag that is not text and checks that are not a list of text', () => {
    const item = proposal([{ index: 1, label: 'Odd', detail: null, selected: false, tag: 5, checks: ['fine', 7, ''] }]).groups[0].items[0]
    expect(item.tag).toBeNull()
    expect(item.checks).toEqual(['fine'])
  })
})

describe('a row the reader can change', () => {
  const statement = {
    index: 0,
    label: 'Write the text about you',
    detail: 'text: I build batteries.',
    selected: true,
    fields: [{ key: 'statement', label: 'About you', kind: 'text', value: 'I build batteries.', limit: 2000 }],
  }
  const area = {
    index: 1,
    label: 'Add the area Cell chemistry',
    detail: null,
    selected: true,
    fields: [
      { key: 'label', label: 'Name', kind: 'line', value: 'Cell chemistry', limit: 200 },
      { key: 'description', label: 'What you want to know', kind: 'note', value: 'New cathodes.', limit: 600 },
      { key: 'details', label: 'Details', kind: 'chips', value: [{ name: 'Sodium-ion', on: true }, { name: 'Solid state', on: false }], limit: 200 },
    ],
  }
  const withAdd = (items: Array<Record<string, unknown>>, add: Record<string, unknown>): AgentProposal => {
    const clean = cleanProposal({ id: 2, intro: '', button: 'Add areas', applied: false, applied_steps: [], groups: [{ label: 'Areas', items, add }] })
    if (!clean) throw new Error('the test proposal was refused')
    return clean
  }
  const areaRow = {
    kind: 'area',
    label: 'Add an area of your own',
    fields: [
      { key: 'label', label: 'Name', kind: 'line', value: '', limit: 200 },
      { key: 'description', label: 'What you want to know', kind: 'note', value: '', limit: 600 },
    ],
  }
  const answer = { applied: true, steps: [], message: '' }

  it('shows the text in a box with its length, and sends only what the reader changed', async () => {
    const onApply = vi.fn().mockResolvedValue(answer)
    render(<ProposalCard proposal={proposal([statement])} onApply={onApply} />)
    const box = screen.getByRole('textbox', { name: 'About you of Write the text about you' })
    expect(box).toHaveValue('I build batteries.')
    expect(screen.getByText('18 of 2,000 characters')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Reset' })).toBeNull()
    fireEvent.change(box, { target: { value: 'I design battery cells.' } })
    expect(screen.getByText('23 of 2,000 characters')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Add the sources (1)' }))
    await vi.waitFor(() => expect(onApply).toHaveBeenCalledWith({ selected: [0], edits: { '0': { statement: 'I design battery cells.' } }, added: [] }))
  })

  it('puts the draft back, and then sends no change', async () => {
    const onApply = vi.fn().mockResolvedValue(answer)
    render(<ProposalCard proposal={proposal([statement])} onApply={onApply} />)
    const box = screen.getByRole('textbox', { name: 'About you of Write the text about you' })
    fireEvent.change(box, { target: { value: 'Something else.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Reset' }))
    expect(box).toHaveValue('I build batteries.')
    fireEvent.click(screen.getByRole('button', { name: 'Add the sources (1)' }))
    await vi.waitFor(() => expect(onApply).toHaveBeenCalledWith({ selected: [0], edits: {}, added: [] }))
  })

  it('switches a row off with its box, and on again when the reader changes it', () => {
    render(<ProposalCard proposal={proposal([area])} onApply={vi.fn()} />)
    const box = screen.getByRole('checkbox', { name: 'Add the area Cell chemistry' })
    fireEvent.click(box)
    expect(box).not.toBeChecked()
    expect(screen.getByRole('button', { name: 'Add the sources (0)' })).toBeDisabled()
    fireEvent.change(screen.getByRole('textbox', { name: 'Name of Add the area Cell chemistry' }), { target: { value: 'Cell materials' } })
    expect(box).toBeChecked()
    expect(screen.getByRole('button', { name: 'Add the sources (1)' })).toBeEnabled()
  })

  it('sends the details that are switched on, with one the reader typed', async () => {
    const onApply = vi.fn().mockResolvedValue(answer)
    render(<ProposalCard proposal={proposal([area])} onApply={onApply} />)
    const details = screen.getByRole('group', { name: 'Details of Add the area Cell chemistry' })
    expect(within(details).getByRole('button', { name: 'Sodium-ion' })).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(within(details).getByRole('button', { name: 'Solid state' }))
    fireEvent.click(within(details).getByRole('button', { name: 'Sodium-ion' }))
    const add = within(details).getByRole('textbox', { name: /Add a detail/ })
    fireEvent.change(add, { target: { value: 'Dry electrodes' } })
    fireEvent.keyDown(add, { key: 'Enter' })
    fireEvent.click(screen.getByRole('button', { name: 'Add the sources (1)' }))
    await vi.waitFor(() => expect(onApply).toHaveBeenCalledWith({ selected: [1], edits: { '1': { details: ['Solid state', 'Dry electrodes'] } }, added: [] }))
  })

  it('changes the words of a detail after a double click, switches it on and sends the new words', async () => {
    const onApply = vi.fn().mockResolvedValue(answer)
    render(<ProposalCard proposal={proposal([area])} onApply={onApply} />)
    const details = screen.getByRole('group', { name: 'Details of Add the area Cell chemistry' })
    expect(within(details).getByRole('button', { name: 'Solid state' })).toHaveAttribute('title', 'Click to switch on or off. Double-click to edit.')
    fireEvent.doubleClick(within(details).getByRole('button', { name: 'Solid state' }))
    const box = within(details).getByRole('textbox', { name: 'Edit the detail Solid state' })
    expect(box).toHaveValue('Solid state')
    fireEvent.change(box, { target: { value: '  Solid-state   cells ' } })
    fireEvent.keyDown(box, { key: 'Enter' })
    expect(within(details).queryByRole('textbox', { name: /Edit the detail/ })).toBeNull()
    expect(within(details).getByRole('button', { name: 'Solid-state cells' })).toHaveAttribute('aria-pressed', 'true')
    expect(within(details).queryByRole('button', { name: 'Solid state' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Add the sources (1)' }))
    await vi.waitFor(() => expect(onApply).toHaveBeenCalledWith({ selected: [1], edits: { '1': { details: ['Sodium-ion', 'Solid-state cells'] } }, added: [] }))
  })

  it('keeps the old words on Escape and when another detail has the new words, and drops a detail that was emptied', () => {
    render(<ProposalCard proposal={proposal([area])} onApply={vi.fn()} />)
    const details = screen.getByRole('group', { name: 'Details of Add the area Cell chemistry' })
    const edit = (name: string, typed: string, key: string) => {
      // F2 opens the same box as a double click, for a reader who uses the keyboard.
      fireEvent.keyDown(within(details).getByRole('button', { name }), { key: 'F2' })
      const box = within(details).getByRole('textbox', { name: `Edit the detail ${name}` })
      fireEvent.change(box, { target: { value: typed } })
      fireEvent.keyDown(box, { key })
    }
    edit('Solid state', 'Something else', 'Escape')
    expect(within(details).getByRole('button', { name: 'Solid state' })).toHaveAttribute('aria-pressed', 'false')
    edit('Solid state', 'sodium-ION', 'Enter')
    expect(within(details).getByRole('button', { name: 'Solid state' })).toBeInTheDocument()
    expect(within(details).getAllByRole('button')).toHaveLength(2)
    edit('Solid state', '   ', 'Enter')
    expect(within(details).queryByRole('button', { name: 'Solid state' })).toBeNull()
    expect(within(details).getAllByRole('button')).toHaveLength(1)
  })

  it('counts a row of the reader once it has a name, and sends it with its group', async () => {
    const onApply = vi.fn().mockResolvedValue(answer)
    render(<ProposalCard proposal={withAdd([area], areaRow)} onApply={onApply} />)
    expect(screen.getByRole('button', { name: 'Add areas (1)' })).toBeEnabled()
    fireEvent.change(screen.getByRole('textbox', { name: 'Add an area of your own' }), { target: { value: 'Battery recycling' } })
    expect(screen.getByRole('button', { name: 'Add areas (2)' })).toBeEnabled()
    // A second empty row appears, so another area can follow.
    expect(screen.getAllByRole('textbox', { name: 'Add an area of your own' })).toHaveLength(2)
    fireEvent.click(screen.getByRole('button', { name: 'Add areas (2)' }))
    await vi.waitFor(() => expect(onApply).toHaveBeenCalledWith({ selected: [1], edits: {}, added: [{ group: 0, values: { label: 'Battery recycling' } }] }))
  })

  it('keeps the sources the agent did not recommend under a folded line', () => {
    const source = (index: number, name: string, selected: boolean) => ({
      index,
      label: 'Add the feed ' + name + '.example/rss',
      detail: null,
      selected,
      site: name + '.example',
      checks: ['feed found', '12 items'],
      fields: [{ key: 'name', label: 'Name', kind: 'line', value: name, limit: 200 }],
    })
    render(<ProposalCard proposal={proposal([source(0, 'agency', true), source(1, 'journal', false), source(2, 'trade', false)])} onApply={vi.fn()} />)
    const fold = screen.getByText('More tested sources (2)').closest('details') as HTMLElement
    expect(fold).not.toHaveAttribute('open')
    expect(within(fold).getAllByRole('checkbox', { hidden: true })).toHaveLength(2)
    expect(screen.getByText('agency.example')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add the sources (1)' })).toBeEnabled()
  })

  it('drops a field of the wrong form, so the item is shown as a chip', () => {
    const broken = { ...statement, fields: [{ key: 'statement', label: 'About you', kind: 'text', value: 5 }] }
    render(<ProposalCard proposal={proposal([broken])} onApply={vi.fn()} />)
    expect(screen.queryByRole('textbox')).toBeNull()
    expect(screen.getByRole('button', { name: 'Write the text about you' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('locks the rows and hides the empty row once the proposal is applied', () => {
    const applied = { ...withAdd([area], areaRow), applied: true }
    render(<ProposalCard proposal={applied} onApply={vi.fn()} />)
    expect(screen.getByRole('checkbox', { name: 'Add the area Cell chemistry' })).toBeDisabled()
    expect(screen.getByRole('textbox', { name: 'Name of Add the area Cell chemistry' })).toBeDisabled()
    expect(screen.queryByRole('textbox', { name: 'Add an area of your own' })).toBeNull()
  })
})

describe('what a proposal says besides its items', () => {
  const source = { index: 0, label: 'Add the feed agency.example/rss', detail: null, selected: true, site: 'agency.example', fields: [{ key: 'name', label: 'Name', kind: 'line', value: 'Agency', limit: 200 }] }
  const withUnread = (): AgentProposal => {
    const clean = cleanProposal({
      id: 3,
      intro: '',
      button: 'Add sources',
      applied: false,
      applied_steps: [],
      groups: [
        { label: 'Battery rules', items: [source] },
        { label: 'Could not be read', items: [], unread: [{ site: 'broken.example', reason: 'Spyglass found no feed it can read at the address that was tried.' }, { site: 5 }] },
      ],
    })
    if (!clean) throw new Error('the test proposal was refused')
    return clean
  }

  it('lists the sites that could not be read, with nothing to choose among them', () => {
    render(<ProposalCard proposal={withUnread()} onApply={vi.fn()} />)
    expect(screen.getByText('Could not be read')).toBeInTheDocument()
    expect(screen.getByText('broken.example')).toBeInTheDocument()
    expect(screen.getByText('Spyglass found no feed it can read at the address that was tried.')).toBeInTheDocument()
    // The malformed entry is dropped, and the list adds nothing to the count.
    expect(screen.getAllByRole('listitem')).toHaveLength(1)
    expect(screen.getByRole('button', { name: 'Add sources (1)' })).toBeEnabled()
  })

  it('shows what follows an applied proposal under its steps, and nothing before it is applied', () => {
    const after = <button type="button">Find sources</button>
    const { rerender } = render(<ProposalCard proposal={withUnread()} after={after} onApply={vi.fn()} />)
    expect(screen.queryByRole('button', { name: 'Find sources' })).toBeNull()
    rerender(<ProposalCard proposal={{ ...withUnread(), applied: true }} after={after} onApply={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Find sources' })).toBeInTheDocument()
  })
})

describe('a row says everything it would write', () => {
  it('names the area a change replaces, and the whole address of a source', () => {
    const changed = { index: 0, label: 'Change the area Battery rules', detail: null, selected: true, caption: true, fields: [{ key: 'description', label: 'What you want to know', kind: 'note', value: 'What makers must do.', limit: 600 }] }
    const source = { index: 1, label: 'Add the feed http://agency.example:8080/feeds/news.xml?lang=en', detail: null, selected: true, site: 'http://agency.example:8080/feeds/news.xml?lang=en', fields: [{ key: 'name', label: 'Name', kind: 'line', value: 'Agency', limit: 200 }] }
    render(<ProposalCard proposal={proposal([changed, source])} onApply={vi.fn()} />)
    expect(screen.getByText('Change the area Battery rules')).toHaveClass('r-prop__caption')
    expect(screen.getByText('http://agency.example:8080/feeds/news.xml?lang=en')).toHaveClass('r-prop__site')
    // A row without the mark shows no caption: its fields say what it is.
    expect(screen.queryByText(/^Add the feed/)).toBeNull()
  })
})

describe('how a proposal stands for the next message', () => {
  const area = {
    index: 0,
    label: 'Add the area Cell chemistry',
    detail: null,
    selected: true,
    fields: [{ key: 'label', label: 'Name', kind: 'line', value: 'Cell chemistry', limit: 200 }],
  }
  const line = { index: 1, label: 'Leave out sports results', detail: null, selected: false }

  it('reports nothing while the proposal is as offered, and the choice after each change', () => {
    const onChoice = vi.fn()
    render(<ProposalCard proposal={proposal([area, line])} onApply={vi.fn()} onChoice={onChoice} />)
    expect(onChoice).toHaveBeenLastCalledWith(1, null)
    fireEvent.change(screen.getByRole('textbox', { name: /Name of/ }), { target: { value: 'Cells' } })
    expect(onChoice).toHaveBeenLastCalledWith(1, { selected: [0], edits: { '0': { label: 'Cells' } }, added: [] })
    fireEvent.click(screen.getByRole('button', { name: /^Leave out sports results/ }))
    expect(onChoice).toHaveBeenLastCalledWith(1, { selected: [0, 1], edits: { '0': { label: 'Cells' } }, added: [] })
    // Back to the offered state: nothing to report again.
    fireEvent.click(screen.getByRole('button', { name: /^Leave out sports results/ }))
    fireEvent.change(screen.getByRole('textbox', { name: /Name of/ }), { target: { value: 'Cell chemistry' } })
    expect(onChoice).toHaveBeenLastCalledWith(1, null)
  })

  it('reports nothing for a proposal that a newer one replaced', () => {
    const onChoice = vi.fn()
    render(<ProposalCard proposal={proposal([{ ...area, selected: false }, line])} replaced onApply={vi.fn()} onChoice={onChoice} />)
    expect(onChoice).toHaveBeenLastCalledWith(1, null)
  })
})

describe('an earlier proposal that a newer one replaced', () => {
  const area = {
    index: 0,
    label: 'Add the area Cell chemistry',
    detail: null,
    selected: true,
    fields: [{ key: 'label', label: 'Name', kind: 'line', value: 'Cell chemistry', limit: 200 }],
  }

  it('can be read but not changed or applied, and says that nothing of it was written', () => {
    render(<ProposalCard proposal={proposal([area])} replaced onApply={vi.fn()} />)
    expect(screen.getByText('Replaced by the newer proposal below. Nothing from this one was written.')).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: /Name of/ })).toBeDisabled()
    expect(screen.getByRole('checkbox', { name: 'Add the area Cell chemistry' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: /\(\d+\)$/ })).toBeNull()
  })

  it('keeps the steps of a proposal that was applied before the newer one came', () => {
    const done = { ...proposal([area]), applied: true, applied_steps: [{ action: 'add_section', label: 'Added an area', detail: 'Cell chemistry', ok: true, refused: false, writes: true }] }
    render(<ProposalCard proposal={done} replaced onApply={vi.fn()} />)
    expect(screen.queryByText(/Replaced by the newer proposal/)).toBeNull()
    expect(screen.getByText('Added an area')).toBeInTheDocument()
  })
})
