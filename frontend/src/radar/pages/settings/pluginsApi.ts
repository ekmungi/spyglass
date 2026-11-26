// The Plugins and tools tab's door to the service: the list of plug-ins (/api/radar/plugins), the
// set-up form of a connector, and the connection test. A secret is sent once and never comes back.
import { request } from '../../api/client'
import { normalRow, type PluginRow, type PluginTestResult } from './pluginsRow'

export type { PluginField, PluginRow, PluginState, PluginTestResult } from './pluginsRow'

/** Every plug-in and tool with its state. */
export async function loadPlugins(signal?: AbortSignal): Promise<PluginRow[]> {
  const raw = await request<unknown>('GET', '/plugins', undefined, signal)
  const rows = Array.isArray(raw) ? raw : ((raw as { plugins?: unknown } | null)?.plugins ?? [])
  return (rows as Array<Partial<PluginRow> & { id: string }>).map(normalRow)
}

/** Save a connector's fields; a secret left empty stays as it is. Resolves to the updated row. */
export async function savePlugin(id: string, fields: Record<string, string>): Promise<PluginRow> {
  return normalRow(await request<Partial<PluginRow> & { id: string }>('PUT', `/plugins/${encodeURIComponent(id)}`, { fields }))
}

/** Try the connector with what is stored; the service says in a sentence how it went. */
export const testPlugin = (id: string) => request<PluginTestResult>('POST', `/plugins/${encodeURIComponent(id)}/test`)
