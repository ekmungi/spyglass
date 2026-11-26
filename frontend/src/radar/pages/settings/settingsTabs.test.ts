// Tests for the Settings tab helpers: which tab a section opens, and the section of a connector's row.
import { describe, expect, it } from 'vitest'
import { connectorOfSection, pluginSection, SETTINGS_TABS, tabForSection } from './settingsTabs'

describe('settingsTabs', () => {
  it('puts Plugins and tools right after AI engines', () => {
    const names = SETTINGS_TABS.map((tab) => tab.label)
    expect(names.indexOf('Plugins and tools')).toBe(names.indexOf('AI engines') + 1)
  })

  it('names a connector row in the address and reads the name back', () => {
    expect(pluginSection('slack')).toBe('plugin-slack')
    expect(connectorOfSection('plugin-raindrop')).toBe('raindrop')
    expect(connectorOfSection('plugin-')).toBeUndefined()
    expect(connectorOfSection('vault')).toBeUndefined()
    expect(connectorOfSection(undefined)).toBeUndefined()
  })

  it('puts the Danger zone last, marked with an alert, and opens it for its part', () => {
    const last = SETTINGS_TABS[SETTINGS_TABS.length - 1]
    expect(last).toMatchObject({ key: 'danger', label: 'Danger zone' })
    expect(last.alert).toBeTruthy()
    expect(tabForSection('danger')).toBe('danger')
  })

  it('opens the Plugins and tools tab for the part and for a connector row, and General for anything else', () => {
    expect(tabForSection('plugins')).toBe('plugins')
    expect(tabForSection(pluginSection('mail'))).toBe('plugins')
    expect(tabForSection('nothing')).toBe('general')
  })
})
