// The shape of a plug-in row on the Plugins and tools tab, and the one function that makes any reply a
// complete row. It imports nothing from the request code, so the sample service can use it too.
import { FALLBACK_TEXT } from './pluginsText'

export type PluginState = 'ready' | 'needs_key' | 'not_installed' | 'failing'

/** One field of a connector's set-up form. */
export interface PluginField {
  name: string
  label: string
  secret: boolean
  /** The stored value of a plain field; always null for a secret. */
  value: string | null
  /** Whether a value is stored somewhere (for a secret, the only thing the reader can learn about it). */
  set: boolean
  /** Where the stored value comes from: this computer's environment wins over Spyglass's key store. */
  source: 'env' | 'keyring' | null
  help: string | null
  required: boolean
}

/** A plug-in or tool as the service describes it. */
export interface PluginRow {
  id: string
  name: string
  state: PluginState
  /** The sentence that says what is wrong (for "failing"); may be null otherwise. */
  reason: string | null
  summary: string
  used_by: string
  needs: string[]
  /** The set-up form; empty for a plug-in that needs no set-up. */
  fields: PluginField[]
  /** The numbered steps for getting the key, shown above the form. */
  guide: string[]
}

export interface PluginTestResult {
  ok: boolean
  message: string
}

const STATES: readonly PluginState[] = ['ready', 'needs_key', 'not_installed', 'failing']

/** A list of strings from a value that may be a list, one string or nothing. */
function strings(value: unknown): string[] {
  if (Array.isArray(value)) return value.filter((entry): entry is string => typeof entry === 'string' && entry.trim() !== '')
  return typeof value === 'string' && value.trim() ? [value] : []
}

/** A field with the shape the form relies on; a secret never carries a value, whatever the reply held. */
function normalField(raw: Partial<PluginField>): PluginField {
  const secret = raw.secret === true
  return {
    name: String(raw.name ?? ''),
    label: String(raw.label ?? raw.name ?? ''),
    secret,
    value: secret || typeof raw.value !== 'string' ? null : raw.value,
    set: raw.set === true,
    source: raw.source === 'env' || raw.source === 'keyring' ? raw.source : null,
    help: typeof raw.help === 'string' && raw.help.trim() ? raw.help : null,
    required: raw.required === true,
  }
}

/** A row with every part present: the service's words where it sent them, the fixed fallback wording otherwise. */
export function normalRow(raw: Partial<PluginRow> & { id: string; used_by?: unknown }): PluginRow {
  const fallback = FALLBACK_TEXT[raw.id]
  const usedBy = strings(raw.used_by).join(', ') || fallback?.usedBy || ''
  return {
    id: raw.id,
    name: raw.name || fallback?.name || raw.id,
    state: STATES.includes(raw.state as PluginState) ? (raw.state as PluginState) : 'needs_key',
    reason: typeof raw.reason === 'string' && raw.reason.trim() ? raw.reason : null,
    summary: raw.summary || fallback?.summary || '',
    used_by: usedBy,
    needs: strings(raw.needs),
    fields: Array.isArray(raw.fields) ? raw.fields.map(normalField) : [],
    guide: strings(raw.guide),
  }
}

/** What the reader may learn about a stored value: that it is set, and whether Spyglass or the computer holds it. */
export function storedNote(field: PluginField): string | null {
  if (field.source === 'env') return 'Set outside Spyglass'
  if (field.set && field.secret) return 'Set'
  return field.secret ? 'Not set' : null
}
