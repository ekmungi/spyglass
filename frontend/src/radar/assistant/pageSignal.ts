// One small shared signal: "this page was changed by its assistant". The panel sends it after a step
// that writes or an applied proposal; the page beside the panel listens and loads its data again.
import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import type { AgentName } from './agentApi'

const versions: Record<AgentName, number> = { profile: 0, sources: 0, settings: 0 }
const listeners = new Set<() => void>()

/** Tell the pages of an agent that the agent changed what they show. */
export function notifyPageChanged(page: AgentName): void {
  versions[page] += 1
  listeners.forEach((listener) => listener())
}

/** How many times the page was announced as changed (a number that only goes up). */
function useVersion(page: AgentName): number {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
    () => versions[page],
    () => versions[page],
  )
}

/**
 * Load a page's data again whenever its assistant changed the page. While the reader has unsaved edits
 * in a form the data still loads, the edits are kept as they are, and `changed` turns true so the page
 * can say quietly that it changed; it turns false again when the edits are gone.
 */
export function useReloadOnAgentChange(page: AgentName, reload: () => void, hasEdits: boolean): { changed: boolean } {
  const version = useVersion(page)
  const seen = useRef(version)
  const reloadRef = useRef(reload)
  const editsRef = useRef(hasEdits)
  const [changedAt, setChangedAt] = useState(0)

  useEffect(() => {
    reloadRef.current = reload
    editsRef.current = hasEdits
  })

  useEffect(() => {
    if (version === seen.current) return
    seen.current = version
    reloadRef.current()
    // Only a page with edits needs to tell the reader; otherwise the new data simply appears.
    setChangedAt(editsRef.current ? version : 0)
  }, [version])

  // Once the edits are saved or discarded the line has done its job.
  const cleared = !hasEdits && changedAt !== 0
  if (cleared) setChangedAt(0)

  return { changed: hasEdits && changedAt !== 0 }
}
