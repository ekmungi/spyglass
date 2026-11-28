// settingsTabs: the eight tabs of the Settings page and which part (section) sits on which tab. A part is
// named by the end of its heading id, so "notes" is the part whose heading id is "settings-notes". The tab
// "Saved notes" keeps the key "vault" it had when it was named "Vault and filing".
import type { TabItem } from '../../ui'

export type SettingsTabKey = 'general' | 'engines' | 'plugins' | 'appearance' | 'bring-in' | 'vault' | 'privacy' | 'danger'

/** The strip, in the order the reader sees it. */
export const SETTINGS_TABS: TabItem[] = [
  { key: 'general', label: 'General' },
  { key: 'engines', label: 'AI engines' },
  { key: 'plugins', label: 'Plugins and tools' },
  { key: 'appearance', label: 'Appearance' },
  { key: 'bring-in', label: 'Bringing things in' },
  { key: 'vault', label: 'Saved notes' },
  { key: 'privacy', label: 'Privacy and usage' },
  // Last, and marked with the red exclamation mark: the two resets that delete data live here.
  { key: 'danger', label: 'Danger zone', alert: 'This tab deletes data', title: 'Reset my data, or reset everything' },
]

/** The parts on each tab, in the order they appear inside it. */
const PARTS_OF_TAB: Record<SettingsTabKey, readonly string[]> = {
  general: ['brief', 'desktop', 'parts'],
  // The folder in which Claude Code is opened and the filing set-up belong to an engine, so they sit here.
  engines: ['engines', 'vault', 'filing'],
  plugins: ['plugins'],
  appearance: ['appearance'],
  'bring-in': ['extension', 'bring-in'],
  vault: ['notes'],
  privacy: ['privacy', 'usage'],
  danger: ['danger'],
}

/** The start of the `section` that names one connector's row on the Plugins and tools tab. */
const PLUGIN_SECTION_PREFIX = 'plugin-'

/** The `section` of the address that opens Settings on the Plugins and tools tab at one connector's row. */
export function pluginSection(connector: string): string {
  return `${PLUGIN_SECTION_PREFIX}${connector}`
}

/** The connector a `section` names (the part after "plugin-"), or undefined when it names none. */
export function connectorOfSection(section: string | undefined): string | undefined {
  return section?.startsWith(PLUGIN_SECTION_PREFIX) ? section.slice(PLUGIN_SECTION_PREFIX.length) || undefined : undefined
}

/** The parts drawn as their own design and not as a row that opens: the AI engines tab and the Danger zone. */
const PARTS_WITHOUT_ROW: readonly string[] = ['engines', 'danger']

/**
 * The ids of the section rows a `section` of the address points into, the first one being where the page
 * scrolls to. A plug-in names the Plugins and tools row, "bring-in" names both rows of its tab, and a part
 * that is not a row (or a name that is no part) names none.
 */
export function sectionRowIds(section: string | undefined): string[] {
  if (!section) return []
  if (connectorOfSection(section)) return ['settings-plugins']
  if (section === 'bring-in') return ['settings-extension', 'settings-bring-in']
  const known = Object.values(PARTS_OF_TAB).some((parts) => parts.includes(section))
  return known && !PARTS_WITHOUT_ROW.includes(section) ? [`settings-${section}`] : []
}

/** The tab that holds a part, for the `section` of the address. A missing or unknown part gives General. */
export function tabForSection(section: string | undefined): SettingsTabKey {
  if (connectorOfSection(section)) return 'plugins'
  const found = (Object.keys(PARTS_OF_TAB) as SettingsTabKey[]).find((tab) => section !== undefined && PARTS_OF_TAB[tab].includes(section))
  return found ?? 'general'
}
