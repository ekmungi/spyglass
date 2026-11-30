// The shapes of the Following page, as the service sends them (GET /following), and the words for the
// five kinds of source. The page reads every reply through `cleanFollowing`, so a missing field is shown
// as "nothing" instead of breaking the page.

/** Who is speaking in a source. Stored on the source; shown as a small text tag. */
export type SourceKind = 'authorities' | 'organisations' | 'research' | 'news' | 'voices'

/** The five kinds in the order the pages list them. */
export const SOURCE_KINDS: readonly SourceKind[] = ['authorities', 'organisations', 'research', 'news', 'voices']

/** The tag text of each kind. */
export const KIND_LABELS: Record<SourceKind, string> = {
  authorities: 'Authorities',
  organisations: 'Organisations',
  research: 'Research',
  news: 'News',
  voices: 'Voices',
}

/** One short line saying what each kind means; it is the tip of the tag and the hint of the choice. */
export const KIND_MEANING: Record<SourceKind, string> = {
  authorities: 'Bodies that make or enforce rules',
  organisations: 'Companies and other bodies speaking about themselves',
  research: 'Journals, studies and reports',
  news: 'Journalists and the trade press',
  voices: 'Experts, practitioners and communities',
}

/** How a source is doing: `off` is switched off, `failing` failed its last fetch or test, `quiet` brought nothing for 14 days. */
export type SourceState = 'working' | 'quiet' | 'failing' | 'off'

/** Why a source could not be read: one word from the short set every kind of source shares. */
export type ReasonCode = 'no_answer' | 'site_error' | 'not_found' | 'refused' | 'certificate' | 'not_a_feed' | 'other'

/** The reason words the service may send, in the order the service lists them. */
export const REASON_CODES: readonly ReasonCode[] = ['no_answer', 'site_error', 'not_found', 'refused', 'certificate', 'not_a_feed', 'other']

export interface FollowingSource {
  id: number
  name: string
  address: string
  /** The built-in service this row stands for ("hacker_news", "community_papers"), or null for a feed. */
  builtin: string | null
  /** True for a site without a feed, which Spyglass follows by reading its page. */
  page: boolean
  kind: SourceKind | null
  /** Real area keys only: empty when the source is general or not yet assigned. */
  areas: string[]
  general: boolean
  enabled: boolean
  state: SourceState
  state_detail: string | null
  newest_at: string | null
  stories_30d: number
  /** Stories of the last 30 days that reached a brief; null where the service cannot tell. */
  in_brief_30d: number | null
  /** Why its newest collection or test failed, or null when it did not fail. */
  reason: ReasonCode | null
  /** When it last worked, from a collection or a test (ISO time), or null when it never has. */
  last_good_at: string | null
  /** Hacker News's search words (an empty text when none); null for every other source. */
  search_words: string | null
}

export interface FollowingArea {
  key: string
  label: string
  description: string
  details: string[]
  sources: FollowingSource[]
  stories_30d: number
}

export interface FollowingView {
  areas: FollowingArea[]
  general: FollowingSource[]
  unassigned: FollowingSource[]
  /** What the data folder holds of the earlier way of following (names to watch, followed subjects). */
  earlier: { watch_names: number; subjects: number }
  /** True when a channel for sending things in (Slack, Raindrop, mail) is set up. */
  sent_by_you: boolean
}

/** The outcome of testing one source or address. */
export interface SourceTest {
  works: boolean
  items: number | null
  newest_at: string | null
  reason: string | null
  /** The shared reason word when it does not work, or null. */
  reason_code: ReasonCode | null
  /** A kind the service suggests for it, when it can. */
  suggested_kind: SourceKind | null
}

/** What "Try fixes" found: a different address of the feed, or the page to follow as a page source. */
export interface FixOffer {
  kind: 'address' | 'page_source'
  address: string
  items: number
  newest_at: string | null
  /** True for a page at the feed's own address: following it changes this row itself into a page source. */
  in_place: boolean
}

/** The outcome of "Try fixes": whether the source works again, the steps tried, an offer and a sentence. */
export interface FixResult {
  fixed: boolean
  tried: string[]
  offer: FixOffer | null
  reason_code: ReasonCode | null
  message: string
}

type Raw = Record<string, unknown>
const rec = (value: unknown): Raw => (value && typeof value === 'object' && !Array.isArray(value) ? (value as Raw) : {})
const text = (value: unknown, fallback = ''): string => (typeof value === 'string' ? value : fallback)
const orNull = (value: unknown): string | null => (typeof value === 'string' && value ? value : null)
const count = (value: unknown): number => (typeof value === 'number' && Number.isFinite(value) ? value : 0)
const maybeCount = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null)
const list = (value: unknown): unknown[] => (Array.isArray(value) ? value : [])
const strings = (value: unknown): string[] => list(value).filter((entry): entry is string => typeof entry === 'string')

/** A kind word the service sent, or null when it is not one of the five. */
export function cleanKind(value: unknown): SourceKind | null {
  return (SOURCE_KINDS as readonly unknown[]).includes(value) ? (value as SourceKind) : null
}

const STATES: readonly SourceState[] = ['working', 'quiet', 'failing', 'off']

/** A reason word the service sent, or null when it is not one of the shared set. */
export function cleanReason(value: unknown): ReasonCode | null {
  return (REASON_CODES as readonly unknown[]).includes(value) ? (value as ReasonCode) : null
}

/** One source from the service; unknown fields are ignored and missing ones get a plain default. */
export function cleanSource(raw: unknown): FollowingSource {
  const row = rec(raw)
  return {
    id: count(row.id),
    name: text(row.name, text(row.address, 'Untitled source')),
    address: text(row.address),
    builtin: orNull(row.builtin),
    page: row.page === true,
    kind: cleanKind(row.kind),
    areas: strings(row.areas),
    general: row.general === true,
    enabled: row.enabled !== false,
    state: STATES.includes(row.state as SourceState) ? (row.state as SourceState) : 'working',
    state_detail: orNull(row.state_detail),
    newest_at: orNull(row.newest_at),
    stories_30d: count(row.stories_30d),
    in_brief_30d: maybeCount(row.in_brief_30d),
    reason: cleanReason(row.reason),
    last_good_at: orNull(row.last_good_at),
    search_words: typeof row.search_words === 'string' ? row.search_words : null,
  }
}

/** One area from the service. */
export function cleanArea(raw: unknown): FollowingArea {
  const row = rec(raw)
  return {
    key: text(row.key),
    label: text(row.label, 'Untitled area'),
    description: text(row.description),
    details: strings(row.details),
    sources: list(row.sources).map(cleanSource),
    stories_30d: count(row.stories_30d),
  }
}

/** The whole page's content from the service's reply. */
export function cleanFollowing(raw: unknown): FollowingView {
  const body = rec(raw)
  const earlier = rec(body.earlier)
  return {
    areas: list(body.areas).map(cleanArea),
    general: list(body.general).map(cleanSource),
    unassigned: list(body.unassigned).map(cleanSource),
    earlier: { watch_names: count(earlier.watch_names), subjects: count(earlier.subjects) },
    sent_by_you: body.sent_by_you === true,
  }
}

/** The result of a source test from the service. */
export function cleanTest(raw: unknown): SourceTest {
  const body = rec(raw)
  return {
    works: body.works === true,
    items: maybeCount(body.items),
    newest_at: orNull(body.newest_at),
    reason: orNull(body.reason),
    reason_code: cleanReason(body.reason_code),
    suggested_kind: cleanKind(body.suggested_kind),
  }
}

/** The offer of "Try fixes", or null when there is none or it is not one the page knows. */
function cleanOffer(raw: unknown): FixOffer | null {
  const body = rec(raw)
  const kind = body.kind === 'address' || body.kind === 'page_source' ? body.kind : null
  const address = text(body.address)
  if (!kind || !address) return null
  return { kind, address, items: count(body.items), newest_at: orNull(body.newest_at), in_place: body.in_place === true }
}

/** The result of "Try fixes" from the service. */
export function cleanFix(raw: unknown): FixResult {
  const body = rec(raw)
  return {
    fixed: body.fixed === true,
    tried: strings(body.tried),
    offer: cleanOffer(body.offer),
    reason_code: cleanReason(body.reason_code),
    message: text(body.message),
  }
}
