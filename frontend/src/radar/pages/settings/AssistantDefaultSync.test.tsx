// Tests that the Settings page and the assistant's engine menu stay in step: a choice saved in the chat
// shows in the row "The assistant" of the block "Which AI does what" at once, without a reload.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getAssistantDefault, resetAssistantDefault, saveAssistantDefault } from '../../assistant/assistantDefault'
import SettingsPage from '../SettingsPage'
import { clearLoadCache } from '../sources/useLoad'
import type { EngineRow } from './api'

const api = vi.hoisted(() => ({
  loadEngines: vi.fn(),
  configureEngine: vi.fn(),
  removeEngine: vi.fn(),
  loadSettings: vi.fn(),
  patchSettings: vi.fn(),
  loadPrivacy: vi.fn(),
}))
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...api }))
vi.mock('./pluginsApi', async (importOriginal) => ({ ...(await importOriginal<typeof import('./pluginsApi')>()), loadPlugins: vi.fn().mockResolvedValue([]) }))

const engine = (id: string, label: string, models: string[]): EngineRow => ({
  id, label, kind: 'api', available: true, reason: null, models: models.map((m) => ({ id: m, label: m })), default_model: models[0], enabled: true,
  needs_key: false, has_key: false, key_source: null, is_default: false, custom: false, base_url: null,
})
const ENGINES = [engine('claude_code', 'Claude Code', ['sonnet', 'opus']), engine('gemini', 'Gemini', ['flash', 'pro'])]
const stored = (engineId: string, model: string) => ({ vault_path: 'C:/Vault', radar_brief_time: '06:30', radar_timezone: '', radar_collect_hours: 2, assist_default_engine: engineId, assist_default_model: model })

beforeEach(() => {
  vi.clearAllMocks()
  clearLoadCache()
  resetAssistantDefault()
  window.localStorage.clear()
  window.history.replaceState(null, '', '/#/settings?section=engines')
  api.loadEngines.mockResolvedValue(ENGINES)
  api.loadSettings.mockResolvedValue(stored('claude_code', 'sonnet'))
  api.loadPrivacy.mockResolvedValue(null)
})
afterEach(() => cleanup())

describe('the assistant row of Settings follows a choice saved in the chat', () => {
  it('shows the new engine and model without a reload', async () => {
    render(<SettingsPage />)
    const block = (await screen.findByRole('heading', { name: 'Which AI does what' })).closest('section') as HTMLElement
    await waitFor(() => expect(within(block).getByText('sonnet')).toBeInTheDocument())
    api.patchSettings.mockResolvedValue({ assist_default_engine: 'gemini', assist_default_model: 'pro' })
    await act(() => saveAssistantDefault({ engine: 'gemini', model: 'pro' }))
    await waitFor(() => expect(within(block).getByText('pro')).toBeInTheDocument())
    expect(within(block).getByText('Gemini')).toBeInTheDocument()
    expect(within(block).queryByText('sonnet')).toBeNull()
    expect(api.loadSettings).toHaveBeenCalledTimes(1)
  })

  it('tells the chat when a choice is saved in Settings', async () => {
    render(<SettingsPage />)
    await screen.findByRole('heading', { name: 'Which AI does what' })
    fireEvent.click(await screen.findByRole('button', { name: 'Change the assistant’s engine' }))
    fireEvent.change(await screen.findByLabelText('Default model'), { target: { value: 'opus' } })
    api.patchSettings.mockResolvedValue({ assist_default_engine: 'claude_code', assist_default_model: 'opus' })
    fireEvent.click(screen.getByRole('button', { name: 'Save default' }))
    await waitFor(() => expect(getAssistantDefault()).toEqual({ engine: 'claude_code', model: 'opus' }))
  })
})
