// useFollowingChanges: the small changes the page makes without a dialog (switch a source, move an area,
// make a source general, test one now). Each asks the service, loads the page again when it worked, and
// tells the reader in a toast when it did not. The page never shows a change the service did not make.
import { useState } from 'react'
import { errorMessage } from '../../api/errors'
import { clearResourceCache } from '../../hooks/useResource'
import { toast } from '../../ui'
import { relativeTime } from '../../lib/format'
import { patchSource, setSourceEnabled, testSource, updateArea } from './api'
import type { FollowingArea, FollowingSource } from './types'

/** What a test of a source says, in one sentence. */
export function testSentence(name: string, result: { works: boolean; items: number | null; newest_at: string | null; reason: string | null }): string {
  if (!result.works) return result.reason ? `${name} does not work: ${result.reason}` : `${name} does not work.`
  const items = result.items === null ? '' : `: ${result.items} ${result.items === 1 ? 'item' : 'items'}`
  const newest = result.newest_at ? `${items ? ', ' : ': '}newest ${relativeTime(result.newest_at)}` : ''
  return `${name} works${items}${newest}.`
}

/** The changes, with `busyId` (the source being changed) and `reload` to call after a change that worked. */
export function useFollowingChanges(reload: () => void) {
  const [busyId, setBusyId] = useState<number | null>(null)

  /** Run a change for one source; it is shown as busy meanwhile. */
  const forSource = async (id: number, change: () => Promise<unknown>) => {
    setBusyId(id)
    try {
      await change()
      reload()
    } catch (cause) {
      toast(errorMessage(cause), { tone: 'error' })
    } finally {
      setBusyId(null)
    }
  }

  return {
    busyId,
    /** Switch a source on or off. */
    toggle: (source: FollowingSource, enabled: boolean) => forSource(source.id, () => setSourceEnabled(source.id, enabled)),
    /** Make a source serve every area. */
    makeGeneral: (source: FollowingSource) => forSource(source.id, () => patchSource(source.id, { general: true })),
    /** Test a source now and say what came back. */
    test: async (source: FollowingSource) => {
      setBusyId(source.id)
      try {
        toast(testSentence(source.name, await testSource(source.id)))
      } catch (cause) {
        toast(errorMessage(cause), { tone: 'error' })
      } finally {
        setBusyId(null)
      }
    },
    /** Move an area to a place in the list (0-based). The profile that other pages read is now out of date. */
    move: async (area: FollowingArea, position: number) => {
      try {
        await updateArea(area.key, { position })
        clearResourceCache('profile')
        reload()
      } catch (cause) {
        toast(errorMessage(cause), { tone: 'error' })
      }
    },
  }
}
