// The folder Spyglass writes saved notes into, as the service last reported it. It is loaded once and
// shared: the Settings part "Saved notes" changes it, and "Save note" on a story is switched off until a
// folder that exists is chosen. Until the answer arrives, and when it cannot be loaded, no folder counts
// as chosen.
import { useEffect, useSyncExternalStore } from 'react'
import { getNotesFolder } from '../api/client'
import type { NotesFolder } from '../api/types'

// null until the service has answered.
let current: NotesFolder | null = null
let request: Promise<void> | null = null
// Bumped by every reset, so an answer that arrives after a reset is dropped instead of stored.
let generation = 0
const listeners = new Set<() => void>()

/** Subscribe to changes of the folder (for useSyncExternalStore). */
function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

/** Store the folder as the service reported it, and tell every subscribed component. */
export function setNotesFolder(value: NotesFolder | null): void {
  current = value
  listeners.forEach((listener) => listener())
}

/** Forget the cached answer (tests, and a full reload of data). */
export function resetNotesFolder(): void {
  generation += 1
  request = null
  setNotesFolder(null)
}

/** Ask the service once; a failure leaves "no folder" and lets a later visit ask again. */
function load(): void {
  if (current !== null || request) return
  const mine = generation
  request = getNotesFolder()
    .then((answer) => {
      if (mine === generation) setNotesFolder(answer)
    })
    .catch(() => undefined)
    .finally(() => {
      if (mine === generation) request = null
    })
}

/** The folder for saved notes; null while it is not known yet. */
export function useNotesFolder(): NotesFolder | null {
  const value = useSyncExternalStore(subscribe, () => current)
  useEffect(load, [])
  return value
}
