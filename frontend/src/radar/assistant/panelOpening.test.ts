// Tests for the opening of an empty assistant panel: it follows what the page already holds, so a
// page with content is offered a review or the next thing to do, never the first visit again.
import { describe, expect, it } from 'vitest'
import type { SetupState } from '../today/setupApi'
import { panelOpening } from './panelOpening'

const EMPTY: SetupState = { assistant_engine: true, judging_engine: true, introduced: false, areas: false, profile: false, sources: false, ready: false, missing: ['introduction', 'areas', 'sources'] }

describe('panelOpening', () => {
  it('offers the introduction on a profile without a text, and a review on one that has a text', () => {
    expect(panelOpening('profile', EMPTY).starters).toEqual(['Help me introduce myself.'])
    const later = panelOpening('profile', { ...EMPTY, introduced: true })
    expect(later.starters).toEqual(['How would you improve my profile?'])
    expect(later.text).toMatch(/has a text about you/)
  })

  it('leads the Following page from areas to sources and then to a review of both', () => {
    expect(panelOpening('sources', EMPTY).starters).toEqual(['Suggest my areas of interest.'])
    expect(panelOpening('sources', { ...EMPTY, areas: true }).starters).toEqual(['Find sources for my areas.', 'How would you improve my areas?'])
    const both = panelOpening('sources', { ...EMPTY, areas: true, sources: true })
    expect(both.starters).toEqual(['How would you improve my areas?', 'How would you improve my sources?', 'Find sources for my areas.'])
    expect(both.starters).not.toContain('Suggest my areas of interest.')
  })

  it('offers a review of the settings', () => {
    expect(panelOpening('settings', EMPTY).starters).toEqual(['How would you improve my settings?', 'What can you change on this page?'])
  })

  it('opens as on a first visit while the state of the page is not known', () => {
    expect(panelOpening('profile', null).starters).toEqual(['Help me introduce myself.'])
    expect(panelOpening('sources', null).starters).toEqual(['Suggest my areas of interest.'])
  })
})
