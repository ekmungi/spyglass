// Tests for the saved choice of the assistant's engine and model: the one value that Settings and the
// chat both show, how it is saved, and how a change in one place reaches the other.
import { act, renderHook } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getAssistantDefault, refreshAssistantDefault, resetAssistantDefault, saveAssistantDefault, useAssistantDefault } from './assistantDefault'

const api = vi.hoisted(() => ({ patchSettings: vi.fn(), loadSettings: vi.fn() }))
vi.mock('../pages/settings/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('../pages/settings/api')>()), ...api }))

beforeEach(() => {
  vi.clearAllMocks()
  resetAssistantDefault()
})

describe('saveAssistantDefault', () => {
  it('sends the two settings Settings uses, and keeps what the service confirmed', async () => {
    api.patchSettings.mockResolvedValue({ assist_default_engine: 'gemini', assist_default_model: 'flash' })
    await saveAssistantDefault({ engine: 'gemini', model: 'flash' })
    expect(api.patchSettings).toHaveBeenCalledWith({ assist_default_engine: 'gemini', assist_default_model: 'flash' })
    expect(getAssistantDefault()).toEqual({ engine: 'gemini', model: 'flash' })
  })

  it('throws the sentence of the service and keeps the earlier value when the save fails', async () => {
    api.patchSettings.mockResolvedValueOnce({ assist_default_engine: 'claude_code', assist_default_model: 'sonnet' })
    await saveAssistantDefault({ engine: 'claude_code', model: 'sonnet' })
    api.patchSettings.mockRejectedValueOnce(new Error('That model is not offered by this engine.'))
    await expect(saveAssistantDefault({ engine: 'gemini', model: 'nope' })).rejects.toThrow('That model is not offered by this engine.')
    expect(getAssistantDefault()).toEqual({ engine: 'claude_code', model: 'sonnet' })
  })

  it('does not keep a save that the service did not confirm', async () => {
    api.patchSettings.mockResolvedValue({})
    await expect(saveAssistantDefault({ engine: 'gemini', model: 'flash' })).rejects.toThrow(/did not confirm/)
    expect(getAssistantDefault()).toBeNull()
  })
})

describe('refreshAssistantDefault', () => {
  it('reads the saved choice from the settings', async () => {
    api.loadSettings.mockResolvedValue({ assist_default_engine: 'ollama', assist_default_model: 'llama' })
    await refreshAssistantDefault()
    expect(getAssistantDefault()).toEqual({ engine: 'ollama', model: 'llama' })
  })

  it('treats settings without the choice as an empty choice, so the first usable engine shows', async () => {
    api.loadSettings.mockResolvedValue({})
    await refreshAssistantDefault()
    expect(getAssistantDefault()).toEqual({ engine: '', model: '' })
  })

  it('leaves what is known alone when the settings cannot be read', async () => {
    api.patchSettings.mockResolvedValue({ assist_default_engine: 'gemini', assist_default_model: 'flash' })
    await saveAssistantDefault({ engine: 'gemini', model: 'flash' })
    api.loadSettings.mockRejectedValue(new Error('offline'))
    await refreshAssistantDefault()
    expect(getAssistantDefault()).toEqual({ engine: 'gemini', model: 'flash' })
  })
})

describe('useAssistantDefault', () => {
  it('shows a change made elsewhere without a reload, and keeps one object while nothing changes', async () => {
    const { result } = renderHook(() => useAssistantDefault())
    expect(result.current).toBeNull()
    api.patchSettings.mockResolvedValue({ assist_default_engine: 'gemini', assist_default_model: 'flash' })
    await act(() => saveAssistantDefault({ engine: 'gemini', model: 'flash' }))
    expect(result.current).toEqual({ engine: 'gemini', model: 'flash' })
    const first = result.current
    await act(() => saveAssistantDefault({ engine: 'gemini', model: 'flash' }))
    expect(result.current).toBe(first)
  })
})
