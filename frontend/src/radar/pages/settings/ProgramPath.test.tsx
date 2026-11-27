// Tests for the path box of a subscription engine's program: what it shows when the program was found,
// when it was not, and how the one button stores a typed path or opens the window to choose a file.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { EngineRow } from './api'
import { EngineControl } from './EngineControl'
import { useSaveState } from './useSaveState'

const api = vi.hoisted(() => ({ configureEngine: vi.fn(), pickProgram: vi.fn() }))
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...api }))

const FOUND = 'C:\\Users\\you\\.local\\bin\\claude.exe'
const GIVEN = 'D:\\Tools\\agy\\bin\\agy.exe'

function engine(over: Partial<EngineRow> = {}): EngineRow {
  return { id: 'antigravity', label: 'Antigravity (your Google plan)', kind: 'cli', available: false, reason: 'Switched off', models: [], default_model: null, enabled: false, needs_key: false, program: { path: null, given: false, file: 'agy.exe' }, ...over }
}

function Row({ start, onChange }: { start: EngineRow; onChange: (next: EngineRow) => void }) {
  const save = useSaveState()
  return (
    <>
      <EngineControl engine={start} save={save} onChange={onChange} />
      <p data-testid="note">{save.message}</p>
    </>
  )
}

const show = (start: EngineRow) => {
  const onChange = vi.fn()
  render(<Row start={start} onChange={onChange} />)
  return onChange
}
const box = (file = 'agy.exe') => screen.getByRole('textbox', { name: `Path to ${file}` }) as HTMLInputElement
const toggle = () => screen.getByRole('switch', { name: 'Use Antigravity (your Google plan)' })

beforeEach(() => vi.clearAllMocks())
afterEach(cleanup)

describe('the path box of a program', () => {
  it('shows a program Spyglass found by itself in grey, with Browse beside it and the switch usable', () => {
    show(engine({ id: 'claude_code', label: 'Claude Code (your subscription)', enabled: true, available: true, reason: null, program: { path: FOUND, given: false, file: 'claude.exe' } }))
    expect(box('claude.exe').value).toBe(FOUND)
    expect(box('claude.exe')).toHaveClass('rst-path--auto')
    expect(screen.getByRole('button', { name: 'Browse for claude.exe' })).toHaveTextContent('Browse')
    expect(screen.getByRole('switch', { name: 'Use Claude Code (your subscription)' })).toBeEnabled()
  })

  it('is empty for a program that was not found, and the switch cannot be used', () => {
    show(engine())
    expect(box().value).toBe('')
    expect(box()).toHaveAttribute('placeholder', 'Path to agy.exe')
    expect(toggle()).toBeDisabled()
  })

  it('lets a program that is switched on but no longer found still be switched off', () => {
    show(engine({ enabled: true }))
    expect(toggle()).toBeEnabled()
    expect(toggle()).toHaveAttribute('aria-checked', 'true')
  })

  it('shows the path the reader gave when its file is gone, so they can empty it and get the search back', async () => {
    api.configureEngine.mockResolvedValue(engine())
    show(engine({ program: { path: null, given: true, stored: GIVEN, file: 'agy.exe' } }))
    expect(box().value).toBe(GIVEN)
    expect(toggle()).toBeDisabled()
    fireEvent.change(box(), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save the path to agy.exe' }))
    await waitFor(() => expect(api.configureEngine).toHaveBeenCalledWith('antigravity', { program_path: '' }))
  })

  it('keeps the box as it is while the window to choose a file is open', async () => {
    let choose: (answer: { path: string | null }) => void = () => undefined
    api.pickProgram.mockReturnValue(new Promise((resolve) => (choose = resolve)))
    show(engine())
    fireEvent.click(screen.getByRole('button', { name: 'Browse for agy.exe' }))
    await waitFor(() => expect(api.pickProgram).toHaveBeenCalled())
    fireEvent.change(box(), { target: { value: 'typed meanwhile' } })
    expect(box().value).toBe('')
    expect(toggle()).toBeDisabled()
    choose({ path: null })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Browse for agy.exe' })).toBeEnabled())
  })

  it('turns the button into Save while a path is typed, and stores it', async () => {
    const stored = engine({ program: { path: GIVEN, given: true, file: 'agy.exe' } })
    api.configureEngine.mockResolvedValue(stored)
    const onChange = show(engine())
    fireEvent.change(box(), { target: { value: `  ${GIVEN} ` } })
    const save = screen.getByRole('button', { name: 'Save the path to agy.exe' })
    expect(save).toHaveTextContent('Save')
    fireEvent.click(save)
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(stored))
    expect(api.configureEngine).toHaveBeenCalledWith('antigravity', { program_path: GIVEN })
    expect(screen.getByTestId('note')).toHaveTextContent('Path saved.')
    expect(api.pickProgram).not.toHaveBeenCalled()
  })

  it('shows a path the reader gave in ordinary text', () => {
    show(engine({ program: { path: GIVEN, given: true, file: 'agy.exe' } }))
    expect(box().value).toBe(GIVEN)
    expect(box()).not.toHaveClass('rst-path--auto')
    expect(toggle()).toBeEnabled()
  })

  it('goes back to the automatic search when the box is emptied and saved', async () => {
    api.configureEngine.mockResolvedValue(engine())
    show(engine({ program: { path: GIVEN, given: true, file: 'agy.exe' } }))
    fireEvent.change(box(), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save the path to agy.exe' }))
    await waitFor(() => expect(api.configureEngine).toHaveBeenCalledWith('antigravity', { program_path: '' }))
    expect(await screen.findByText('Spyglass looks for the program by itself again.')).toBeInTheDocument()
  })

  it('stores at once the file chosen with Browse, and stores nothing when the window is closed', async () => {
    const stored = engine({ program: { path: GIVEN, given: true, file: 'agy.exe' } })
    api.configureEngine.mockResolvedValue(stored)
    api.pickProgram.mockResolvedValueOnce({ path: null }).mockResolvedValueOnce({ path: GIVEN })
    const onChange = show(engine())
    fireEvent.click(screen.getByRole('button', { name: 'Browse for agy.exe' }))
    await waitFor(() => expect(api.pickProgram).toHaveBeenCalledWith('antigravity'))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Browse for agy.exe' })).toBeEnabled())
    expect(api.configureEngine).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Browse for agy.exe' }))
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(stored))
    expect(api.configureEngine).toHaveBeenCalledWith('antigravity', { program_path: GIVEN })
    await waitFor(() => expect(box().value).toBe(GIVEN))
  })

  it('says why a path was refused and keeps what the reader typed', async () => {
    api.configureEngine.mockRejectedValue(new Error('The file must be named agy.exe.'))
    const onChange = show(engine())
    fireEvent.change(box(), { target: { value: 'D:\\Tools\\other.exe' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save the path to agy.exe' }))
    expect(await screen.findByText('The file must be named agy.exe.')).toBeInTheDocument()
    expect(box().value).toBe('D:\\Tools\\other.exe')
    expect(onChange).not.toHaveBeenCalled()
  })

  it('has no box for an engine that runs no program of the reader\'s', () => {
    show(engine({ id: 'plugin_x', label: 'Antigravity (your Google plan)', kind: 'plugin', program: null }))
    expect(screen.queryByRole('textbox')).toBeNull()
    expect(toggle()).toBeEnabled()
  })
})
