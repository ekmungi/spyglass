// Tests for the mark a source row carries when the source is a page without a feed, and for reading
// that mark from the service's reply.
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { SourceRow } from './SourceRow'
import { aSource } from './testKit'
import { cleanSource } from './types'

afterEach(cleanup)

/** Render one row for a source that is, or is not, a page without a feed. */
function row(page: boolean) {
  const source = aSource({ id: 5, name: 'Example Research', kind: 'research', page })
  render(
    <ul>
      <SourceRow source={source} areas={[]} busy={false} onToggle={vi.fn()} onAction={vi.fn()} onChanged={vi.fn()} />
    </ul>,
  )
}

describe('SourceRow for a page without a feed', () => {
  it('marks the source with a tag that says what it is', () => {
    row(true)
    expect(screen.getByText('Page')).toHaveAttribute('title', 'A site without a feed. Spyglass reads its page for new articles.')
    expect(screen.getByText('Research')).toBeInTheDocument()
  })

  it('shows no such tag for a feed', () => {
    row(false)
    expect(screen.queryByText('Page')).not.toBeInTheDocument()
  })
})

describe('cleanSource', () => {
  it('reads the page mark, and takes anything but true as a feed', () => {
    expect(cleanSource({ id: 1, name: 'A', page: true }).page).toBe(true)
    expect(cleanSource({ id: 1, name: 'A', page: 'yes' }).page).toBe(false)
    expect(cleanSource({ id: 1, name: 'A' }).page).toBe(false)
  })
})
