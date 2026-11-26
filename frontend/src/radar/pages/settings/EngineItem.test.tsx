// Tests for one engine card: whether it can also do the daily judging, its key states and the removal
// of a custom server.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { EngineRow } from './api'
import { EngineItem } from './EngineItem'

const api = vi.hoisted(() => ({ configureEngine: vi.fn(), removeEngine: vi.fn() }))
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...api }))

const base: EngineRow = {
  id: 'claude',
  label: 'Claude (subscription)',
  kind: 'cli',
  available: true,
  reason: null,
  models: [],
  default_model: null,
  enabled: true,
  needs_key: false,
}

beforeEach(() => vi.clearAllMocks())
afterEach(cleanup)

const show = (engine: EngineRow, onChange = vi.fn(), onRemoved = vi.fn()) => render(<ul><EngineItem engine={engine} onChange={onChange} onRemoved={onRemoved} /></ul>)
const about = () => screen.getByRole('img', { name: /^About / }).getAttribute('aria-label') ?? ''

describe('EngineItem and the daily judging', () => {
  it('shows a "Can judge" badge and says in the explanation that the engine can also do the daily judging', () => {
    show({ ...base, can_judge: true })
    expect(screen.getByText('Can judge')).toHaveClass('rst-badge')
    expect(about()).toContain('Can also do the daily judging.')
  })

  it('shows no badge for an engine that cannot, and says it serves the assistant only', () => {
    show({ ...base, can_judge: false })
    expect(screen.queryByText('Can judge')).not.toBeInTheDocument()
    expect(about()).toContain('Cannot do the daily judging. It serves the assistant only.')
  })

  it('reads a missing value as false', () => {
    show(base)
    expect(screen.queryByText('Can judge')).not.toBeInTheDocument()
    expect(about()).toContain('Cannot do the daily judging. It serves the assistant only.')
  })
})

describe('EngineItem keys', () => {
  const hosted: EngineRow = { ...base, id: 'openai', label: 'OpenAI API', kind: 'api', needs_key: true, has_key: true, key_source: 'keyring' }

  it('says a key is stored, and replaces it or removes it', async () => {
    api.configureEngine.mockImplementation(async (_id: string, change: Record<string, unknown>) => ({ ...hosted, ...change }))
    const onChange = vi.fn()
    show(hosted, onChange)
    expect(screen.getByText('Key stored')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Replace key' }))
    expect(screen.getByLabelText('API key for OpenAI API')).toHaveValue('')
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByLabelText('API key for OpenAI API')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Remove key' }))
    await waitFor(() => expect(api.configureEngine).toHaveBeenCalledWith('openai', { api_key: '' }))
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ has_key: false })))
    expect(await screen.findByText('Key removed.')).toBeInTheDocument()
  })

  it('says a key set outside Spyglass is set there, on the line and in a second line, with no field', () => {
    show({ ...hosted, key_source: 'env' })
    const line = screen.getByText('Set outside Spyglass')
    expect(line.closest('.rst-card__control')).not.toBeNull()
    expect(screen.getByText("The key is read from this computer's environment settings and cannot be changed here.")).toHaveClass('rst-card__hint')
    expect(screen.queryByLabelText(/API key/)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Remove key' })).not.toBeInTheDocument()
  })

  it('saves a pasted key with the Enter key as well as with its button', async () => {
    api.configureEngine.mockImplementation(async (_id: string, change: Record<string, unknown>) => ({ ...hosted, has_key: false, ...change }))
    show({ ...hosted, has_key: false })
    const field = screen.getByLabelText('API key for OpenAI API')
    fireEvent.change(field, { target: { value: 'sk-test-0000' } })
    fireEvent.submit(field)
    await waitFor(() => expect(api.configureEngine).toHaveBeenCalledWith('openai', { api_key: 'sk-test-0000' }))
  })
})

describe('EngineItem custom server', () => {
  it('removes a custom server only after a second click', async () => {
    api.removeEngine.mockResolvedValue(null)
    const onRemoved = vi.fn()
    show({ ...base, id: 'custom-lab', label: 'Lab server', kind: 'custom', custom: true, base_url: 'http://10.0.0.5:8000/v1' }, vi.fn(), onRemoved)
    const card = screen.getByText('Lab server', { selector: '.rst-name' }).closest('.rst-card') as HTMLElement
    expect(card.querySelector('.rst-tile')).toHaveTextContent('LS')
    fireEvent.click(within(card).getByRole('button', { name: 'Remove this server' }))
    expect(api.removeEngine).not.toHaveBeenCalled()
    fireEvent.click(within(card).getByRole('button', { name: 'Click again to remove it and its key' }))
    await waitFor(() => expect(onRemoved).toHaveBeenCalledWith('custom-lab'))
  })
})
