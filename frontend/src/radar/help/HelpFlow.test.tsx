// Tests for HelpFlow: the flowchart of a help topic. It is a real ordered list, each step shows who does it as
// text, two steps can sit side by side, and the arrows are decorative. The style sheet is checked in helpFlowCss.test.ts.
import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { HelpFlow } from './HelpFlow'
import type { FlowItem } from './types'

const STEPS: FlowItem[] = [
  { name: 'You write something', text: 'You write a short note in the box.', by: 'you' },
  {
    name: 'Spyglass stores it',
    text: 'Spyglass keeps the note on this computer.',
    by: 'spyglass',
    alongside: { name: 'An AI model reads', text: 'An AI model reads the note when you ask a question.', by: 'ai' },
  },
  { name: 'You see the answer', text: 'The answer appears on the page.' },
]

describe('HelpFlow', () => {
  it('is an ordered list with one item for each step or pair, named by its label', () => {
    render(<HelpFlow label="How a note is used" steps={STEPS} />)
    const list = screen.getByRole('list', { name: 'How a note is used' })
    expect(list.tagName).toBe('OL')
    expect(within(list).getAllByRole('listitem', { hidden: false }).filter((item) => item.parentElement === list)).toHaveLength(3)
  })

  it('shows each step name and sentence in reading order', () => {
    render(<HelpFlow label="Example" steps={STEPS} />)
    const text = screen.getByRole('list', { name: 'Example' }).textContent ?? ''
    const order = ['You write something', 'Spyglass stores it', 'An AI model reads', 'You see the answer'].map((name) => text.indexOf(name))
    expect(order.every((position) => position >= 0)).toBe(true)
    expect([...order].sort((a, b) => a - b)).toEqual(order)
    expect(screen.getByText('An AI model reads the note when you ask a question.')).toBeInTheDocument()
  })

  it('tells who does a step with a text tag, and none when the step has no doer', () => {
    render(<HelpFlow label="Example" steps={STEPS} />)
    expect(screen.getByText('You')).toBeInTheDocument()
    expect(screen.getByText('Spyglass')).toBeInTheDocument()
    expect(screen.getByText('An AI model')).toBeInTheDocument()
    expect(document.querySelectorAll('.rhf__tag')).toHaveLength(3)
  })

  it('puts two steps that happen at the same time in one named group', () => {
    render(<HelpFlow label="Example" steps={STEPS} />)
    const group = screen.getByRole('group', { name: 'At the same time' })
    expect(within(group).getByText('Spyglass stores it')).toBeInTheDocument()
    expect(within(group).getByText('An AI model reads')).toBeInTheDocument()
    expect(screen.getAllByRole('group')).toHaveLength(1)
  })

  it('draws an arrow between steps that screen readers skip, and none after the last step', () => {
    render(<HelpFlow label="Example" steps={STEPS} />)
    const arrows = document.querySelectorAll('.rhf__arrow')
    expect(arrows).toHaveLength(STEPS.length - 1)
    for (const arrow of arrows) expect(arrow.getAttribute('aria-hidden')).toBe('true')
  })

  it('renders nothing but an empty list for no steps', () => {
    render(<HelpFlow label="Empty" steps={[]} />)
    expect(screen.getByRole('list', { name: 'Empty' }).children).toHaveLength(0)
  })
})
