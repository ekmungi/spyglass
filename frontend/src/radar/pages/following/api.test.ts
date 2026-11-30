// Tests for the Following page's addresses: each call goes to the address and with the body the service
// documents, reads the reply defensively, and turns a refusal into the service's own sentence.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setFetchForTesting } from '../../api/transport'
import { addArea, addBuiltinSource, addSource, changeAddress, followAsPage, loadFollowing, patchSource, removeArea, removeSource, renameSource, setAreaDetails, setSourceEnabled, storiesTotal, testSource, tryFixes, updateArea } from './api'
import { cleanFix, cleanFollowing, cleanSource, cleanTest } from './types'
import { replaceSourceIn } from './useFollowingChanges'

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

interface Call {
  method: string
  url: string
  body: unknown
}
let calls: Call[] = []

/** Answer every request with `reply` and remember what was asked. */
function serve(reply: () => Response) {
  calls = []
  const answer = async (url: string, init?: RequestInit) => {
    calls.push({ method: init?.method ?? 'GET', url, body: init?.body ? JSON.parse(String(init.body)) : undefined })
    return reply()
  }
  setFetchForTesting(answer)
  // The older feed addresses go through the page's own fetch.
  vi.stubGlobal('fetch', answer)
}

beforeEach(() => serve(() => json({})))
afterEach(() => {
  setFetchForTesting(null)
  vi.unstubAllGlobals()
})

describe('the addresses of the areas', () => {
  it('reads the whole page from GET /following', async () => {
    serve(() => json({ areas: [{ key: 'a', label: 'A', description: 'd', details: ['x'], sources: [{ id: 1, name: 'S', kind: 'news', areas: ['a'], state: 'working' }], stories_30d: 3 }], general: [], unassigned: [], earlier: { watch_names: 2, subjects: 1 }, sent_by_you: true }))
    const view = await loadFollowing()
    expect(calls[0]).toMatchObject({ method: 'GET', url: '/api/radar/following' })
    expect(view.areas[0].sources[0]).toMatchObject({ id: 1, kind: 'news', areas: ['a'] })
    expect(view.earlier).toEqual({ watch_names: 2, subjects: 1 })
  })

  it('adds, changes, details and removes an area at the documented addresses', async () => {
    serve(() => json({ key: 'space', label: 'Space', description: '', details: [], sources: [], stories_30d: 0 }))
    await addArea('Space', 'Rules')
    await updateArea('space', { label: 'Space policy', position: 0 })
    await setAreaDetails('space', ['One'])
    expect(calls.map((call) => `${call.method} ${call.url}`)).toEqual(['POST /api/radar/following/areas', 'PATCH /api/radar/following/areas/space', 'PUT /api/radar/following/areas/space/details'])
    expect(calls.map((call) => call.body)).toEqual([{ label: 'Space', description: 'Rules' }, { label: 'Space policy', position: 0 }, { details: ['One'] }])
    serve(() => json({ removed: 'space', details_removed: 1, sources_affected: 2 }))
    expect(await removeArea('space')).toEqual({ details_removed: 1, sources_affected: 2 })
    expect(calls[0]).toMatchObject({ method: 'DELETE', url: '/api/radar/following/areas/space' })
  })

  it('puts a key with unusual characters safely in the address', async () => {
    serve(() => json({}))
    await updateArea('a b/c', { label: 'X' })
    expect(calls[0].url).toBe('/api/radar/following/areas/a%20b%2Fc')
  })

  it('throws the plain sentence of the service when it refuses', async () => {
    serve(() => json({ detail: 'There is already an area with this name.' }, 422))
    await expect(addArea('A', '')).rejects.toThrow('There is already an area with this name.')
  })
})

describe('the addresses of the sources', () => {
  it('changes areas, general and kind with PATCH /following/sources/{id}', async () => {
    serve(() => json({ id: 4, name: 'S', areas: ['a'], general: false, kind: 'voices' }))
    const source = await patchSource(4, { areas: ['a'], kind: 'voices' })
    expect(calls[0]).toMatchObject({ method: 'PATCH', url: '/api/radar/following/sources/4', body: { areas: ['a'], kind: 'voices' } })
    expect(source.kind).toBe('voices')
  })

  it('tests a source with POST /following/sources/{id}/test and reads the answer and the refreshed row', async () => {
    serve(() => json({ works: true, items: 12, newest_at: '2026-11-27T10:00:00+00:00', reason: null, reason_code: null, suggested_kind: 'news', source: { id: 4, name: 'S', state: 'working' } }))
    const { test, source } = await testSource(4)
    expect(test).toMatchObject({ works: true, items: 12, suggested_kind: 'news', reason_code: null })
    expect(source).toMatchObject({ id: 4, state: 'working' })
    expect(calls[0]).toMatchObject({ method: 'POST', url: '/api/radar/following/sources/4/test' })
  })

  it('tries the fixes with POST /following/sources/{id}/fixes and reads the offer', async () => {
    serve(() => json({ fixed: false, tried: ['find_feed'], offer: { kind: 'address', address: 'https://x.org/rss', items: 9, newest_at: null }, reason_code: 'not_found', message: 'Found a feed.', source: { id: 4, name: 'S', state: 'failing', reason: 'not_found' } }))
    const { fix, source } = await tryFixes(4)
    expect(calls[0]).toMatchObject({ method: 'POST', url: '/api/radar/following/sources/4/fixes' })
    expect(fix).toEqual({ fixed: false, tried: ['find_feed'], offer: { kind: 'address', address: 'https://x.org/rss', items: 9, newest_at: null, in_place: false }, reason_code: 'not_found', message: 'Found a feed.' })
    expect(source).toMatchObject({ id: 4, reason: 'not_found' })
  })

  it('changes an address with PUT /following/sources/{id}/address', async () => {
    serve(() => json({ id: 4, name: 'S', address: 'https://x.org/rss', state: 'working' }))
    const source = await changeAddress(4, 'https://x.org/rss')
    expect(calls[0]).toMatchObject({ method: 'PUT', url: '/api/radar/following/sources/4/address', body: { address: 'https://x.org/rss' } })
    expect(source.address).toBe('https://x.org/rss')
  })

  it('follows a page instead with POST /following/sources/{id}/follow-as-page', async () => {
    serve(() => json({ source: { id: 9, name: 'S', page: true }, old: { id: 4, name: 'S', enabled: false } }))
    const answer = await followAsPage(4, 'https://x.org/news/')
    expect(calls[0]).toMatchObject({ method: 'POST', url: '/api/radar/following/sources/4/follow-as-page', body: { address: 'https://x.org/news/' } })
    expect(answer.source).toMatchObject({ id: 9, page: true })
    expect(answer.old).toMatchObject({ id: 4, enabled: false })
  })

  it('reads the stories over all time with GET /following/sources/{id}/stories-total', async () => {
    serve(() => json({ count: 446 }))
    expect(await storiesTotal(4)).toBe(446)
    expect(calls[0]).toMatchObject({ method: 'GET', url: '/api/radar/following/sources/4/stories-total' })
    serve(() => json({}))
    expect(await storiesTotal(4)).toBe(0)
  })

  it('sends Hacker News search words with the PATCH', async () => {
    serve(() => json({ id: 2, name: 'Hacker News', builtin: 'hacker_news', search_words: 'imaging' }))
    const source = await patchSource(2, { search_words: 'imaging' })
    expect(calls[0]).toMatchObject({ method: 'PATCH', url: '/api/radar/following/sources/2', body: { search_words: 'imaging' } })
    expect(source.search_words).toBe('imaging')
  })

  it('adds, switches, renames and removes a source at the older feed addresses', async () => {
    serve(() => json({ id: 9, name: 'New' }))
    await addSource({ url: 'https://example.org/feed', name: 'New', areas: ['a'], kind: 'news' })
    await setSourceEnabled(9, false)
    await renameSource(9, 'Renamed')
    await removeSource(9)
    await addBuiltinSource('hacker_news')
    expect(calls.map((call) => `${call.method} ${call.url}`)).toEqual(['POST /api/feeds', 'PATCH /api/feeds/9', 'PATCH /api/feeds/9', 'DELETE /api/feeds/9', 'POST /api/feeds/builtin'])
    expect(calls.map((call) => call.body)).toEqual([{ url: 'https://example.org/feed', name: 'New', areas: ['a'], kind: 'news' }, { enabled: false }, { name: 'Renamed' }, undefined, { kind: 'hacker_news' }])
  })

  it('gives the reason of a feed that is not a feed, not a bare status', async () => {
    serve(() => json({ detail: { kind: 'not_a_feed', url: 'x', reason: 'That address is a web page, not a feed.' } }, 422))
    await expect(addSource({ url: 'https://example.org/' })).rejects.toThrow('That address is a web page, not a feed.')
  })
})

describe('reading replies defensively', () => {
  it('gives plain defaults for a reply with missing or wrong fields', () => {
    expect(cleanFollowing(null)).toEqual({ areas: [], general: [], unassigned: [], earlier: { watch_names: 0, subjects: 0 }, sent_by_you: false })
    const source = cleanSource({ id: 'x', kind: 'blog', state: 'weird', areas: [1, 'a'], in_brief_30d: 'many' })
    expect(source).toMatchObject({ id: 0, kind: null, state: 'working', areas: ['a'], in_brief_30d: null, enabled: true, stories_30d: 0 })
    expect(cleanTest({ works: 'yes' })).toEqual({ works: false, items: null, newest_at: null, reason: null, reason_code: null, suggested_kind: null })
    expect(cleanFix({ tried: [1, 'retry'], offer: { kind: 'other' } })).toEqual({ fixed: false, tried: ['retry'], offer: null, reason_code: null, message: '' })
  })

  it("reads a source's reason, last good read and search words, and only known reasons", () => {
    expect(cleanSource({ id: 1, name: 'S', reason: 'no_answer', last_good_at: '2026-11-30T10:29:00+00:00', search_words: 'x' })).toMatchObject({ reason: 'no_answer', last_good_at: '2026-11-30T10:29:00+00:00', search_words: 'x' })
    expect(cleanSource({ id: 1, name: 'S', reason: 'made_up' })).toMatchObject({ reason: null, last_good_at: null, search_words: null })
  })

  it('replaces one source wherever it is listed, and nothing else', () => {
    const old = cleanSource({ id: 4, name: 'S', state: 'failing' })
    const other = cleanSource({ id: 5, name: 'T', state: 'failing' })
    const view = cleanFollowing({ areas: [{ key: 'a', label: 'A', sources: [old, other] }], general: [old], unassigned: [] })
    const fresh = cleanSource({ id: 4, name: 'S', state: 'working' })
    const next = replaceSourceIn(view, fresh)
    expect(next.areas[0].sources.map((entry) => entry.state)).toEqual(['working', 'failing'])
    expect(next.general[0].state).toBe('working')
    expect(view.general[0].state).toBe('failing')
  })

  it('keeps a null count as null, so the page can leave it out', () => {
    expect(cleanSource({ id: 1, name: 'S', in_brief_30d: null }).in_brief_30d).toBeNull()
    expect(cleanSource({ id: 1, name: 'S', in_brief_30d: 0 }).in_brief_30d).toBe(0)
  })
})
