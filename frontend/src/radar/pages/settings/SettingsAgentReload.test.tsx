// Tests for the Settings page beside its assistant: after the assistant changes a setting the forms show
// the new values once BOTH the settings and the engines list have loaded again, whichever arrives first;
// equal data still ends the wait; and a form the reader has typed in keeps the typing and says so.
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { json, serveAgents } from '../../assistant/agentTestKit'
import { PageAgentPanel } from '../../assistant/PageAgentPanel'
import { notifyPageChanged } from '../../assistant/pageSignal'
import { setFetchForTesting } from '../../api/transport'
import SettingsPage from '../SettingsPage'
import type { EngineRow } from './api'
import { clearLoadCache } from '../sources/useLoad'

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
vi.mock('../../api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../api/client')>()),
  getImportButtonKey: vi.fn().mockResolvedValue({ key: '0123456789abcdef0123456789abcdef' }),
  getBrowsers: vi.fn().mockResolvedValue([]),
  getExtensionFolder: vi.fn().mockRejectedValue(new Error('not the desktop app')),
  getAutostart: vi.fn().mockResolvedValue({ available: false, enabled: false }),
  getCapabilities: vi.fn().mockResolvedValue({ pdf_reading: 'full', local_ai: true, missing: [] }),
}))

const engine = (id: string, label: string): EngineRow => ({
  id, label, kind: 'api', available: true, reason: null, models: [], default_model: null, enabled: true, needs_key: false, has_key: false,
  key_source: null, is_default: false, custom: false, base_url: null,
})
const OLD_ENGINES = [engine('openrouter', 'OpenRouter')]
const NEW_ENGINES = [engine('openrouter', 'OpenRouter'), engine('anthropic', 'Anthropic')]
const settings = (time: string) => ({ vault_path: 'C:/Vault', radar_brief_time: time, radar_timezone: '', radar_collect_hours: 2, assist_default_engine: 'openrouter', assist_default_model: '' })

/** A promise settled from outside, to decide which request answers first. */
function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((done) => {
    resolve = done
  })
  return { promise, resolve }
}

const timeBox = () => screen.getByLabelText('Brief time')

beforeEach(() => {
  vi.clearAllMocks()
  clearLoadCache()
  window.localStorage.clear()
  window.history.replaceState(null, '', '/#/settings')
  api.loadEngines.mockResolvedValue(OLD_ENGINES)
  api.loadSettings.mockResolvedValue(settings('06:30'))
  api.loadPrivacy.mockResolvedValue(null)
  api.patchSettings.mockImplementation(async (change: Record<string, unknown>) => ({ ...settings('06:30'), ...change }))
})

afterEach(() => {
  cleanup()
  setFetchForTesting(null)
})

describe('the Settings page after its assistant changed a setting', () => {
  it('shows the new settings when the engines list arrives first', async () => {
    render(<SettingsPage />)
    await waitFor(() => expect(timeBox()).toHaveValue('06:30'))
    const newSettings = deferred<ReturnType<typeof settings>>()
    api.loadEngines.mockResolvedValue(NEW_ENGINES)
    api.loadSettings.mockReturnValue(newSettings.promise)
    act(() => notifyPageChanged('settings'))
    // The engines are back; the settings are still on their way.
    await waitFor(() => expect(api.loadEngines).toHaveBeenCalledTimes(2))
    await act(async () => {
      await Promise.resolve()
    })
    await act(async () => newSettings.resolve(settings('07:45')))
    await waitFor(() => expect(timeBox()).toHaveValue('07:45'))
  })

  it('ends the wait when the data is equal, so a later save by hand keeps its "Saved." note', async () => {
    render(<SettingsPage />)
    await waitFor(() => expect(timeBox()).toHaveValue('06:30'))
    act(() => notifyPageChanged('settings'))
    await waitFor(() => expect(api.loadSettings).toHaveBeenCalledTimes(2))
    await act(async () => {
      await Promise.resolve()
    })
    fireEvent.change(timeBox(), { target: { value: '08:00' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save brief settings' }))
    expect(await screen.findByText(/^Saved\./)).toBeInTheDocument()
    expect(timeBox()).toHaveValue('08:00')
  })

  it('keeps what the reader typed and says quietly that the page changed', async () => {
    render(<SettingsPage />)
    await waitFor(() => expect(timeBox()).toHaveValue('06:30'))
    fireEvent.change(timeBox(), { target: { value: '09:15' } })
    api.loadSettings.mockResolvedValue(settings('07:45'))
    act(() => notifyPageChanged('settings'))
    expect(await screen.findByText(/The assistant changed these settings/)).toBeInTheDocument()
    await waitFor(() => expect(api.loadSettings).toHaveBeenCalledTimes(2))
    expect(timeBox()).toHaveValue('09:15')
  })
})

describe('the block "No assistant is set up yet" on the Settings page', () => {
  it('switches to the AI engines tab even when the address already names it and another tab is open', async () => {
    serveAgents({ messages: () => json({ detail: 'No AI engine is set up. Add one in Settings.' }, 409) })
    window.history.replaceState(null, '', '/#/settings?section=engines')
    render(
      <>
        <SettingsPage />
        <PageAgentPanel page="settings" />
      </>,
    )
    const general = await screen.findByRole('tab', { name: 'General' })
    fireEvent.click(general)
    expect(general).toHaveAttribute('aria-selected', 'true')
    const box = await screen.findByLabelText('Message the assistant')
    fireEvent.change(box, { target: { value: 'hello' } })
    fireEvent.keyDown(box, { key: 'Enter' })
    fireEvent.click(await screen.findByRole('button', { name: 'Go to AI engines' }))
    await waitFor(() => expect(screen.getByRole('tab', { name: 'AI engines' })).toHaveAttribute('aria-selected', 'true'))
  })
})
