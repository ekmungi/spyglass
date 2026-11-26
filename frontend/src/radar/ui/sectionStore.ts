// sectionStore: which section rows are open, remembered per section in the browser's local storage, and the
// requests that open a section and scroll to it (a link that points into the section). Rows read it with
// useSectionOpen; a page calls revealSection when an address or a button names a section.
import { useCallback, useSyncExternalStore } from 'react'

/** The one local-storage key; its value is a JSON object of section id to open (true) or closed (false). */
const STORAGE_KEY = 'spyglass.sections'

/** How long a request to scroll to a section waits for the section to be built, in milliseconds. */
const REVEAL_WINDOW_MS = 5000

// Used when the browser refuses local storage (private mode): the choice then lasts until the page is reloaded.
const fallback = new Map<string, boolean>()
const listeners = new Set<() => void>()
// Sections a link asked to scroll to, with the time after which the request is dropped.
const pendingScroll = new Map<string, number>()

/** Every stored choice; an unreadable or malformed value counts as no choices. */
function readAll(): Record<string, boolean> {
  try {
    const parsed: unknown = JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? '{}')
    return parsed !== null && typeof parsed === 'object' && !Array.isArray(parsed) ? (parsed as Record<string, boolean>) : {}
  } catch {
    return {}
  }
}

/** The stored choice for a section: true (open), false (closed) or undefined when the reader has not chosen yet. */
export function readSectionOpen(id: string): boolean | undefined {
  const stored = readAll()[id]
  return typeof stored === 'boolean' ? stored : fallback.get(id)
}

/** Tell every row that a choice changed. */
function notify(): void {
  listeners.forEach((listener) => listener())
}

/** Remember that a section is open or closed. Storage failures are ignored: the choice is only a preference. */
export function writeSectionOpen(id: string, open: boolean): void {
  if (readSectionOpen(id) === open) return
  fallback.set(id, open)
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...readAll(), [id]: open }))
  } catch {
    /* blocked or full: the in-memory copy above still holds the choice for this visit */
  }
  notify()
}

/** Subscribe to changes of any section's state; returns the unsubscribe function. */
export function subscribeSections(listener: () => void): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

/**
 * Open every named section and ask for the first one to be scrolled into view. A link that points into a
 * section calls this; the section may not be built yet (another tab), so the scroll waits for it.
 */
export function revealSection(...ids: string[]): void {
  if (ids.length === 0) return
  pendingScroll.set(ids[0], Date.now() + REVEAL_WINDOW_MS)
  ids.forEach((id) => writeSectionOpen(id, true))
  notify()
}

/** True once, when a scroll was asked for this section and the request has not expired. */
export function takePendingScroll(id: string): boolean {
  const expires = pendingScroll.get(id)
  if (expires === undefined) return false
  pendingScroll.delete(id)
  return Date.now() <= expires
}

/** Forget every choice and request. Used by the tests, which must not see one another's choices. */
export function resetSectionState(): void {
  fallback.clear()
  pendingScroll.clear()
  try {
    window.localStorage.removeItem(STORAGE_KEY)
  } catch {
    /* nothing stored that can be removed */
  }
}

/** A section's open state, with `defaultOpen` until the reader chooses, and the function that changes it. */
export function useSectionOpen(id: string, defaultOpen: boolean): [boolean, (open: boolean) => void] {
  const open = useSyncExternalStore(
    subscribeSections,
    () => readSectionOpen(id) ?? defaultOpen,
    () => defaultOpen,
  )
  const set = useCallback((next: boolean) => writeSectionOpen(id, next), [id])
  return [open, set]
}
