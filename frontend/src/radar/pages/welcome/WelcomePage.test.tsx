// Tests for the first-start page: the data folder and vault form, and the restart wait.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import type { FirstStart } from '../../api/types'
import { WelcomePage } from './WelcomePage'

const api = vi.hoisted(() => ({
  saveFirstStart: vi.fn(),
}))
const wait = vi.hoisted(() => ({ waitForService: vi.fn() }))
vi.mock('../../api/client', async (original) => ({ ...(await original<typeof import('../../api/client')>()), ...api }))
vi.mock('../../api/waitForService', () => wait)

const FRESH: FirstStart = { needed: true, data_dir: 'C:\\Users\\me\\.spyglass\\data', vault_path: null }

beforeEach(() => {
  vi.clearAllMocks()
  api.saveFirstStart.mockResolvedValue({ restart: false, data_dir: FRESH.data_dir })
  wait.waitForService.mockResolvedValue(true)
})

afterEach(() => cleanup())

const folderField = () => screen.getByLabelText('Data folder') as HTMLInputElement
const vaultField = () => screen.getByLabelText('Obsidian vault (optional)') as HTMLInputElement
const save = () => screen.getByRole('button', { name: 'Save and continue' })

describe('WelcomePage data section', () => {
  it('prefills the data folder and leaves the vault empty', () => {
    render(<WelcomePage firstStart={FRESH} onDone={vi.fn()} />)
    expect(screen.getByRole('heading', { name: 'Welcome to Spyglass' })).toBeInTheDocument()
    expect(folderField().value).toBe(FRESH.data_dir)
    expect(vaultField().value).toBe('')
    expect(screen.getByText(/stays when you remove the plugin/)).toBeInTheDocument()
  })

  it('prefills a vault that is already chosen', () => {
    render(<WelcomePage firstStart={{ ...FRESH, vault_path: 'D:\\Vault' }} onDone={vi.fn()} />)
    expect(vaultField().value).toBe('D:\\Vault')
  })

  it('saves the trimmed values, sends null for an empty vault, and finishes when no restart is needed', async () => {
    const onDone = vi.fn()
    render(<WelcomePage firstStart={FRESH} onDone={onDone} />)
    fireEvent.change(folderField(), { target: { value: '  D:\\Spy  ' } })
    fireEvent.change(vaultField(), { target: { value: '   ' } })
    fireEvent.click(save())
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1))
    expect(api.saveFirstStart).toHaveBeenCalledWith({ data_dir: 'D:\\Spy', vault_path: null })
  })

  it('sends a typed vault path trimmed', async () => {
    render(<WelcomePage firstStart={FRESH} onDone={vi.fn()} />)
    fireEvent.change(vaultField(), { target: { value: ' D:\\Vault ' } })
    fireEvent.click(save())
    await waitFor(() => expect(api.saveFirstStart).toHaveBeenCalledWith({ data_dir: FRESH.data_dir, vault_path: 'D:\\Vault' }))
  })

  it('shows the sentence of a refused choice and changes nothing else', async () => {
    api.saveFirstStart.mockRejectedValue(new ApiError('That folder is not writable.', { status: 400, kind: 'http', path: '/x' }))
    const onDone = vi.fn()
    render(<WelcomePage firstStart={FRESH} onDone={onDone} />)
    fireEvent.click(save())
    expect(await screen.findByRole('alert')).toHaveTextContent('That folder is not writable.')
    expect(folderField().value).toBe(FRESH.data_dir)
    expect(save()).toBeEnabled()
    expect(onDone).not.toHaveBeenCalled()
  })

  it('disables the button while saving', async () => {
    let finish: (value: unknown) => void = () => {}
    api.saveFirstStart.mockReturnValue(new Promise((resolve) => (finish = resolve)))
    render(<WelcomePage firstStart={FRESH} onDone={vi.fn()} />)
    fireEvent.click(save())
    await waitFor(() => expect(save()).toBeDisabled())
    finish({ restart: false, data_dir: FRESH.data_dir })
  })
})

describe('WelcomePage restart', () => {
  beforeEach(() => api.saveFirstStart.mockResolvedValue({ restart: true, data_dir: 'D:\\Spy' }))

  it('replaces the form with a status line, waits for the service and reloads', async () => {
    const reload = vi.fn()
    render(<WelcomePage firstStart={FRESH} onDone={vi.fn()} reload={reload} />)
    fireEvent.click(save())
    expect(await screen.findByRole('status')).toHaveTextContent('Spyglass is starting again on the new folder. This page reloads when it is ready.')
    expect(screen.queryByLabelText('Data folder')).toBeNull()
    await waitFor(() => expect(reload).toHaveBeenCalledTimes(1))
    expect(wait.waitForService).toHaveBeenCalledWith({ afterStop: true })
  })

  it('says so and points to the session when the service does not come back', async () => {
    wait.waitForService.mockResolvedValue(false)
    const reload = vi.fn()
    render(<WelcomePage firstStart={FRESH} onDone={vi.fn()} reload={reload} />)
    fireEvent.click(save())
    expect(await screen.findByText(/did not start again within a minute/)).toHaveTextContent(/Ask Claude Code or Codex to open Spyglass/)
    expect(reload).not.toHaveBeenCalled()
  })
})
