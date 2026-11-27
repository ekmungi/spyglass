// useFollowingChanges: the small changes the page makes without a dialog (switch a source, move an area,
// make a source general, test one now). Each asks the service, loads the page again when it worked, and
// tells the reader in a toast when it did not. The page never shows a change the service did not make.
// Every source has its own busy marker, so two quick changes cannot cross; a move is sent one at a time
// and uses the area's key and the place it holds now.
import { useCallback, useRef, useState } from 'react'
import { errorMessage } from '../../api/errors'
import { clearResourceCache } from '../../hooks/useResource'
import { toast } from '../../ui'
import { patchSource, setSourceEnabled, testSource, updateArea } from './api'
import type { FollowingArea, FollowingSource } from './types'
import { testLine } from './words'

/** What a source's row says about its last test: still running, or what it found. */
export interface TestNote {
  text: string
  ok: boolean
  testing: boolean
}

/** The changes, with the per-row busy markers, the notes of tests, and what to focus after a move. */
export function useFollowingChanges(reload: () => void, getAreas: () => readonly FollowingArea[]) {
  const [busy, setBusy] = useState<ReadonlySet<number>>(new Set())
  const [notes, setNotes] = useState<Readonly<Record<number, TestNote>>>({})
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
      const line = testLine(await testSource(source.id))
      setNotes((current) => ({ ...current, [source.id]: { ...line, testing: false } }))
    } catch (cause) {
      setNotes((current) => ({ ...current, [source.id]: { text: errorMessage(cause), ok: false, testing: false } }))
    } finally {
      mark(source.id, false)
    }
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
    /** Make a source serve every area. */
    makeGeneral: (source: FollowingSource) => forSource(source.id, () => patchSource(source.id, { general: true })),
    test,
    move,
  }
}
