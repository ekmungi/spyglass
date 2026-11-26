// Tests for the sample sources: the From you rows have collectors to show, the feeds list carries Hacker News
// as a feed row, and nothing in the sample names the FDA device-decision search.
import { describe, expect, it } from 'vitest'
import { SOURCES } from './catalog'

describe('sample sources', () => {
  it('has a collector row for each From you channel that the sample shows as set up', () => {
    const capture = SOURCES.collectors.find((row) => row.key === 'capture')
    expect(capture?.status).toBe('ok')
    expect(capture?.last_run).toBeTruthy()
  })

  it('lists Hacker News as a feed row and leaves the community papers out, so they can be added', () => {
    expect(SOURCES.feeds.some((feed) => feed.kind === 'hacker_news' && feed.name === 'Hacker News')).toBe(true)
    expect(SOURCES.feeds.some((feed) => feed.kind === 'community_papers')).toBe(false)
  })

  it('has no FDA search', () => {
    expect(JSON.stringify(SOURCES)).not.toMatch(/fda/i)
  })
})
