// Tests for the rail: the Watch page has no entry of its own, and Following is the one entry for the areas
// of interest and the sources read for them (it was called Sources before).
import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Rail } from './Rail'

describe('Rail', () => {
  it('has no Watch entry, and keeps the other pages in their order', () => {
    render(<Rail active="today" />)
    const rail = within(screen.getByRole('navigation', { name: 'Main' }))
    expect(rail.queryByRole('link', { name: 'Watch' })).not.toBeInTheDocument()
    const names = rail.getAllByRole('link').map((link) => link.textContent)
    expect(names).toEqual(expect.arrayContaining(['Today', 'Feed', 'Find papers', 'Following', 'Profile', 'Settings', 'Help']))
    expect(names.indexOf('Feed')).toBeLessThan(names.indexOf('Find papers'))
    expect(names).not.toContain('Sources')
  })

  it('links Following to its own address and marks it while the page is open', () => {
    render(<Rail active="following" />)
    const link = within(screen.getByRole('navigation', { name: 'Main' })).getByRole('link', { name: 'Following' })
    expect(link).toHaveAttribute('href', '#/following')
    expect(link).toHaveAttribute('aria-current', 'page')
  })
})
