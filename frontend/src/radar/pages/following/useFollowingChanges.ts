// useFollowingChanges: the small changes the page makes without a dialog (switch a source, move an area,
// test a source now). Each asks the service, loads the page again when it worked, and
// tells the reader in a toast when it did not. The page never shows a change the service did not make.
// Every source has its own busy marker, so two quick changes cannot cross; a move is sent one at a time
// and uses the area's key and the place it holds now.
import { useCallback, useRef, useState } from 'react'
import { errorMessage } from '../../api/errors'
import { clearResourceCache } from '../../hooks/useResource'
import { toast } from '../../ui'
import { setSourceEnabled, testSource, tryFixes, updateArea } from './api'
import type { FixResult, FollowingArea, FollowingSource, FollowingView } from './types'
import { testLine } from './words'

/** The page's content with one source replaced wherever it is listed; nothing else changes. */
export function replaceSourceIn(view: FollowingView, source: FollowingSource): FollowingView {
  const swap = (list: FollowingSource[]) => list.map((entry) => (entry.id === source.id ? source : entry))
  return { ...view, areas: view.areas.map((area) => ({ ...area, sources: swap(area.sources) })), general: swap(view.general), unassigned: swap(view.unassigned) }
}

/** What a source's row says about its last test: still running, or what it found. */
export interface TestNote {
  text: string
  ok: boolean
  testing: boolean
}

/**
 * The changes, with the per-row busy markers, the notes of tests, what the fixes found, and what to focus after a
 * move. `replaceSource` puts a source the service answered with into the page at once, so a test or a fix that
 * worked clears "Failing" without waiting for the page to load again.
 */
export function useFollowingChanges(reload: () => void, getAreas: () => readonly FollowingArea[], replaceSource?: (source: FollowingSource) => void) {
  const [busy, setBusy] = useState<ReadonlySet<number>>(new Set())
  const [notes, setNotes] = useState<Readonly<Record<number, TestNote>>>({})
  const [fixes, setFixes] = useState<Readonly<Record<number, FixResult>>>({})
  // The guards are refs, which change at once, so a double press cannot slip past before the next render.
  const working = useRef(new Set<number>())
  const moving = useRef(false)
  const [announcement, setAnnouncement] = useState('')
  const focusArea = useRef<string | null>(null)

  const mark = useCallback((id: number, on: boolean) => {
    if (on) working.current.add(id)
    else working.current.delete(id)
    setBusy((current) => {
      const next = new Set(current)
      if (on) next.add(id)
      else next.delete(id)
      return next
    })
  }, [])

  /** Run a change for one source: not twice at once for the same row, the row shown busy meanwhile. */
  const forSource = async (id: number, change: () => Promise<unknown>) => {
    if (working.current.has(id)) return
    mark(id, true)
    try {
      await change()
      reload()
    } catch (cause) {
      toast(errorMessage(cause), { tone: 'error' })
    } finally {
      mark(id, false)
    }
  }

  /** Test a source and say what came back in its row. */
  const test = async (source: { id: number }) => {
    setNotes((current) => ({ ...current, [source.id]: { text: 'Testing the source…', ok: true, testing: true } }))
    mark(source.id, true)
    try {
      const { test: result, source: fresh } = await testSource(source.id)
      setNotes((current) => ({ ...current, [source.id]: { ...testLine(result), testing: false } }))
      setFixes((current) => withoutKey(current, source.id))
      if (fresh.id === source.id) replaceSource?.(fresh)
    } catch (cause) {
      setNotes((current) => ({ ...current, [source.id]: { text: errorMessage(cause), ok: false, testing: false } }))
    } finally {
      mark(source.id, false)
    }
  }

  /** Run the fixes that fit why a source fails and say in its row what was tried and found. */
  const fix = async (source: { id: number }) => {
    if (working.current.has(source.id)) return
    setNotes((current) => ({ ...current, [source.id]: { text: 'Trying fixes… this can take up to a minute.', ok: true, testing: true } }))
    mark(source.id, true)
    try {
      const { fix: result, source: fresh } = await tryFixes(source.id)
      setNotes((current) => ({ ...current, [source.id]: { text: result.message, ok: result.fixed, testing: false } }))
      setFixes((current) => ({ ...current, [source.id]: result }))
      if (fresh.id === source.id) replaceSource?.(fresh)
    } catch (cause) {
      setNotes((current) => ({ ...current, [source.id]: { text: errorMessage(cause), ok: false, testing: false } }))
    } finally {
      mark(source.id, false)
    }
  }

  /** Forget a source's note and fix result, once a new address was saved or followed instead. */
  const clear = (id: number) => {
    setNotes((current) => withoutKey(current, id))
    setFixes((current) => withoutKey(current, id))
  }

  /** Move an area one place up or down from where it stands now. Focus goes back to its menu button once the page has loaded. */
  const move = async (key: string, direction: -1 | 1) => {
    if (moving.current) return
    const areas = getAreas()
    const index = areas.findIndex((area) => area.key === key)
    const target = index + direction
    if (index === -1 || target < 0 || target >= areas.length) return
    moving.current = true
    try {
      await updateArea(key, { position: target })
      clearResourceCache('profile')
      setAnnouncement(`Moved ${areas[index].label} to place ${target + 1} of ${areas.length}.`)
      focusArea.current = areas[index].label
      reload()
    } catch (cause) {
      toast(errorMessage(cause), { tone: 'error' })
      moving.current = false
    }
    // After a move that worked, no other move is sent until the page has loaded the new order (see clearFocusArea).
  }

  return {
    busy,
    notes,
    fixes,
    announcement,
    /**
     * The name of the area that was just moved, once, so the page can give focus back to its menu button after it
     * has loaded the new order. Taking it also lets moves be sent again.
     */
    takeFocusArea: () => {
      const label = focusArea.current
      focusArea.current = null
      moving.current = false
      return label
    },
    /** Switch a source on or off. */
    toggle: (source: FollowingSource, enabled: boolean) => forSource(source.id, () => setSourceEnabled(source.id, enabled)),
    /** Test a source now. */
    test,
    /** Try the fixes for a failing source. */
    fix,
    clear,
    move,
  }
}

/** A record without one key (a new object; the old one is left as it was). */
function withoutKey<T>(record: Readonly<Record<number, T>>, id: number): Readonly<Record<number, T>> {
  if (!(id in record)) return record
  const next = { ...record }
  delete next[id]
  return next
}
