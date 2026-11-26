// Tests for the engine menu in the header of a page assistant: it shows the saved engine and model, saves a
// new choice through the settings, keeps the earlier choice when the save fails, cannot be used while an
// answer is being written, and stays in step with Settings. The service is a fake.
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import type { Engine } from '../api/types'
import { aThread, serveAgents, sse } from './agentTestKit'
import { getAssistantDefault, resetAssistantDefault, saveAssistantDefault } from './assistantDefault'
import { PageAgentPanel } from './PageAgentPanel'
import { getPageAgentState, resetPageAgentState } from './pageAgentStore'
import { clearResourceCache } from '../hooks/useResource'

const api = vi.hoisted(() => ({ patchSettings: vi.fn(), loadSettings: vi.fn() }))
vi.mock('../pages/settings/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('../pages/settings/api')>()), ...api }))

const engine = (over: Partial<Engine> & Pick<Engine, 'id' | 'label'>): Engine => ({ kind: 'api', available: true, reason: null, models: [], default_model: null, ...over })
const ENGINES = [
  engine({ id: 'claude_code', label: 'Claude Code (your subscription)', is_default: true, models: [{ id: 'sonnet', label: 'Sonnet' }, { id: 'opus', label: 'Opus' }], default_model: 'sonnet' }),
  engine({ id: 'gemini', label: 'Gemini', models: [{ id: 'flash', label: 'Flash' }, { id: 'pro', label: 'Pro' }], default_model: 'flash' }),
  engine({ id: 'openai', label: 'OpenAI', available: false, reason: 'No key', models: [{ id: 'gpt', label: 'GPT' }], default_model: 'gpt' }),
]
const saved = (engineId: string, model: string) => ({ assist_default_engine: engineId, assist_default_model: model })

beforeEach(() => {
  vi.clearAllMocks()
  resetPageAgentState()
  resetAssistantDefault()
  clearResourceCache()
  window.history.replaceState(null, '', '/#/profile')
  api.loadSettings.mockResolvedValue(saved('claude_code', 'sonnet'))
  api.patchSettings.mockImplementation(async (change: Record<string, unknown>) => change)
})
afterEach(() => {
  cleanup()
  setFetchForTesting(null)
})

/** The panel with a service that has the engines above. */
function renderPanel(page: 'profile' | 'settings' = 'profile', options: Parameters<typeof serveAgents>[0] = {}) {
  const service = serveAgents({ thread: aThread(page), engines: () => ENGINES, ...options })
  render(<PageAgentPanel page={page} />)
  return service
}
const control = () => screen.findByRole('button', { name: /AI engine/ })

describe('the engine menu in the header of a page assistant', () => {
  it('shows the saved engine and model', async () => {
    api.loadSettings.mockResolvedValue(saved('gemini', 'pro'))
    renderPanel()
    expect(await control()).toHaveTextContent('Gemini · Pro')
  })

  it('shows the first engine that is set up when nothing is saved yet', async () => {
    api.loadSettings.mockResolvedValue({})
    renderPanel()
    expect(await control()).toHaveTextContent('Claude Code · Sonnet')
  })

  it('says that no engine is set up and leads to Settings, AI engines', async () => {
    renderPanel('profile', { engines: () => [ENGINES[2]] })
    fireEvent.click(await screen.findByRole('button', { name: 'Set one up' }))
    expect(window.location.hash).toBe('#/settings?section=engines')
  })

  it('asks Settings to show its AI engines tab when the page is Settings itself', async () => {
    window.history.replaceState(null, '', '/#/settings')
    renderPanel('settings', { engines: () => [ENGINES[2]] })
    fireEvent.click(await screen.findByRole('button', { name: 'Set one up' }))
    expect(getPageAgentState().settingsTab?.tab).toBe('engines')
  })

  it('shows no control when the engines cannot be read, and the rest of the panel still works', async () => {
    renderPanel('profile', { engines: undefined })
    expect(await screen.findByLabelText('Message the assistant')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /AI engine/ })).toBeNull()
  })
})

describe('choosing in the menu', () => {
  it('saves the engine through the settings, then shows it, with the sentence that this is the same setting', async () => {
    renderPanel()
    fireEvent.click(await control())
    expect(screen.getByText('This is the same setting as The assistant in Settings.')).toBeInTheDocument()
    expect(screen.queryByText('OpenAI')).toBeNull()
    fireEvent.click(screen.getByRole('menuitemradio', { name: 'Gemini' }))
    await waitFor(() => expect(api.patchSettings).toHaveBeenCalledWith(saved('gemini', 'flash')))
    await waitFor(() => expect(screen.getByRole('button', { name: /AI engine/ })).toHaveTextContent('Gemini · Flash'))
    expect(getAssistantDefault()).toEqual({ engine: 'gemini', model: 'flash' })
  })

  it('saves a model of the engine in use', async () => {
    renderPanel()
    fireEvent.click(await control())
    fireEvent.click(screen.getByRole('menuitemradio', { name: 'Opus' }))
    await waitFor(() => expect(api.patchSettings).toHaveBeenCalledWith(saved('claude_code', 'opus')))
    await waitFor(() => expect(screen.getByRole('button', { name: /AI engine/ })).toHaveTextContent('Claude Code · Opus'))
  })

  it('shows the sentence of the service and keeps the earlier choice when the save fails', async () => {
    api.patchSettings.mockRejectedValue(new Error('That model is not offered by this engine.'))
    renderPanel()
    fireEvent.click(await control())
    fireEvent.click(screen.getByRole('menuitemradio', { name: 'Opus' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('That model is not offered by this engine.')
    expect(screen.getByRole('button', { name: /AI engine/ })).toHaveTextContent('Claude Code · Sonnet')
    expect(getAssistantDefault()).toEqual({ engine: 'claude_code', model: 'sonnet' })
  })

  it('takes the Settings link of the menu to the AI engines tab', async () => {
    renderPanel()
    fireEvent.click(await control())
    fireEvent.click(screen.getByRole('menuitem', { name: 'Set up another engine' }))
    expect(window.location.hash).toBe('#/settings?section=engines')
  })

  it('reads the engines again each time the menu opens, so a newly set up engine is listed', async () => {
    let list = ENGINES
    const service = renderPanel('profile', { engines: () => list })
    const button = await control()
    list = [...ENGINES.slice(0, 2), { ...ENGINES[2], available: true, reason: null } as Engine]
    fireEvent.click(button)
    expect(await screen.findByRole('menuitemradio', { name: 'OpenAI' })).toBeInTheDocument()
    expect(service.calls.filter((call) => call === 'GET /engines').length).toBeGreaterThan(1)
  })
})

describe('while an answer is being written', () => {
  it('disables the control, and enables it again when the answer ends', async () => {
    let finish!: () => void
    const gate = new Promise<void>((resolve) => {
      finish = resolve
    })
    serveAgents({
      thread: aThread('profile'),
      engines: () => ENGINES,
      // A stream that stays open until the test lets it end.
      messages: async () => {
        await gate
        return sse([{ type: 'delta', text: 'Done.' }, { type: 'done', message_id: 9 }])
      },
    })
    render(<PageAgentPanel page="profile" />)
    await control()
    fireEvent.change(screen.getByLabelText('Message the assistant'), { target: { value: 'Hello' } })
    fireEvent.keyDown(screen.getByLabelText('Message the assistant'), { key: 'Enter' })
    await waitFor(() => expect(screen.getByRole('button', { name: /AI engine/ })).toBeDisabled())
    await act(async () => {
      finish()
    })
    await waitFor(() => expect(screen.getByRole('button', { name: /AI engine/ })).toBeEnabled())
  })
})

describe('in step with Settings', () => {
  it('shows a choice saved elsewhere, such as in Settings, without a reload', async () => {
    renderPanel()
    expect(await control()).toHaveTextContent('Claude Code · Sonnet')
    await act(() => saveAssistantDefault({ engine: 'gemini', model: 'pro' }))
    expect(screen.getByRole('button', { name: /AI engine/ })).toHaveTextContent('Gemini · Pro')
  })
})
