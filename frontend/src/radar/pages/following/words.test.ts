// Tests for the sentences of the Following page: the state of a source, its two counts, the line of
// counts under the title and the confirmation that names what removing an area affects.
import { describe, expect, it } from 'vitest'
import { countsLine, pageCounts, plural, removeAreaSentence, sourceSentence, stateLabel, testLine } from './words'
import { cleanArea, cleanFollowing, cleanSource, cleanTest } from './types'

const hoursAgo = (hours: number) => new Date(Date.now() - hours * 3600_000).toISOString()
const source = (over: Record<string, unknown> = {}) => cleanSource({ id: 1, name: 'Clinical AI Review', state: 'working', stories_30d: 9, in_brief_30d: 3, newest_at: hoursAgo(3), ...over })

describe('plural', () => {
  it('uses the singular for one and the plural otherwise', () => {
    expect(plural(1, 'story', 'stories')).toBe('1 story')
    expect(plural(0, 'story', 'stories')).toBe('0 stories')
    expect(plural(12, 'story', 'stories')).toBe('12 stories')
  })
})

describe('stateLabel and sourceSentence', () => {
  it('names the four states in plain words', () => {
    expect(['working', 'quiet', 'failing', 'off'].map((state) => stateLabel(source({ state })))).toEqual(['Working', 'Quiet', 'Failing', 'Off'])
  })

  it('says when a working source last brought something', () => {
    expect(sourceSentence(source())).toBe('Newest story 3 h ago.')
    expect(sourceSentence(source({ newest_at: null }))).toBe('Nothing has been read from it yet.')
  })

  it('gives the sentence of the service for a failing or quiet source, and its own for one that is off', () => {
    expect(sourceSentence(source({ state: 'failing', state_detail: 'The last fetch failed: HTTP 404.' }))).toBe('The last fetch failed: HTTP 404.')
    expect(sourceSentence(source({ state: 'quiet', state_detail: 'Nothing new in 14 days.' }))).toBe('Nothing new in 14 days.')
    expect(sourceSentence(source({ state: 'failing', state_detail: null }))).toBe('The last fetch failed.')
    expect(sourceSentence(source({ state: 'off' }))).toBe('Switched off. Nothing is read from it.')
  })
})

describe('countsLine', () => {
  it('gives the stories of 30 days and how many reached a brief', () => {
    expect(countsLine(source())).toBe('9 stories in 30 days · 3 reached a brief')
    expect(countsLine(source({ stories_30d: 1, in_brief_30d: 1 }))).toBe('1 story in 30 days · 1 reached a brief')
  })

  it('leaves the second count out when the service cannot tell', () => {
    expect(countsLine(source({ in_brief_30d: null }))).toBe('9 stories in 30 days')
  })
})

describe('pageCounts', () => {
  it('counts areas and different sources once, however many areas list a source, and names what needs a look', () => {
    const a = source({ id: 1 })
    const b = source({ id: 2, state: 'failing' })
    const view = cleanFollowing({
      areas: [{ key: 'x', label: 'X', sources: [a, b] }, { key: 'y', label: 'Y', sources: [b] }],
      general: [source({ id: 3, state: 'quiet' })],
      unassigned: [source({ id: 4 })],
    })
    expect(pageCounts(view)).toBe('2 areas · 4 sources · 2 need a look')
  })

  it('says so when nothing is followed yet', () => {
    expect(pageCounts(cleanFollowing({}))).toBe('No areas and no sources yet')
  })

  it('does not mention a look when every source works', () => {
    const view = cleanFollowing({ areas: [{ key: 'x', label: 'X', sources: [source()] }] })
    expect(pageCounts(view)).toBe('1 area · 1 source')
  })
})

describe('removeAreaSentence', () => {
  it('names how many details and sources the removal affects, as the service counts them', () => {
    const area = cleanArea({ key: 'x', label: 'Medical imaging', details: ['Radiology AI', 'Endoscopy'], sources: [source({ id: 1 }), source({ id: 2 }), source({ id: 3 })] })
    expect(removeAreaSentence(area)).toBe(
      'Removing Medical imaging also removes its 2 details and takes it off 3 sources. The sources stay. A source with no other area becomes not yet assigned.',
    )
  })

  it('words an area with only details, or only sources, without a stray "removes"', () => {
    expect(removeAreaSentence(cleanArea({ key: 'x', label: 'A', details: ['One'] }))).toBe('Removing A also removes its 1 detail.')
    expect(removeAreaSentence(cleanArea({ key: 'x', label: 'B', sources: [source({ id: 1 })] }))).toBe(
      'Removing B also takes it off 1 source. The sources stay. A source with no other area becomes not yet assigned.',
    )
  })

  it('stays short for an area with nothing in it', () => {
    expect(removeAreaSentence(cleanArea({ key: 'x', label: 'Empty' }))).toBe('Removing Empty removes only the area. It has no details and no sources.')
  })
})

describe('testLine', () => {
  it('says a failed test with the shared reason, as the row does', () => {
    expect(testLine(cleanTest({ works: false, reason: 'The service could not be read: the site did not answer.', reason_code: 'no_answer' }))).toEqual({ text: 'Does not work: the site did not answer.', ok: false })
  })

  it("keeps the service's own sentence when the reason is other or not given", () => {
    expect(testLine(cleanTest({ works: false, reason: 'Links to this computer or a private network are not accepted.', reason_code: 'other' })).text).toBe('Does not work: Links to this computer or a private network are not accepted.')
    expect(testLine(cleanTest({ works: false, reason: 'The feed returned HTTP 404.' })).text).toBe('Does not work: The feed returned HTTP 404.')
  })
})
