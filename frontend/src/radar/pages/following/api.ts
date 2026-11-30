// The Following page's door to the server: one function per address. The addresses under /api/radar go
// through the typed client; the older feed addresses (/api/feeds) go through the same JSON helper the
// Sources page used. Every failure is an ApiError whose message is a plain sentence.
import { request } from '../../api/client'
import { requestJson } from '../sources/http'
import { cleanArea, cleanFix, cleanFollowing, cleanSource, cleanTest, type FixResult, type FollowingArea, type FollowingSource, type FollowingView, type SourceKind, type SourceTest } from './types'

export { captureLink, discoverFeeds, loadSources, loadStatus, startCollect, type FeedCandidate, type PageOffer, type SourcesView, type StatusView } from '../sources/api'

/** Everything the page shows, in one call. */
export async function loadFollowing(signal?: AbortSignal): Promise<FollowingView> {
  return cleanFollowing(await request<unknown>('GET', '/following', undefined, signal))
}

/** Add an area; the service makes its key from the name. */
export async function addArea(label: string, description: string): Promise<FollowingArea> {
  return cleanArea(await request<unknown>('POST', '/following/areas', { label, description }))
}

export interface AreaPatch {
  label?: string
  description?: string
  /** The 0-based place in the list. */
  position?: number
}

/** Rename, describe and/or move an area. */
export async function updateArea(key: string, patch: AreaPatch): Promise<FollowingArea> {
  return cleanArea(await request<unknown>('PATCH', `/following/areas/${encodeURIComponent(key)}`, patch))
}

/** Remove an area, its details and its ties to sources. */
export async function removeArea(key: string): Promise<{ details_removed: number; sources_affected: number }> {
  const body = await request<{ details_removed?: number; sources_affected?: number } | null>('DELETE', `/following/areas/${encodeURIComponent(key)}`)
  return { details_removed: body?.details_removed ?? 0, sources_affected: body?.sources_affected ?? 0 }
}

/** Replace the whole list of details of one area. */
export async function setAreaDetails(key: string, details: string[]): Promise<FollowingArea> {
  return cleanArea(await request<unknown>('PUT', `/following/areas/${encodeURIComponent(key)}/details`, { details }))
}

export interface SourcePatch {
  areas?: string[]
  general?: boolean
  kind?: SourceKind | null
  /** Hacker News only: the search it runs besides the front page (an empty text clears it). */
  search_words?: string
}

/** Change what a source is for (areas or general), its kind, and Hacker News's search words. */
export async function patchSource(id: number, patch: SourcePatch): Promise<FollowingSource> {
  return cleanSource(await request<unknown>('PATCH', `/following/sources/${id}`, patch))
}

/** Test one stored source now: the service reads it once and answers what it found and the row as it now is. */
export async function testSource(id: number): Promise<{ test: SourceTest; source: FollowingSource }> {
  const body = await request<Record<string, unknown> | null>('POST', `/following/sources/${id}/test`)
  return { test: cleanTest(body), source: cleanSource(body?.source) }
}

/** Run the fixes that fit why a source fails (at most a minute); answers what was tried and the row as it now is. */
export async function tryFixes(id: number): Promise<{ fix: FixResult; source: FollowingSource }> {
  const body = await request<Record<string, unknown> | null>('POST', `/following/sources/${id}/fixes`)
  return { fix: cleanFix(body), source: cleanSource(body?.source) }
}

/** Read a new address and save it when it reads as the same type of source; a 422 answer says in a sentence why not. */
export async function changeAddress(id: number, address: string): Promise<FollowingSource> {
  return cleanSource(await request<unknown>('PUT', `/following/sources/${id}/address`, { address }))
}

/** Follow a failing feed's page as a new page source and switch the feed off; answers both rows. */
export async function followAsPage(id: number, address: string): Promise<{ source: FollowingSource; old: FollowingSource }> {
  const body = await request<Record<string, unknown> | null>('POST', `/following/sources/${id}/follow-as-page`, { address })
  return { source: cleanSource(body?.source), old: cleanSource(body?.old) }
}

/** Every story a source has brought over all time (counted once, for the warning before a built-in's address changes). */
export async function storiesTotal(id: number): Promise<number> {
  const body = await request<{ count?: unknown } | null>('GET', `/following/sources/${id}/stories-total`)
  return typeof body?.count === 'number' && Number.isFinite(body.count) ? body.count : 0
}

export interface NewSource {
  url: string
  name?: string
  areas?: string[]
  general?: boolean
  kind?: SourceKind
  /** True for a page without a feed that Spyglass is to read itself; the service checks the page again. */
  page?: boolean
}

/** Add a feed, or a page without one, by its address with what it is for; a 422 answer says in a sentence why not. */
export const addSource = (body: NewSource) => requestJson<{ id: number; name: string }>('POST', '/api/feeds', body)

/** Switch a source on or off. */
export const setSourceEnabled = (id: number, enabled: boolean) => requestJson<unknown>('PATCH', `/api/feeds/${id}`, { enabled })

/** Give a source a name of the reader's own. */
export const renameSource = (id: number, name: string) => requestJson<unknown>('PATCH', `/api/feeds/${id}`, { name })

/** Remove a source (a feed is deleted with its items; a built-in source only leaves the list). */
export const removeSource = (id: number) => requestJson<unknown>('DELETE', `/api/feeds/${id}`)

/** Add a ready-made source by its kind ("hacker_news", "community_papers"). */
export const addBuiltinSource = (kind: string) => requestJson<{ id: number; name: string }>('POST', '/api/feeds/builtin', { kind })
