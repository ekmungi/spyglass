// assistantDefault: the one saved choice of the AI engine and model that answers in the assistants. Settings
// ("The assistant", in the block "Which AI does what") and the engine menu in a page assistant's chat both
// read and write it, so this small shared store keeps what each of them shows the same without a reload.
import { useSyncExternalStore } from 'react'
import { loadSettings, patchSettings, unconfirmedKeys, type SettingsValues } from '../pages/settings/api'

export interface AssistantDefault {
  engine: string
  model: string
}

/** The sentence shown when the service answers a save without the values that were sent. */
const UNCONFIRMED = 'Spyglass accepted the request but did not confirm the new default, so it may not have been kept. Reload the page to check.'

/** The last value known to be saved; null until it has been read or saved in this window. */
let known: AssistantDefault | null = null
const listeners = new Set<() => void>()

/** Remember a value and tell every listener, unless it is the value already known. */
function remember(value: AssistantDefault): void {
  if (known && known.engine === value.engine && known.model === value.model) return
  known = { engine: value.engine, model: value.model }
  listeners.forEach((listener) => listener())
}

/** The value last known to be saved, or null when none is known yet. */
export function getAssistantDefault(): AssistantDefault | null {
  return known
}

/** React hook: the saved choice, null until known; the same object is returned while it does not change. */
export function useAssistantDefault(): AssistantDefault | null {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
    () => known,
    () => known,
  )
}

/** The two values out of the settings as the service reports them. */
const fromSettings = (values: SettingsValues): AssistantDefault => ({
  engine: String(values.assist_default_engine ?? ''),
  model: String(values.assist_default_model ?? ''),
})

/**
 * Save the choice through the settings call, the same one Settings uses. Resolves once the service
 * confirmed both values, and then every place that shows the choice changes at once. Throws the
 * service's own sentence when the save fails; the earlier value is then kept.
 */
export async function saveAssistantDefault(value: AssistantDefault): Promise<AssistantDefault> {
  const sent: SettingsValues = { assist_default_engine: value.engine, assist_default_model: value.model }
  const stored = await patchSettings(sent)
  if (unconfirmedKeys(sent, stored).length > 0) throw new Error(UNCONFIRMED)
  remember(value)
  return value
}

/** Read the saved choice from the settings; when they cannot be read, what was known stays. */
export async function refreshAssistantDefault(): Promise<void> {
  try {
    remember(fromSettings(await loadSettings()))
  } catch {
    // Not knowing is not a reason to change what is shown; the next save or refresh settles it.
  }
}

/** Forget the value (tests). */
export function resetAssistantDefault(): void {
  known = null
  listeners.forEach((listener) => listener())
}
