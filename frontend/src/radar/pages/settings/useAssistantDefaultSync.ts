// useAssistantDefaultSync: lets the Settings page follow a choice of the assistant's engine and model that
// was saved somewhere else (the engine menu in a page assistant's chat), so the row "The assistant" in the
// block "Which AI does what" changes at once without a reload.
import { useEffect, useRef } from 'react'
import { useAssistantDefault } from '../../assistant/assistantDefault'
import type { SettingsValues } from './api'

/**
 * Merge the saved choice into the settings shown whenever it changes elsewhere. Only a change of the
 * shared value acts: a reload of the settings that brings other values (for example after the settings
 * assistant changed something) is not undone by an older shared value.
 */
export function useAssistantDefaultSync(values: SettingsValues | null | undefined, merge: (stored: SettingsValues) => void): void {
  const shared = useAssistantDefault()
  const latest = useRef({ values, merge })
  useEffect(() => {
    latest.current = { values, merge }
  })
  useEffect(() => {
    const { values: current, merge: apply } = latest.current
    if (!shared || !current) return
    const same = String(current.assist_default_engine ?? '') === shared.engine && String(current.assist_default_model ?? '') === shared.model
    if (!same) apply({ assist_default_engine: shared.engine, assist_default_model: shared.model })
  }, [shared])
}
