// The sections strip on the Feed carries the profile's own section names: the profile's labels (never
// shortened), with its description as the tooltip. With no profile, or a profile with no section, and
// before the profile has loaded, there is no strip at all.
import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import { clearResourceCache, peekResource } from '../hooks/useResource'
import { mockFetch, resetMockState } from '../mock'
import { FeedPage } from './FeedPage'

/** The section names of the sample service's profile, in order. */
const SAMPLE_SECTION_LABELS = [
  'Models & platforms',
  'Labs & research',
  'Building with agents',
  'Healthcare AI & medtech',
  'Industry & use cases',
  'Where AI is heading',
]

const PROFILE_SECTIONS = [
  { key: 'models', label: 'Models, platforms and tooling', description: 'Releases that change what you can build.' },
  { key: 'health', label: 'Healthcare AI & medtech', description: 'Clinical AI and devices.' },
]

/** The sample service, except that GET /profile answers with `PROFILE_SECTIONS`. */
const withProfile = async (url: string, init?: RequestInit): Promise<Response> => {
  if (url.includes('/profile') && (init?.method ?? 'GET') === 'GET') {
    const body = { profile: { version: 1, statement: '', sections: PROFILE_SECTIONS, topics: [], avoid: [] }, examples: { liked: [], disliked: [] } }
    return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
  }
  return mockFetch(url, init)
}

beforeEach(() => {
  resetMockState()
  clearResourceCache()
  window.history.replaceState(null, '', '/#/feed')
})

afterEach(() => {
  cleanup()
  setFetchForTesting(null)
})

/** The names of the section tabs (everything after "All sections"). */
function chipNames(): string[] {
  const strip = screen.getByRole('tablist', { name: 'Sections' })
  return within(strip)
    .getAllByRole('tab')
    .map((tab) => tab.textContent ?? '')
    .slice(1)
}

describe('Feed sections strip', () => {
  it('show no section tabs before the profile has loaded', () => {
    setFetchForTesting(() => new Promise<Response>(() => undefined))
    render(<FeedPage params={{}} />)
    expect(screen.queryByRole('tablist', { name: 'Sections' })).toBeNull()
  })

  it('show no section tabs when no profile is stored', async () => {
    setFetchForTesting(async (url, init) => {
      if (url.includes('/profile') && (init?.method ?? 'GET') === 'GET') {
        return new Response(JSON.stringify({ profile: null, examples: { liked: [], disliked: [] } }), { status: 200 })
      }
      return mockFetch(url, init)
    })
    render(<FeedPage params={{}} />)
    await screen.findByPlaceholderText(/Search titles/)
    await waitFor(() => expect(peekResource('profile')).toBeDefined())
    expect(screen.queryByRole('tablist', { name: 'Sections' })).toBeNull()
  })

  it('show exactly the profile labels, in full, with the description as the tooltip, once it has loaded', async () => {
    setFetchForTesting(withProfile)
    render(<FeedPage params={{}} />)
    await waitFor(() => expect(chipNames()).toEqual(PROFILE_SECTIONS.map((section) => section.label)))
    const tab = within(screen.getByRole('tablist', { name: 'Sections' })).getByRole('tab', { name: 'Healthcare AI & medtech' })
    expect(tab).toHaveAttribute('title', 'Clinical AI and devices.')
  })

  it('equal the sample profile labels after the sample service answers', async () => {
    setFetchForTesting(mockFetch)
    render(<FeedPage params={{}} />)
    await screen.findByPlaceholderText(/Search titles/)
    // The description reaches the tab only once the sample profile has loaded, so this wait is the signal that it did.
    await waitFor(() => expect(within(screen.getByRole('tablist', { name: 'Sections' })).getByRole('tab', { name: 'Where AI is heading' })).toHaveAttribute('title', expect.stringContaining('Sample description')))
    expect(chipNames()).toEqual(SAMPLE_SECTION_LABELS)
  })
})
