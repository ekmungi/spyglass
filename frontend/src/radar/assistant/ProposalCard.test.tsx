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
  const more = (label: string) => screen.getByRole('button', { name: `What “${label}” would write` })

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
    expect(screen.queryByRole('button', { name: /would write/ })).toBeNull()
  })

  it('ignores a tag that is not text and checks that are not a list of text', () => {
    const item = proposal([{ index: 1, label: 'Odd', detail: null, selected: false, tag: 5, checks: ['fine', 7, ''] }]).groups[0].items[0]
    expect(item.tag).toBeNull()
    expect(item.checks).toEqual(['fine'])
  })
})
