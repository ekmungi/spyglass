// The sample service answers the set-up state with the same keys as the real one: the two flags for
// introducing yourself and for having an area, and a missing list that is empty because sample mode is set up.
import { describe, expect, it } from 'vitest'
import { mockFetch } from '.'

describe('sample set-up state', () => {
  it('says that the introduction, the areas and the sources are all done', async () => {
    const response = await mockFetch('/api/radar/setup', { method: 'GET' })
    expect(await response.json()).toEqual({
      assistant_engine: true,
      judging_engine: true,
      introduced: true,
      areas: true,
      profile: true,
      sources: true,
      ready: true,
      missing: [],
    })
  })
})
