// Sample-mode answers of the Following page: they must carry the service's shapes, show every kind of
// source and state, and change in memory so the page can be clicked through with ?mock=1.
import { beforeEach, describe, expect, it } from 'vitest'
import { cleanFollowing, SOURCE_KINDS, type FollowingArea, type FollowingView } from '../pages/following/types'
import { mockFetch, resetMockState } from '.'

async function call<T>(method: string, path: string, body?: unknown): Promise<{ status: number; data: T }> {
  const response = await mockFetch(`/api/radar${path}`, { method, body: body === undefined ? undefined : JSON.stringify(body) })
  const text = await response.text()
  return { status: response.status, data: (text ? JSON.parse(text) : null) as T }
}

const view = async (): Promise<FollowingView> => cleanFollowing((await call('GET', '/following')).data)

beforeEach(() => resetMockState())

describe('sample Following content', () => {
  it('shows areas with their details, an area nothing reads for yet, and the counts of the service', async () => {
    const page = await view()
    const names = page.areas.map((area) => area.label)
    expect(names).toContain('AI in healthcare')
    expect(names).toContain('Medical imaging and robotics')
    expect(page.areas.some((area) => area.sources.length === 0)).toBe(true)
    const imaging = page.areas.find((area) => area.label === 'Medical imaging and robotics') as FollowingArea
    expect(imaging.details.length).toBeGreaterThan(0)
    expect(imaging.stories_30d).toBeGreaterThan(0)
    expect(page.earlier).toEqual({ watch_names: 6, subjects: 2 })
    expect(page.sent_by_you).toBe(true)
  })

  it('has sources of all five kinds, one failing, one quiet, one off, one not yet assigned and general outlets', async () => {
    const page = await view()
    const all = [...page.areas.flatMap((area) => area.sources), ...page.general, ...page.unassigned]
    expect(new Set(all.map((source) => source.kind).filter(Boolean))).toEqual(new Set(SOURCE_KINDS))
    expect(all.map((source) => source.state)).toEqual(expect.arrayContaining(['working', 'failing', 'quiet', 'off']))
    expect(page.unassigned.length).toBeGreaterThan(0)
    expect(page.general.some((source) => source.builtin !== null)).toBe(true)
    expect(all.find((source) => source.state === 'failing')?.state_detail).toMatch(/failed/)
  })

  it('lists a source tied to two areas under both', async () => {
    const page = await view()
    const counts = new Map<number, number>()
    for (const area of page.areas) for (const source of area.sources) counts.set(source.id, (counts.get(source.id) ?? 0) + 1)
    expect([...counts.values()].some((count) => count === 2)).toBe(true)
  })
})

describe('sample Following changes', () => {
  it('adds, renames, moves and removes an area, and a removed area leaves its sources not yet assigned', async () => {
    const added = await call<FollowingArea>('POST', '/following/areas', { label: 'Space policy', description: 'Rules for space.' })
    expect(added.status).toBe(200)
    expect(added.data.key).toBe('space-policy')
    expect((await call('POST', '/following/areas', { label: 'space policy' })).status).toBe(422)
    const renamed = await call<FollowingArea>('PATCH', '/following/areas/space-policy', { label: 'Space and policy', position: 0 })
    expect(renamed.data.label).toBe('Space and policy')
    expect((await view()).areas[0].key).toBe('space-policy')
    const first = (await view()).areas.find((area) => area.sources.length > 0) as FollowingArea
    const before = (await view()).unassigned.length
    const removed = await call<{ details_removed: number; sources_affected: number }>('DELETE', `/following/areas/${first.key}`)
    expect(removed.data.details_removed).toBe(first.details.length)
    expect(removed.data.sources_affected).toBeGreaterThan(0)
    expect((await view()).areas.map((area) => area.key)).not.toContain(first.key)
    expect((await view()).unassigned.length).toBeGreaterThanOrEqual(before)
  })

  it('replaces the details of an area, and ties a source to areas, to all of them or to a kind', async () => {
    const page = await view()
    const area = page.areas[0]
    const details = await call<FollowingArea>('PUT', `/following/areas/${area.key}/details`, { details: ['One', 'Two'] })
    expect(details.data.details).toEqual(['One', 'Two'])
    const loose = page.unassigned[0]
    const tied = await call<{ areas: string[]; general: boolean }>('PATCH', `/following/sources/${loose.id}`, { areas: [area.key] })
    expect(tied.data.areas).toEqual([area.key])
    expect((await view()).unassigned.map((source) => source.id)).not.toContain(loose.id)
    const general = await call<{ general: boolean; areas: string[] }>('PATCH', `/following/sources/${loose.id}`, { general: true })
    expect(general.data).toMatchObject({ general: true, areas: [] })
    const kind = await call<{ kind: string | null }>('PATCH', `/following/sources/${loose.id}`, { kind: 'research' })
    expect(kind.data.kind).toBe('research')
    expect((await call('PATCH', `/following/sources/${loose.id}`, { areas: ['nope'] })).status).toBe(422)
  })
})

describe('sample test of a source', () => {
  it('answers the service shape: works with items and the newest date, or does not with a reason', async () => {
    const working = await call<{ works: boolean; items: number; newest_at: string | null; reason: string | null; suggested_kind: string | null }>('POST', '/following/sources/1/test')
    expect(working.status).toBe(200)
    expect(working.data).toMatchObject({ works: true, reason: null, reason_code: null, source: { id: 1, state: 'working' } })
    expect(working.data.items).toBeGreaterThan(0)
    expect(working.data.newest_at).not.toBeNull()
    const failing = await call<{ works: boolean; reason: string | null }>('POST', '/following/sources/8/test')
    expect(failing.data.works).toBe(false)
    expect(failing.data.reason).toMatch(/failed/)
    expect((await call('POST', '/following/sources/999/test')).status).toBe(404)
  })
})
