// Tests for the Settings section "Spyglass on this computer": Quit.
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { openSections } from '../../../test/sections'
import { ApiError } from '../../api/errors'
import { ComputerSection } from './ComputerSection'

const api = vi.hoisted(() => ({
  quitSpyglass: vi.fn(),
}))
const toasts = vi.hoisted(() => vi.fn())
vi.mock('../../api/client', async (original) => ({ ...(await original<typeof import('../../api/client')>()), ...api }))
vi.mock('../../ui', async (original) => ({ ...(await original<typeof import('../../ui')>()), toast: toasts }))

beforeEach(() => {
  vi.clearAllMocks()
  openSections('settings-computer')
  api.quitSpyglass.mockResolvedValue(null)
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('ComputerSection', () => {
  it('says that Spyglass outlives the session that opened it', () => {
    render(<ComputerSection />)
    expect(screen.getByRole('heading', { name: 'Spyglass on this computer' })).toBeInTheDocument()
    expect(screen.getByText(/keeps running when the session that opened it ends/)).toBeInTheDocument()
  })

  it('quits Spyglass and says how to open it again', async () => {
    render(<ComputerSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Quit Spyglass' }))
    expect(await screen.findByText('Spyglass has stopped. To open it again, ask Claude Code or Codex to open Spyglass.')).toBeInTheDocument()
    expect(api.quitSpyglass).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole('button', { name: 'Quit Spyglass' })).toBeNull()
  })

  it('keeps the page as it was and says why when Quit does not go through', async () => {
    api.quitSpyglass.mockRejectedValueOnce(new ApiError('Spyglass refused this request.', { status: 403, kind: 'http', path: '/api/shutdown' }))
    render(<ComputerSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Quit Spyglass' }))
    await waitFor(() => expect(toasts).toHaveBeenCalledWith('Spyglass refused this request.', { tone: 'error' }))
    expect(screen.queryByText(/Spyglass has stopped/)).toBeNull()
    expect(screen.getByRole('button', { name: 'Quit Spyglass' })).toBeEnabled()
  })
})
