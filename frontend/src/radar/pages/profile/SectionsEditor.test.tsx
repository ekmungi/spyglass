// SectionsEditor: each section is one box that holds its name, its description and its Remove button,
// so that it is plain which name and which description belong together.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { SectionsEditor } from './SectionsEditor'

afterEach(cleanup)

const SECTIONS = [
  { key: 'health', label: 'AI in healthcare', description: 'Research that changes how AI is applied in healthcare.' },
  { key: 'imaging', label: 'Medical imaging', description: 'Advances in medical imaging.' },
]

const show = () =>
  render(<SectionsEditor sections={SECTIONS} errors={[]} onChange={vi.fn()} onRemove={vi.fn()} onAdd={vi.fn()} />)

describe('SectionsEditor', () => {
  it('keeps the name, the description and Remove of a section inside one box', () => {
    show()
    const boxes = screen.getAllByRole('listitem')
    expect(boxes).toHaveLength(2)
    for (const [index, box] of boxes.entries()) {
      expect(box).toHaveClass('rpr-section')
      const pair = box.querySelector('.rpr-grid') as HTMLElement
      expect(within(pair).getByLabelText('Section name')).toHaveValue(SECTIONS[index].label)
      expect(within(pair).getByLabelText('What belongs here')).toHaveValue(SECTIONS[index].description)
      expect(within(pair).getByRole('button', { name: `Remove section ${SECTIONS[index].label}` })).toBeInTheDocument()
    }
  })

  it('draws the name on the left and the description on the right, and one column on a narrow window', () => {
    const css = readFileSync(resolve(__dirname, 'profile.css'), 'utf8')
    expect(css).toMatch(/\.rpr-grid\s*\{[^}]*grid-template-columns:\s*minmax\(180px, 1fr\) minmax\(0, 2fr\) auto/)
    expect(css).toMatch(/\.rpr-section\s*\{[^}]*border:\s*1px solid var\(--rule-strong\)/)
    expect(css).toMatch(/@media \(max-width: 720px\)\s*\{\s*\.rpr-grid\s*\{[^}]*grid-template-columns:\s*1fr/)
  })

  it('shows the form for a new section first, under its own heading, in the same two columns', () => {
    show()
    const form = screen.getByRole('form', { name: 'Add a section' })
    // It stands before the list of sections, so it is found without scrolling past them.
    expect(form.compareDocumentPosition(screen.getAllByRole('listitem')[0]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(within(form).getByText('New section name')).toBeVisible()
    const pair = form.querySelector('.rpr-grid') as HTMLElement
    expect(within(pair).getByLabelText('New section name')).toBeInTheDocument()
    expect(within(pair).getByLabelText('What belongs in the new section')).toBeInTheDocument()
    expect(within(pair).getByRole('button', { name: 'Add section' })).toBeInTheDocument()
  })
})
