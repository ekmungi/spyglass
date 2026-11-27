// Builders of the Following page's content for tests. Not used by the app itself.
import { cleanArea, cleanFollowing, cleanSource, type FollowingArea, type FollowingSource, type FollowingView } from './types'

const hoursAgo = (hours: number) => new Date(Date.now() - hours * 3600_000).toISOString()

/** A working source that brought something three hours ago; `over` changes any field. */
export function aSource(over: Partial<FollowingSource> & { id: number; name: string }): FollowingSource {
  return cleanSource({
    address: `https://example.org/${over.id}/feed`,
    builtin: null,
    kind: null,
    areas: [],
    general: false,
    enabled: true,
    state: 'working',
    state_detail: null,
    newest_at: hoursAgo(3),
    stories_30d: 6,
    in_brief_30d: 2,
    ...over,
  })
}

/** An area with no details and no sources unless `over` gives them. */
export function anArea(over: Partial<FollowingArea> & { key: string; label: string }): FollowingArea {
  return cleanArea({ description: '', details: [], sources: [], stories_30d: 0, ...over })
}

/**
 * The content most tests start from: two areas (one with two sources and details, one that nothing reads
 * for), a general outlet and a source not yet assigned.
 */
export function aView(over: Partial<FollowingView> = {}): FollowingView {
  const review = aSource({ id: 1, name: 'Clinical AI Review', kind: 'research', areas: ['imaging'], stories_30d: 9, in_brief_30d: 3 })
  const dispatch = aSource({ id: 2, name: 'Medtech Dispatch', kind: 'news', areas: ['imaging'], in_brief_30d: null, newest_at: hoursAgo(26) })
  return {
    ...cleanFollowing({}),
    areas: [
      anArea({ key: 'imaging', label: 'Medical imaging and robotics', description: 'Imaging AI and surgical robots.', details: ['Radiology AI', 'Endoscopy'], sources: [review, dispatch], stories_30d: 15 }),
      anArea({ key: 'agents', label: 'Building with AI agents', description: 'Coding agents and tool protocols.' }),
    ],
    general: [aSource({ id: 3, name: 'Hacker News', address: '', builtin: 'hacker_news', general: true, stories_30d: 31, in_brief_30d: 6 })],
    unassigned: [aSource({ id: 4, name: 'Open Weights Weekly', kind: 'voices' })],
    sent_by_you: true,
    ...over,
  }
}
