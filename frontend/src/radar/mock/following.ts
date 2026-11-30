// Sample-mode answers of the Following page: areas of interest (with details) and the sources read for
// them. Everything lives in memory, so adding, renaming, moving and removing behave like the service.
// All names are fictional. The older feed addresses (/api/feeds) reach the same sources through the
// helpers at the end of this file.
import type { FollowingSource, SourceKind } from '../pages/following/types'
import { SOURCE_KINDS } from '../pages/following/types'
import { hoursAgo } from './items'

interface SampleArea {
  key: string
  label: string
  description: string
  details: string[]
  stories_30d: number
}

/** A source as the sample keeps it: the service's fields without the derived `areas` split of the view. */
interface SampleSource extends Omit<FollowingSource, 'areas' | 'general'> {
  /** Area keys; ["*"] means general, an empty list means not yet assigned. */
  tied: string[]
}

const GENERAL = '*'

const AREAS: SampleArea[] = [
  {
    key: 'health',
    label: 'AI in healthcare',
    description: 'AI products, evidence and rules in healthcare, from clinics to regulators.',
    details: ['Clinical validation', 'AI regulation', 'Hospital deployment'],
    stories_30d: 24,
  },
  {
    key: 'imaging',
    label: 'Medical imaging and robotics',
    description: 'Imaging AI, endoscopy and surgical robots: models, trials and new products.',
    details: ['Radiology AI', 'AI in endoscopy', 'Surgical robots'],
    stories_30d: 31,
  },
  {
    key: 'agents',
    label: 'Building with AI agents',
    description: 'How people build with coding agents, tool protocols and agent harnesses.',
    details: [],
    stories_30d: 17,
  },
  { key: 'labs', label: 'Research from AI labs', description: 'Papers and releases from the large research labs.', details: [], stories_30d: 0 },
]

type SourceSeed = Partial<SampleSource> & Pick<SampleSource, 'id' | 'name' | 'tied'>

/** A source with the plain defaults of a working feed that was read an hour ago. */
function source(seed: SourceSeed): SampleSource {
  return {
    address: `https://example.org/${seed.id}/feed`,
    builtin: null,
    page: false,
    kind: null,
    enabled: true,
    state: 'working',
    state_detail: null,
    newest_at: hoursAgo(3),
    stories_30d: 6,
    in_brief_30d: 2,
    // A failing sample source did not answer; every source last worked three hours ago.
    reason: seed.state === 'failing' ? 'no_answer' : null,
    last_good_at: hoursAgo(3),
    search_words: null,
    ...seed,
  }
}

const SOURCES: SampleSource[] = [
  source({ id: 1, name: 'Clinical AI Review', kind: 'research', tied: ['health', 'imaging'], stories_30d: 9, in_brief_30d: 4 }),
  source({ id: 2, name: 'Regulatory Watch Bulletin', kind: 'authorities', tied: ['health'], newest_at: hoursAgo(30), stories_30d: 5, in_brief_30d: 2 }),
  source({ id: 3, name: 'Aster Health Newsroom', kind: 'organisations', tied: ['health'], stories_30d: 8, in_brief_30d: 3 }),
  source({ id: 4, name: 'Medtech Dispatch', kind: 'news', tied: ['imaging'], newest_at: hoursAgo(5), stories_30d: 14, in_brief_30d: 5 }),
  source({
    id: 5,
    name: 'arXiv: medical imaging',
    kind: 'research',
    tied: ['imaging'],
    state: 'quiet',
    state_detail: 'Nothing new has come from this source in the last 14 days.',
    newest_at: hoursAgo(24 * 19),
    stories_30d: 1,
    in_brief_30d: 0,
  }),
  source({ id: 6, name: 'Endoscopy Letters', kind: 'research', tied: ['imaging'], enabled: false, state: 'off', newest_at: hoursAgo(24 * 9), stories_30d: 3, in_brief_30d: 1 }),
  source({ id: 7, name: 'The Agent Notebook', kind: 'voices', tied: ['agents'], newest_at: hoursAgo(1), stories_30d: 12, in_brief_30d: 5 }),
  source({
    id: 8,
    name: 'Policy & Compute',
    kind: 'news',
    tied: ['health', 'agents'],
    state: 'failing',
    state_detail: 'The last fetch failed: the feed returned HTTP 404 for the last three attempts.',
    newest_at: hoursAgo(26),
    stories_30d: 0,
    in_brief_30d: 0,
  }),
  source({ id: 9, name: 'Signal Ledger', kind: 'news', tied: [GENERAL], stories_30d: 12, in_brief_30d: 4 }),
  source({ id: 10, name: 'Hacker News', address: 'https://hn.algolia.com/api/v1/search', builtin: 'hacker_news', search_words: '', kind: null, tied: [GENERAL], stories_30d: 31, in_brief_30d: 6 }),
  source({ id: 11, name: 'Open Weights Weekly', kind: 'voices', tied: [], newest_at: hoursAgo(2), stories_30d: 4, in_brief_30d: 1 }),
]

let areas: SampleArea[] = AREAS.map((area) => ({ ...area, details: [...area.details] }))
let sources: SampleSource[] = SOURCES.map((entry) => ({ ...entry, tied: [...entry.tied] }))
let nextSourceId = 100

/** Back to the starting sample content (tests, and a fresh visit to sample mode). */
export function resetFollowingMock(): void {
  areas = AREAS.map((area) => ({ ...area, details: [...area.details] }))
  sources = SOURCES.map((entry) => ({ ...entry, tied: [...entry.tied] }))
  nextSourceId = 100
}

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
const refuse = (detail: string, status = 422) => json({ detail }, status)

/** A source as the page's reply shows it: general and not-yet-assigned split out of the stored list. */
function view(entry: SampleSource): FollowingSource {
  const { tied, ...rest } = entry
  const general = tied.includes(GENERAL)
  return { ...rest, general, areas: general ? [] : tied.filter((key) => areas.some((area) => area.key === key)) }
}

function areaView(area: SampleArea) {
  return { ...area, sources: sources.filter((entry) => entry.tied.includes(area.key)).map(view) }
}

function page() {
  const unassigned = (entry: SampleSource) => !entry.tied.includes(GENERAL) && !entry.tied.some((key) => areas.some((area) => area.key === key))
  return {
    areas: areas.map(areaView),
    general: sources.filter((entry) => entry.tied.includes(GENERAL)).map(view),
    unassigned: sources.filter(unassigned).map(view),
    // Like a data folder from before the Following page: it still holds watch names and followed subjects.
    earlier: { watch_names: 6, subjects: 2 },
    sent_by_you: true,
  }
}

/** A key made from a name: lower case words joined by dashes, made unique among the areas. */
function keyFor(label: string): string {
  const base = label.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'area'
  let key = base
  for (let n = 2; areas.some((area) => area.key === key); n += 1) key = `${base}-${n}`
  return key
}

const text = (value: unknown): string => (typeof value === 'string' ? value.trim() : '')

function addArea(body: Record<string, unknown>): Response {
  const label = text(body.label)
  if (!label) return refuse('Give the area a name.')
  if (areas.some((area) => area.label.toLowerCase() === label.toLowerCase())) return refuse('There is already an area with this name.')
  if (areas.length >= 20) return refuse('You can have at most 20 areas.')
  const area: SampleArea = { key: keyFor(label), label, description: text(body.description), details: [], stories_30d: 0 }
  areas = [...areas, area]
  return json(areaView(area))
}

function updateArea(key: string, body: Record<string, unknown>): Response {
  const current = areas.find((area) => area.key === key)
  if (!current) return refuse('There is no area with this key.', 404)
  const label = body.label === undefined ? current.label : text(body.label)
  if (!label) return refuse('Give the area a name.')
  if (areas.some((area) => area.key !== key && area.label.toLowerCase() === label.toLowerCase())) return refuse('There is already an area with this name.')
  const next = { ...current, label, description: body.description === undefined ? current.description : text(body.description) }
  const rest = areas.filter((area) => area.key !== key)
  const at = typeof body.position === 'number' ? Math.max(0, Math.min(rest.length, body.position)) : areas.indexOf(current)
  areas = [...rest.slice(0, at), next, ...rest.slice(at)]
  return json(areaView(next))
}

function removeArea(key: string): Response {
  const current = areas.find((area) => area.key === key)
  if (!current) return refuse('There is no area with this key.', 404)
  const affected = sources.filter((entry) => entry.tied.includes(key)).length
  areas = areas.filter((area) => area.key !== key)
  // A source left with no key is not yet assigned, never general.
  sources = sources.map((entry) => (entry.tied.includes(key) ? { ...entry, tied: entry.tied.filter((tie) => tie !== key) } : entry))
  return json({ removed: key, details_removed: current.details.length, sources_affected: affected })
}

function setDetails(key: string, body: Record<string, unknown>): Response {
  const current = areas.find((area) => area.key === key)
  if (!current) return refuse('There is no area with this key.', 404)
  const seen = new Set<string>()
  const details = (Array.isArray(body.details) ? body.details : []).map(text).filter((name) => name && !seen.has(name.toLowerCase()) && seen.add(name.toLowerCase()))
  const next = { ...current, details }
  areas = areas.map((area) => (area.key === key ? next : area))
  return json(areaView(next))
}

/** Change what a source is for and/or its kind; a wrong key or kind is refused with a sentence and changes nothing. */
function patchSource(id: number, body: Record<string, unknown>): Response {
  const current = sources.find((entry) => entry.id === id)
  if (!current) return refuse('There is no source with this number.', 404)
  let tied = current.tied
  if (Array.isArray(body.areas)) {
    const unknown = (body.areas as unknown[]).find((key) => !areas.some((area) => area.key === key))
    if (unknown !== undefined) return refuse(`There is no area with the key ${String(unknown)}. The areas are: ${areas.map((area) => area.key).join(', ')}.`)
    tied = body.areas as string[]
  }
  if (body.general === true) tied = [GENERAL]
  if (body.general === false && !Array.isArray(body.areas)) tied = []
  let kind = current.kind
  if (body.kind !== undefined) {
    if (body.kind !== null && !(SOURCE_KINDS as readonly unknown[]).includes(body.kind)) return refuse(`A kind is one of: ${SOURCE_KINDS.join(', ')}.`)
    kind = body.kind as SourceKind | null
  }
  const next = { ...current, tied, kind }
  sources = sources.map((entry) => (entry.id === id ? next : entry))
  return json(view(next))
}

/** Route one sample request under /following; null when the path is not one of its addresses. */
export function followingRoute(method: string, parts: string[], body: Record<string, unknown>): Response | null {
  if (parts[0] !== 'following') return null
  if (method === 'GET' && parts.length === 1) return json(page())
  if (parts[1] === 'areas') {
    if (method === 'POST' && parts.length === 2) return addArea(body)
    if (method === 'PATCH' && parts.length === 3) return updateArea(parts[2], body)
    if (method === 'DELETE' && parts.length === 3) return removeArea(parts[2])
    if (method === 'PUT' && parts.length === 4 && parts[3] === 'details') return setDetails(parts[2], body)
  }
  if (parts[1] === 'sources') {
    const id = Number(parts[2])
    if (method === 'PATCH' && parts.length === 3) return patchSource(id, body)
    if (method === 'POST' && parts[3] === 'test') {
      const entry = sources.find((row) => row.id === id)
      if (!entry) return refuse('There is no source with this number.', 404)
      const failing = entry.state === 'failing'
      return json({ works: !failing, items: entry.stories_30d, newest_at: entry.newest_at, reason: failing ? entry.state_detail : null, reason_code: failing ? entry.reason : null, suggested_kind: entry.kind, source: view(entry) })
    }
  }
  return null
}

/* ---------- the older feed addresses (/api/feeds), which change the same sources ---------- */

/** Add a feed (or a built-in source) to the sample sources; returns the feed in the older shape. */
export function addSampleFeed(input: { url: string; name?: string; builtin?: string; areas?: string[]; general?: boolean; kind?: string }): Record<string, unknown> {
  const tied = input.general ? [GENERAL] : (input.areas ?? [])
  const name = input.name || (input.builtin === 'hacker_news' ? 'Hacker News' : input.builtin === 'community_papers' ? 'Community papers (Hugging Face)' : 'New feed')
  const kind = (SOURCE_KINDS as readonly unknown[]).includes(input.kind) ? (input.kind as SourceKind) : null
  const added = source({ id: nextSourceId++, name, address: input.url, builtin: input.builtin ?? null, kind, tied: input.builtin && !input.areas && !input.general ? [GENERAL] : tied, newest_at: null, stories_30d: 0, in_brief_30d: 0 })
  sources = [...sources, added]
  return { id: added.id, feed_url: added.address, name: added.name, kind: input.builtin ?? 'rss', enabled: true, last_fetch_status: null, last_fetch_at: null, last_error: null, item_count: 0, added_via: 'manual', areas: view(added).areas, general: view(added).general, source_kind: added.kind }
}

/** Switch a sample source on or off and/or rename it; null when there is no such source. */
export function updateSampleFeed(id: number, patch: { enabled?: boolean; name?: string }): Record<string, unknown> | null {
  const current = sources.find((entry) => entry.id === id)
  if (!current) return null
  const enabled = patch.enabled ?? current.enabled
  const next = { ...current, enabled, name: patch.name ?? current.name, state: enabled ? (current.state === 'off' ? 'working' : current.state) : ('off' as const) }
  sources = sources.map((entry) => (entry.id === id ? next : entry))
  return { id, name: next.name, enabled: next.enabled }
}

/** Remove a sample source. */
export function removeSampleFeed(id: number): void {
  sources = sources.filter((entry) => entry.id !== id)
}
