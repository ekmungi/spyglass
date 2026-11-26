// useAssistantEngine: what the engine menu of a page assistant needs: the engines that exist, the saved
// engine and model of "The assistant" (the same setting Settings shows), and a way to change it. A change
// is saved through the settings; until the service has confirmed it, the earlier choice stays on screen.
import { useCallback, useEffect, useState } from 'react'
import { errorMessage } from '../api/errors'
import { getEngines } from '../api/client'
import type { Engine } from '../api/types'
import { useResource } from '../hooks/useResource'
import { initialEngine, initialModel } from '../pages/settings/defaults'
import { refreshAssistantDefault, saveAssistantDefault, useAssistantDefault, type AssistantDefault } from './assistantDefault'

/** The engine and model to show: the saved ones when they work, else the first engine that is set up; null when none is. */
export function shownChoice(engines: readonly Engine[], saved: AssistantDefault | null): AssistantDefault | null {
  const id = initialEngine(engines, saved?.engine ?? '')
  const row = engines.find((engine) => engine.id === id)
  return row ? { engine: row.id, model: initialModel(row, saved?.model ?? '') } : null
}

export interface AssistantEngine {
  engines: Engine[]
  /** True until the engines and the saved choice are known, so the control does not show a guess. */
  loading: boolean
  /** Set when the engines could not be read and no earlier list is at hand. */
  error: unknown
  choice: AssistantDefault | null
  /** True while a change is being saved. */
  saving: boolean
  /** The service's sentence for a change that failed; null otherwise. */
  saveError: string | null
  choose: (pick: AssistantDefault) => Promise<void>
  /** Read the engines and the saved choice again (a new engine may have been set up in Settings). */
  refresh: () => void
}

/** The saved engine choice of the assistants, with the list of engines and the call that changes it. */
export function useAssistantEngine(): AssistantEngine {
  const engines = useResource('engines', getEngines)
  const saved = useAssistantDefault()
  const [asked, setAsked] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const { reload } = engines

  // Read the saved choice when the panel appears; if it cannot be read, the first engine that works is shown.
  useEffect(() => {
    let current = true
    void refreshAssistantDefault().then(() => current && setAsked(true))
    return () => {
      current = false
    }
  }, [])

  const choose = useCallback(
    async (pick: AssistantDefault) => {
      setSaving(true)
      setSaveError(null)
      try {
        await saveAssistantDefault(pick)
        reload() // the service marks the engine and model in use in its list
      } catch (cause) {
        setSaveError(errorMessage(cause))
      } finally {
        setSaving(false)
      }
    },
    [reload],
  )

  const refresh = useCallback(() => {
    setSaveError(null)
    reload()
    void refreshAssistantDefault()
  }, [reload])

  const list = engines.data ?? []
  const loading = engines.loading || (saved === null && !asked)
  return { engines: list, loading, error: engines.data === undefined ? engines.error : null, choice: shownChoice(list, saved), saving, saveError, choose, refresh }
}
