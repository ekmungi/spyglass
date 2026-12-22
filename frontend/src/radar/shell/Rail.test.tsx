// Tests for the rail: the Watch page has no entry of its own, and Following is the one entry for the areas
// of interest and the sources read for them (it was called Sources before).
import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import { initAppearance } from '../appearance/appearanceStore'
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

describe('the theme signs', () => {
  beforeEach(() => {
    window.localStorage.clear()
    initAppearance()
    setFetchForTesting(() => Promise.resolve(new Response('{"mode": null}', { headers: { 'Content-Type': 'application/json' } })))
  })
  afterEach(() => setFetchForTesting(null))

  it('offers the four looks and marks the one that is on', () => {
    render(<Rail active="today" />)
    const signs = within(screen.getByRole('group', { name: 'Theme' }))
    expect(signs.getAllByRole('button').map((button) => button.getAttribute('aria-label'))).toEqual(['Light', 'Light with dark side panel', 'Dark', 'As the computer'])
    expect(signs.getByRole('button', { name: 'As the computer' })).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(signs.getByRole('button', { name: 'Light with dark side panel' }))
    expect(signs.getByRole('button', { name: 'Light with dark side panel' })).toHaveAttribute('aria-pressed', 'true')
    expect(document.documentElement.dataset.side).toBe('dark')
  })

  it('opens the Add link window outside the rail, so a dark side panel does not darken it', () => {
    render(<Rail active="today" />)
    const rail = screen.getByRole('navigation', { name: 'Main' })
    expect(rail).toHaveClass('look-side')
    fireEvent.click(within(rail).getByRole('button', { name: 'Add link' }))
    expect(rail).not.toContainElement(screen.getByRole('dialog'))
  })
})
