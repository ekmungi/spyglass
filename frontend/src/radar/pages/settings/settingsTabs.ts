// settingsTabs: the eight tabs of the Settings page and which part (section) sits on which tab. A part is
// named by the end of its heading id, so "vault" is the part whose heading id is "settings-vault".
import type { TabItem } from '../../ui'

export type SettingsTabKey = 'general' | 'engines' | 'plugins' | 'appearance' | 'bring-in' | 'vault' | 'privacy' | 'danger'

/** The strip, in the order the reader sees it. */
export const SETTINGS_TABS: TabItem[] = [
  { key: 'general', label: 'General' },
  { key: 'engines', label: 'AI engines' },
  { key: 'plugins', label: 'Plugins and tools' },
  { key: 'appearance', label: 'Appearance' },
  { key: 'bring-in', label: 'Bringing things in' },
  { key: 'vault', label: 'Vault and filing' },
  { key: 'privacy', label: 'Privacy and usage' },
  // Last, and marked with the red exclamation mark: the two resets that delete data live here.
  { key: 'danger', label: 'Danger zone', alert: 'This tab deletes data', title: 'Reset my data, or reset everything' },
]

/** The parts on each tab, in the order they appear inside it. */
const PARTS_OF_TAB: Record<SettingsTabKey, readonly string[]> = {
  general: ['brief', 'desktop', 'parts'],
  engines: ['engines'],
  plugins: ['plugins'],
  appearance: ['appearance'],
  'bring-in': ['extension', 'bring-in'],
  vault: ['vault', 'filing'],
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

/** The tab that holds a part, for the `section` of the address. A missing or unknown part gives General. */
export function tabForSection(section: string | undefined): SettingsTabKey {
  if (connectorOfSection(section)) return 'plugins'
  const found = (Object.keys(PARTS_OF_TAB) as SettingsTabKey[]).find((tab) => section !== undefined && PARTS_OF_TAB[tab].includes(section))
  return found ?? 'general'
}
