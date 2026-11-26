// Tests for the rail: the Watch page has no entry of its own any more, because it is the second tab of
// Sources, and the Sources entry stays the marked one while that tab is open.
import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Rail } from './Rail'

describe('Rail', () => {
  it('has no Watch entry, and keeps the other pages in their order', () => {
    render(<Rail active="today" />)
    const rail = within(screen.getByRole('navigation', { name: 'Main' }))
    expect(rail.queryByRole('link', { name: 'Watch' })).not.toBeInTheDocument()
    const names = rail.getAllByRole('link').map((link) => link.textContent)
    expect(names).toEqual(expect.arrayContaining(['Today', 'Feed', 'Find papers', 'Sources', 'Profile', 'Settings', 'Help']))
    expect(names.indexOf('Feed')).toBeLessThan(names.indexOf('Find papers'))
  })

  it('links Sources to the address without a tab, which opens its default tab, Feeds', () => {
    render(<Rail active="sources" />)
    const link = within(screen.getByRole('navigation', { name: 'Main' })).getByRole('link', { name: 'Sources' })
    expect(link).toHaveAttribute('href', '#/sources')
    expect(link).toHaveAttribute('aria-current', 'page')
  })
})
