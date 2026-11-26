// Tests for the Settings part "Danger zone": two resets, each behind a second click in a red box.
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import { peekResource, clearResourceCache } from '../../hooks/useResource'
import { DangerZoneSection } from './DangerZoneSection'
import type { ResetResult } from './resetApi'

const api = vi.hoisted(() => ({ resetSpyglass: vi.fn() }))
const nav = vi.hoisted(() => vi.fn())
vi.mock('./resetApi', async (original) => ({ ...(await original<typeof import('./resetApi')>()), ...api }))
vi.mock('../../router', async (original) => ({ ...(await original<typeof import('../../router')>()), navigate: nav }))

const DONE: ResetResult = {
  done: true,
  scope: 'data',
  backup: 'before-reset-20260101-120000.db',
  kept: ['Your AI engines, their keys and the models you chose', 'Every backup, including the one made just now'],
  removed: ['Your profile', 'Your feeds, the built-in sources and the feed library\'s own records'],
  problems: [],
}

beforeEach(() => {
  vi.clearAllMocks()
  api.resetSpyglass.mockResolvedValue(DONE)
})

afterEach(() => {
  clearResourceCache()
})

/** The block of one reset, found by its heading. */
function block(name: string): HTMLElement {
  return screen.getByRole('heading', { name }).closest('[data-reset]') as HTMLElement
}

describe('DangerZoneSection', () => {
  it('shows two blocks, each with a heading, one sentence, what it deletes, what it keeps and one button', () => {
    render(<DangerZoneSection />)
    expect(screen.getByRole('heading', { name: 'Danger zone' })).toBeInTheDocument()
    for (const name of ['Reset my data', 'Reset everything']) {
      const part = within(block(name))
      expect(part.getByRole('heading', { name })).toBeInTheDocument()
      expect(part.getByText('This deletes')).toBeInTheDocument()
      expect(part.getByText('This keeps')).toBeInTheDocument()
      expect(part.getAllByRole('list')).toHaveLength(2)
      expect(part.getAllByRole('button')).toHaveLength(1)
      expect(part.getByRole('button', { name })).toBeInTheDocument()
    }
  })

  it('says in each block what is deleted and what is kept, in the words of the two cases', () => {
    render(<DangerZoneSection />)
    const data = within(block('Reset my data'))
    expect(data.getByText('Your profile')).toBeInTheDocument()
    expect(data.getByText(/Your feeds, the built-in sources/)).toBeInTheDocument()
    expect(data.getByText('Your AI engines, their keys and the models you chose')).toBeInTheDocument()
    const everything = within(block('Reset everything'))
    expect(everything.getByText('Every setting you changed, including the brief time and the vault')).toBeInTheDocument()
    expect(everything.getByText(/Every key that Spyglass saved/)).toBeInTheDocument()
    expect(everything.queryByText('Your AI engines, their keys and the models you chose')).toBeNull()
    expect(everything.getByText(/comes from this computer's environment|environment/)).toBeInTheDocument()
  })

  it('does not call the service on the first click: it shows a red box with what will be deleted instead', () => {
    render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset my data' }))
    expect(api.resetSpyglass).not.toHaveBeenCalled()
    const box = screen.getByRole('alertdialog')
    expect(within(box).getByText('Your profile')).toBeInTheDocument()
    expect(within(box).getByRole('button', { name: 'Yes, delete it' })).toBeInTheDocument()
    expect(within(box).getByRole('button', { name: 'Cancel' })).toBeInTheDocument()
    // The button that opened the box is replaced by it.
    expect(screen.queryByRole('button', { name: 'Reset my data' })).toBeNull()
  })

  it('moves the focus into the box when it opens', () => {
    render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset everything' }))
    expect(screen.getByRole('alertdialog')).toContainElement(document.activeElement as HTMLElement)
  })

  it('cancels with the Cancel button and gives the focus back to the first button', () => {
    render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset my data' }))
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('alertdialog')).toBeNull()
    expect(screen.getByRole('button', { name: 'Reset my data' })).toHaveFocus()
    expect(api.resetSpyglass).not.toHaveBeenCalled()
  })

  it('cancels with the Escape key', () => {
    render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset everything' }))
    fireEvent.keyDown(document.activeElement ?? document.body, { key: 'Escape' })
    expect(screen.queryByRole('alertdialog')).toBeNull()
    expect(api.resetSpyglass).not.toHaveBeenCalled()
  })

  it('calls the service only on "Yes, delete it", with the scope of that block', async () => {
    render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset everything' }))
    fireEvent.click(screen.getByRole('button', { name: 'Yes, delete it' }))
    await waitFor(() => expect(api.resetSpyglass).toHaveBeenCalledTimes(1))
    expect(api.resetSpyglass).toHaveBeenCalledWith('everything')
  })

  it('shows that it is working while the call runs, and cannot be clicked twice', async () => {
    let finish: (result: ResetResult) => void = () => {}
    api.resetSpyglass.mockReturnValue(new Promise<ResetResult>((resolve) => (finish = resolve)))
    render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset my data' }))
    const yes = screen.getByRole('button', { name: 'Yes, delete it' })
    fireEvent.click(yes)
    fireEvent.click(yes)
    fireEvent.click(yes)
    expect(api.resetSpyglass).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('status')).toHaveTextContent(/Deleting/)
    expect(screen.getByRole('button', { name: 'Yes, delete it' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeDisabled()
    // Escape does not abandon a reset that is already running.
    fireEvent.keyDown(document.body, { key: 'Escape' })
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
    await act(async () => finish(DONE))
    expect(api.resetSpyglass).toHaveBeenCalledTimes(1)
  })

  it('locks the other block while one is open or working', () => {
    render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset my data' }))
    expect(screen.getByRole('button', { name: 'Reset everything' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.getByRole('button', { name: 'Reset everything' })).toBeEnabled()
  })

  it('afterwards shows what was removed, what was kept, the backup file and a button to Today', async () => {
    render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset my data' }))
    fireEvent.click(screen.getByRole('button', { name: 'Yes, delete it' }))
    const done = await screen.findByRole('status', { name: /Reset my data is done/ })
    expect(within(done).getByText('Your profile')).toBeInTheDocument()
    expect(within(done).getByText('Every backup, including the one made just now')).toBeInTheDocument()
    expect(within(done).getByText('before-reset-20260101-120000.db')).toBeInTheDocument()
    expect(screen.queryByRole('alertdialog')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Go to Today' }))
    expect(nav).toHaveBeenCalledWith({ name: 'today' })
  })

  it('forgets what the pages had loaded, so Today asks again', async () => {
    const holder = peekResource<string>('setup')
    expect(holder).toBeUndefined()
    render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset my data' }))
    fireEvent.click(screen.getByRole('button', { name: 'Yes, delete it' }))
    await screen.findByRole('button', { name: 'Go to Today' })
    expect(peekResource('setup')).toBeUndefined()
  })

  it('names what stayed behind when the service says something could not be removed', async () => {
    api.resetSpyglass.mockResolvedValue({ ...DONE, problems: ['img_cache could not be removed (in use); delete it by hand if you want it gone.'] })
    render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset my data' }))
    fireEvent.click(screen.getByRole('button', { name: 'Yes, delete it' }))
    expect(await screen.findByText(/img_cache could not be removed/)).toBeInTheDocument()
  })

  it('shows the sentence of a refusal, deletes nothing and goes back after Close', async () => {
    api.resetSpyglass.mockRejectedValue(
      new ApiError('Spyglass is collecting or judging stories right now. Nothing was deleted. Try again when it has finished.', { status: 409, kind: 'http', path: '/reset' }),
    )
    render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset my data' }))
    fireEvent.click(screen.getByRole('button', { name: 'Yes, delete it' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Spyglass is collecting or judging stories right now. Nothing was deleted.')
    expect(screen.queryByRole('button', { name: 'Go to Today' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Yes, delete it' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(screen.getByRole('button', { name: 'Reset my data' })).toBeEnabled()
    expect(api.resetSpyglass).toHaveBeenCalledTimes(1)
  })

  it('shows the sentence of a failed backup even though the service answered with a server error', async () => {
    api.resetSpyglass.mockRejectedValue(
      new ApiError('Spyglass hit an error while doing this.', { status: 500, kind: 'http', path: '/reset', detail: 'Nothing was deleted. The backup could not be made (disk full), and nothing is deleted without one.' }),
    )
    render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset everything' }))
    fireEvent.click(screen.getByRole('button', { name: 'Yes, delete it' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The backup could not be made (disk full)')
  })

  it('reports the finished reset to the page, so it can load its settings and engines again', async () => {
    const onDone = vi.fn()
    render(<DangerZoneSection onDone={onDone} />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset everything' }))
    fireEvent.click(screen.getByRole('button', { name: 'Yes, delete it' }))
    await screen.findByRole('button', { name: 'Go to Today' })
    expect(onDone).toHaveBeenCalledWith('everything')
  })

  it('uses no class name that starts with "mk-"', async () => {
    const { container } = render(<DangerZoneSection />)
    fireEvent.click(screen.getByRole('button', { name: 'Reset my data' }))
    expect(container.querySelectorAll('[class*="mk-"]').length).toBe(0)
  })
})
