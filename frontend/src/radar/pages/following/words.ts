// The sentences of the Following page: the state of a source and its counts, the one line of counts under
// the title, and the confirmation that names what removing an area affects. Plain complete sentences.
import { relativeTime } from '../../lib/format'
import type { FixOffer, FollowingArea, FollowingSource, FollowingView, ReasonCode, SourceTest } from './types'

/** "1 story" or "12 stories": the number with its noun in the right form. */
export function plural(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`
}

/** The one-word state of a source. */
export function stateLabel(source: FollowingSource): string {
  return { working: 'Working', quiet: 'Quiet', failing: 'Failing', off: 'Off' }[source.state]
}

/** The sentence under a source's name: the service's own for a failing or quiet one, and when a working one last brought something. */
export function sourceSentence(source: FollowingSource): string {
  if (source.state === 'off') return 'Switched off. Nothing is read from it.'
  if (source.state === 'failing') return source.state_detail ?? 'The last fetch failed.'
  if (source.state === 'quiet') return source.state_detail ?? 'Nothing new has come from this source lately.'
  const when = relativeTime(source.newest_at)
  return when ? `Newest story ${when}.` : 'Nothing has been read from it yet.'
}

/** When a source last worked, from a collection or a test, as the row says it under a failing state. */
export function lastGoodLine(source: FollowingSource): string {
  const when = source.last_good_at ? new Date(source.last_good_at) : null
  if (!when || Number.isNaN(when.getTime())) return 'It has not worked since it was added.'
  const shown = when.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
  return `Last good read ${shown.replace(',', '')}`
}

/** The two counts of a source; the second is left out where the service cannot tell. */
export function countsLine(source: FollowingSource): string {
  const stories = `${plural(source.stories_30d, 'story', 'stories')} in 30 days`
  return source.in_brief_30d === null ? stories : `${stories} · ${source.in_brief_30d} reached a brief`
}

/** Every source of the page once (a source tied to two areas is listed under both, but counted once). */
function distinctSources(view: FollowingView): FollowingSource[] {
  const seen = new Map<number, FollowingSource>()
  for (const entry of [...view.areas.flatMap((area) => area.sources), ...view.general, ...view.unassigned]) seen.set(entry.id, entry)
  return [...seen.values()]
}

/** The one line of counts under the title. */
export function pageCounts(view: FollowingView): string {
  const sources = distinctSources(view)
  if (view.areas.length === 0 && sources.length === 0) return 'No areas and no sources yet'
  const needLook = sources.filter((entry) => entry.state === 'failing' || entry.state === 'quiet').length
  return [plural(view.areas.length, 'area', 'areas'), plural(sources.length, 'source', 'sources'), needLook > 0 ? `${needLook} need a look` : '']
    .filter(Boolean)
    .join(' · ')
}

/** The confirmation text for removing an area: how many details and sources are affected, as the service counts them. */
export function removeAreaSentence(area: FollowingArea): string {
  const details = area.details.length
  const sources = area.sources.length
  if (details === 0 && sources === 0) return `Removing ${area.label} removes only the area. It has no details and no sources.`
  const removes = details > 0 ? `removes its ${plural(details, 'detail', 'details')}` : ''
  const takesOff = sources > 0 ? `takes it off ${plural(sources, 'source', 'sources')}` : ''
  const tail = sources > 0 ? ' The sources stay. A source with no other area becomes not yet assigned.' : ''
  return `Removing ${area.label} also ${[removes, takesOff].filter(Boolean).join(' and ')}.${tail}`
}

/** The plain phrase of each shared reason, as the service says it after "could not be read: ". */
export const REASON_PHRASES: Record<ReasonCode, string> = {
  no_answer: 'the site did not answer',
  site_error: 'the site reported an error',
  not_found: 'the address was not found',
  refused: 'the site refused access',
  certificate: "the site's security certificate could not be checked",
  not_a_feed: 'the page did not hold a readable feed',
  other: 'something went wrong while reading it',
}

/**
 * What a test of a source says, in one sentence for the row: what it found, or why not. The shared reason gives
 * the phrase the row's state uses; for "other", or without a reason word, the service's own sentence is kept.
 */
export function testLine(result: SourceTest): { text: string; ok: boolean } {
  if (!result.works) {
    const code = result.reason_code
    if (code && code !== 'other') return { text: `Does not work: ${REASON_PHRASES[code]}.`, ok: false }
    return { text: result.reason ? `Does not work: ${result.reason}` : 'Does not work.', ok: false }
  }
  const items = result.items === null ? '' : `: ${plural(result.items, 'item', 'items')}`
  const newest = result.newest_at ? `${items ? ', the' : ': the'} newest ${relativeTime(result.newest_at)}` : ''
  return { text: `Works${items}${newest}.`, ok: true }
}

/** What saving a new address does to a built-in source, with its stories over all time when they are known. */
export function convertSentence(name: string, count: number | null): string {
  const stories = count === null ? 'the stories collected so far' : `the ${plural(count, 'story', 'stories')} collected so far`
  return `Saving a new address turns this into an ordinary feed or page source. Community votes stop, and ${stories} stay in Spyglass but no longer count here. You can add ${name} back from Add source.`
}

/** The request a failing row sends to the Following assistant: the source's number and its plain reason, never its name. */
export function askMessage(id: number, reason: ReasonCode): string {
  return `Source ${id} is failing: ${REASON_PHRASES[reason]}. Please test it again and try the fixes.`
}

/** What a fix found, in one sentence; a page at the feed's own address says first that the row itself changes. */
export function offerSentence(offer: FixOffer): string {
  if (offer.kind === 'address') return `Found a feed at ${offer.address}: ${plural(offer.items, 'item', 'items')}.`
  const lists = `The page ${offer.address} lists ${plural(offer.items, 'article', 'articles')}.`
  if (!offer.in_place) return lists
  return `${lists} Following it changes this row itself into a page source: its name, kind, areas and stories stay, and some recent articles may arrive once more as new stories.`
}
