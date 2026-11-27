// Tests for the Following page: the heading line, one box per area with its details and sources, the
// boxes for general outlets, sources not yet assigned, what the reader sends in and the earlier way, the
// actions of an area and of a source, and how "Find sources" hands a request to the assistant.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import { notifyPageChanged } from '../../assistant/pageSignal'
import { getPageAgentState, resetPageAgentState } from '../../assistant/pageAgentStore'
import { resetSectionState } from '../../ui/sectionStore'
import { ToastViewport } from '../../ui'
import { clearResourceCache } from '../../hooks/useResource'
import { clearToasts, register } from '../watch/testFixtures'
import { clearLoadCache } from '../sources/useLoad'
import FollowingPage from '../FollowingPage'
import { aSource, aView } from './testKit'

const api = vi.hoisted(() => ({
  loadFollowing: vi.fn(),
  loadSources: vi.fn(),
  loadStatus: vi.fn(),
  startCollect: vi.fn(),
  addArea: vi.fn(),
  updateArea: vi.fn(),
  removeArea: vi.fn(),
  setAreaDetails: vi.fn(),
  patchSource: vi.fn(),
  testSource: vi.fn(),
  setSourceEnabled: vi.fn(),
  renameSource: vi.fn(),
  removeSource: vi.fn(),
  addSource: vi.fn(),
  addBuiltinSource: vi.fn(),
  discoverFeeds: vi.fn(),
  captureLink: vi.fn(),
}))
vi.mock('../../hooks/useResource', async (importOriginal) => {
  const original = await importOriginal<typeof import('../../hooks/useResource')>()
  return { ...original, clearResourceCache: vi.fn(original.clearResourceCache) }
})
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...api }))
// The earlier way of following is the Watch page as it was; keep this file offline.
const watchApi = vi.hoisted(() => ({ getWatch: vi.fn(), getTracks: vi.fn() }))
vi.mock('../watch/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('../watch/api')>()), ...watchApi }))

const idle = { lastCollectAt: new Date().toISOString(), nextBriefAt: new Date(Date.now() + 8 * 3600_000).toISOString(), running: false }

beforeEach(() => {
  clearLoadCache()
  clearToasts()
  resetSectionState()
  resetPageAgentState()
  vi.clearAllMocks()
  window.history.replaceState(null, '', '/#/following')
  api.loadFollowing.mockResolvedValue(aView())
  api.loadSources.mockResolvedValue({ feeds: [], collectors: [] })
  api.loadStatus.mockResolvedValue(idle)
  api.testSource.mockResolvedValue({ works: true, items: 12, newest_at: new Date().toISOString(), reason: null, suggested_kind: null })
  watchApi.getWatch.mockResolvedValue(register())
  watchApi.getTracks.mockResolvedValue([])
})

const renderPage = async () => {
  render(
    <>
      <FollowingPage />
      <ToastViewport />
    </>,
  )
  await screen.findByRole('heading', { name: 'Medical imaging and robotics' })
}

/** The box of one area, found by its heading. */
const box = (name: string) => screen.getByRole('heading', { name }).closest('section') as HTMLElement

/** Open the menu of actions with this name and choose an entry. */
function choose(menu: string, entry: string) {
  fireEvent.click(screen.getByRole('button', { name: menu }))
  fireEvent.click(screen.getByRole('menuitem', { name: entry }))
}

describe('the page', () => {
  it('has the title, the two buttons that add and one line of counts', async () => {
    await renderPage()
    expect(screen.getByRole('heading', { level: 1, name: 'Following' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add area' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add source' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Assistant for this page' })).toBeInTheDocument()
    expect(screen.getByText('2 areas · 4 sources')).toBeInTheDocument()
  })

  it('shows one box per area with its description, its details as chips and the stories of 30 days', async () => {
    await renderPage()
    const imaging = within(box('Medical imaging and robotics'))
    expect(imaging.getByText('Imaging AI and surgical robots.')).toBeInTheDocument()
    const details = imaging.getByRole('list', { name: 'Details of Medical imaging and robotics' })
    expect(within(details).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Radiology AI', 'Endoscopy'])
    expect(imaging.getByText(/15 stories in 30 days/)).toBeInTheDocument()
  })

  it('shows each source with its name, kind tag, state, sentence and the two counts, and leaves out a count the service cannot give', async () => {
    await renderPage()
    const imaging = within(box('Medical imaging and robotics'))
    const review = imaging.getByText('Clinical AI Review').closest('li') as HTMLElement
    expect(within(review).getByText('Research')).toBeInTheDocument()
    expect(within(review).getByText('Working')).toBeInTheDocument()
    expect(within(review).getByText('Newest story 3 h ago.')).toBeInTheDocument()
    expect(within(review).getByText('9 stories in 30 days · 3 reached a brief')).toBeInTheDocument()
    const dispatch = imaging.getByText('Medtech Dispatch').closest('li') as HTMLElement
    expect(within(dispatch).getByText('News')).toBeInTheDocument()
    expect(within(dispatch).getByText('6 stories in 30 days')).toBeInTheDocument()
    expect(within(review).getByRole('switch', { name: 'Clinical AI Review on or off' })).toBeChecked()
  })

  it('shows a failing source in red words with the sentence of the service, and a quiet one without alarm', async () => {
    const view = aView()
    view.areas[0].sources = [
      aSource({ id: 1, name: 'Policy Notes', areas: ['imaging'], state: 'failing', state_detail: 'The last fetch failed: the feed returned HTTP 404.' }),
      aSource({ id: 2, name: 'Old Letters', areas: ['imaging'], state: 'quiet', state_detail: 'Nothing new has come from this source in the last 14 days.' }),
    ]
    api.loadFollowing.mockResolvedValue(view)
    await renderPage()
    const failing = screen.getByText('Policy Notes').closest('li') as HTMLElement
    expect(within(failing).getByText('Failing')).toHaveClass('rs-problem')
    expect(within(failing).getByText('The last fetch failed: the feed returned HTTP 404.')).toBeInTheDocument()
    const quiet = screen.getByText('Old Letters').closest('li') as HTMLElement
    expect(within(quiet).getByText('Quiet')).not.toHaveClass('rs-problem')
    expect(within(quiet).getByText('Nothing new has come from this source in the last 14 days.')).toBeInTheDocument()
  })

  it('says nothing reads for an area with no source and offers Find sources, which opens the assistant on a new conversation', async () => {
    await renderPage()
    const agents = within(box('Building with AI agents'))
    expect(agents.getByText('Nothing reads for this area yet')).toBeInTheDocument()
    fireEvent.click(agents.getByRole('button', { name: 'Find sources' }))
    const queued = getPageAgentState().queued
    expect(queued).toMatchObject({ page: 'sources', fresh: true })
    expect(queued?.content).toContain('Building with AI agents')
    expect(getPageAgentState().open.sources).toBe(true)
  })

  it('shows General outlets, and Not yet assigned only when it holds something', async () => {
    await renderPage()
    expect(within(box('General outlets')).getByText('Hacker News')).toBeInTheDocument()
    expect(within(box('Not yet assigned')).getByText('Open Weights Weekly')).toBeInTheDocument()
    cleanup()
    api.loadFollowing.mockResolvedValue(aView({ unassigned: [] }))
    clearLoadCache()
    await renderPage()
    expect(screen.queryByRole('heading', { name: 'Not yet assigned' })).not.toBeInTheDocument()
  })

  it('shows Sent by you with what the reader sends in, closed at first', async () => {
    await renderPage()
    const sent = box('Sent by you')
    expect(within(sent).getByRole('button', { name: 'Sent by you' })).toHaveAttribute('aria-expanded', 'false')
    fireEvent.click(within(sent).getByRole('button', { name: 'Sent by you' }))
    expect(within(sent).getByText('Add a link')).toBeInTheDocument()
  })

  it('shows the earlier way, closed, only when the data folder holds watch names or subjects', async () => {
    await renderPage()
    expect(screen.queryByRole('heading', { name: 'Names and searches (the earlier way)' })).not.toBeInTheDocument()
    cleanup()
    clearLoadCache()
    api.loadFollowing.mockResolvedValue(aView({ earlier: { watch_names: 3, subjects: 1 } }))
    await renderPage()
    const earlier = box('Names and searches (the earlier way)')
    expect(within(earlier).getByRole('button', { name: /Names and searches/ })).toHaveAttribute('aria-expanded', 'false')
  })

  it('never says section or topic on the page', async () => {
    api.loadFollowing.mockResolvedValue(aView({ earlier: { watch_names: 0, subjects: 0 } }))
    await renderPage()
    fireEvent.click(screen.getByRole('button', { name: 'Add area' }))
    await screen.findByRole('dialog')
    expect(document.body.textContent).not.toMatch(/\bsections?\b|\btopics?\b/i)
  })

  it('shows what is wrong and a way to try again when the page cannot be loaded', async () => {
    api.loadFollowing.mockRejectedValue(new ApiError('Spyglass could not read the areas.', { status: 500, kind: 'http', path: '/following' }))
    render(<FollowingPage />)
    expect(await screen.findByText('Spyglass could not read the areas.')).toBeInTheDocument()
    api.loadFollowing.mockResolvedValue(aView())
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: 'Medical imaging and robotics' })).toBeInTheDocument()
  })

  it('loads the page again when its assistant changed something', async () => {
    await renderPage()
    expect(api.loadFollowing).toHaveBeenCalledTimes(1)
    act(() => notifyPageChanged('sources'))
    await waitFor(() => expect(api.loadFollowing).toHaveBeenCalledTimes(2))
  })
})

describe('the actions of an area', () => {
  it('offers edit, move up, move down and remove, and moves the first area only down', async () => {
    await renderPage()
    fireEvent.click(screen.getByRole('button', { name: 'Actions for Medical imaging and robotics' }))
    expect(screen.getAllByRole('menuitem').map((item) => item.textContent)).toEqual(['Edit…', 'Move up', 'Move down', 'Remove…'])
    expect(screen.getByRole('menuitem', { name: 'Move up' })).toHaveAttribute('aria-disabled', 'true')
    api.updateArea.mockResolvedValue({})
    fireEvent.click(screen.getByRole('menuitem', { name: 'Move down' }))
    await waitFor(() => expect(api.updateArea).toHaveBeenCalledWith('imaging', { position: 1 }))
    await waitFor(() => expect(api.loadFollowing).toHaveBeenCalledTimes(2))
  })

  it('asks before removing, names how many details and sources are affected, and removes on confirmation', async () => {
    api.removeArea.mockResolvedValue({ details_removed: 2, sources_affected: 2 })
    await renderPage()
    choose('Actions for Medical imaging and robotics', 'Remove…')
    const dialog = await screen.findByRole('dialog', { name: 'Remove Medical imaging and robotics?' })
    expect(dialog).toHaveTextContent('also removes its 2 details and takes it off 2 sources')
    expect(api.removeArea).not.toHaveBeenCalled()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Remove area' }))
    await waitFor(() => expect(api.removeArea).toHaveBeenCalledWith('imaging'))
    await waitFor(() => expect(api.loadFollowing).toHaveBeenCalledTimes(2))
  })

  it('keeps the area when the reader cancels the removal', async () => {
    await renderPage()
    choose('Actions for Medical imaging and robotics', 'Remove…')
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancel' }))
    expect(api.removeArea).not.toHaveBeenCalled()
  })
})

describe('the actions of a source', () => {
  it('offers the six actions', async () => {
    await renderPage()
    fireEvent.click(screen.getByRole('button', { name: 'Actions for Clinical AI Review' }))
    expect(screen.getAllByRole('menuitem').map((item) => item.textContent)).toEqual(['Change its areas…', 'Make it general', 'Set its kind…', 'Test now', 'Rename…', 'Remove…'])
  })

  it('switches a source off and loads the page again', async () => {
    api.setSourceEnabled.mockResolvedValue({})
    await renderPage()
    fireEvent.click(screen.getByRole('switch', { name: 'Clinical AI Review on or off' }))
    await waitFor(() => expect(api.setSourceEnabled).toHaveBeenCalledWith(1, false))
    await waitFor(() => expect(api.loadFollowing).toHaveBeenCalledTimes(2))
  })

  it('ties a source to the areas the reader ticks, or to none', async () => {
    api.patchSource.mockResolvedValue({})
    await renderPage()
    choose('Actions for Clinical AI Review', 'Change its areas…')
    const dialog = await screen.findByRole('dialog', { name: 'Areas of Clinical AI Review' })
    const imaging = within(dialog).getByRole('button', { name: 'Medical imaging and robotics' })
    expect(imaging).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Building with AI agents' }))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.patchSource).toHaveBeenCalledWith(1, { areas: ['imaging', 'agents'] }))
  })

  it('makes a source general with one choice', async () => {
    api.patchSource.mockResolvedValue({})
    await renderPage()
    choose('Actions for Clinical AI Review', 'Make it general')
    await waitFor(() => expect(api.patchSource).toHaveBeenCalledWith(1, { general: true }))
  })

  it('sets the kind of a source from the five kinds, or none', async () => {
    api.patchSource.mockResolvedValue({})
    await renderPage()
    choose('Actions for Medtech Dispatch', 'Set its kind…')
    const dialog = await screen.findByRole('dialog', { name: 'Kind of Medtech Dispatch' })
    const select = within(dialog).getByLabelText('Kind')
    expect(within(select).getAllByRole('option').map((option) => option.textContent)).toEqual(['Not set', 'Authorities', 'Organisations', 'Research', 'News', 'Voices'])
    fireEvent.change(select, { target: { value: 'voices' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.patchSource).toHaveBeenCalledWith(2, { kind: 'voices' }))
  })

  it('tests a source now and tells the reader in the row what came back', async () => {
    await renderPage()
    choose('Actions for Clinical AI Review', 'Test now')
    await waitFor(() => expect(api.testSource).toHaveBeenCalledWith(1))
    const row = screen.getByText('Clinical AI Review').closest('li') as HTMLElement
    expect(await within(row).findByText('Works: 12 items, the newest just now.')).toBeInTheDocument()
  })

  it('says why a test failed, in the words of the service, in the row', async () => {
    api.testSource.mockResolvedValue({ works: false, items: null, newest_at: null, reason: 'The feed returned HTTP 404.', suggested_kind: null })
    await renderPage()
    choose('Actions for Clinical AI Review', 'Test now')
    const row = screen.getByText('Clinical AI Review').closest('li') as HTMLElement
    expect(await within(row).findByText('Does not work: The feed returned HTTP 404.')).toBeInTheDocument()
  })

  it('renames a source, and does not offer renaming for a built-in source', async () => {
    api.renameSource.mockResolvedValue({})
    await renderPage()
    choose('Actions for Clinical AI Review', 'Rename…')
    const dialog = await screen.findByRole('dialog', { name: 'Rename Clinical AI Review' })
    fireEvent.change(within(dialog).getByLabelText('Name'), { target: { value: 'CAIR' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.renameSource).toHaveBeenCalledWith(1, 'CAIR'))
    fireEvent.click(screen.getByRole('button', { name: 'Actions for Hacker News' }))
    expect(screen.queryByRole('menuitem', { name: 'Rename…' })).not.toBeInTheDocument()
  })

  it('removes a source after a confirmation that says what happens to its stories', async () => {
    api.removeSource.mockResolvedValue({})
    await renderPage()
    choose('Actions for Clinical AI Review', 'Remove…')
    const dialog = await screen.findByRole('dialog', { name: 'Remove Clinical AI Review?' })
    expect(dialog).toHaveTextContent('every item it collected are deleted')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Remove source' }))
    await waitFor(() => expect(api.removeSource).toHaveBeenCalledWith(1))
  })

  it('says in a toast when a change did not work, and keeps the page as it was', async () => {
    api.patchSource.mockRejectedValue(new ApiError('There is no area with the key nope.', { status: 422, kind: 'http', path: '/x' }))
    await renderPage()
    choose('Actions for Clinical AI Review', 'Make it general')
    expect(await screen.findByText('There is no area with the key nope.')).toBeInTheDocument()
    expect(api.loadFollowing).toHaveBeenCalledTimes(1)
  })
})

describe('keeping the reader in place', () => {
  it('keeps the switch focused and enabled while its change is on its way, and shows the row busy', async () => {
    let finish: () => void = () => undefined
    api.setSourceEnabled.mockReturnValue(new Promise<void>((resolve) => (finish = resolve)))
    await renderPage()
    const toggle = screen.getByRole('switch', { name: 'Clinical AI Review on or off' })
    toggle.focus()
    fireEvent.click(toggle)
    await waitFor(() => expect(toggle.closest('li')).toHaveAttribute('aria-busy', 'true'))
    expect(toggle).toBeEnabled()
    expect(toggle).toHaveFocus()
    // A second press while the first change is on its way is not sent again.
    fireEvent.click(toggle)
    expect(api.setSourceEnabled).toHaveBeenCalledTimes(1)
    finish()
    await waitFor(() => expect(toggle.closest('li')).not.toHaveAttribute('aria-busy'))
    expect(toggle).toHaveFocus()
  })

  it('marks only the row that is changing, so two quick changes do not cross', async () => {
    const finishers: Record<number, () => void> = {}
    api.setSourceEnabled.mockImplementation((id: number) => new Promise<void>((resolve) => (finishers[id] = resolve)))
    await renderPage()
    const first = screen.getByRole('switch', { name: 'Clinical AI Review on or off' }).closest('li') as HTMLElement
    const second = screen.getByRole('switch', { name: 'Medtech Dispatch on or off' }).closest('li') as HTMLElement
    fireEvent.click(screen.getByRole('switch', { name: 'Clinical AI Review on or off' }))
    fireEvent.click(screen.getByRole('switch', { name: 'Medtech Dispatch on or off' }))
    await waitFor(() => expect(first).toHaveAttribute('aria-busy', 'true'))
    expect(second).toHaveAttribute('aria-busy', 'true')
    finishers[1]()
    await waitFor(() => expect(first).not.toHaveAttribute('aria-busy'))
    // The first answer does not clear the second row's marker.
    expect(second).toHaveAttribute('aria-busy', 'true')
    finishers[2]()
    await waitFor(() => expect(second).not.toHaveAttribute('aria-busy'))
  })

  it("moves an area by its key to the place it holds now, and keeps the focus on that area's menu button", async () => {
    api.updateArea.mockResolvedValue({})
    await renderPage()
    const moved = aView()
    moved.areas = [moved.areas[1], moved.areas[0]]
    api.loadFollowing.mockResolvedValue(moved)
    choose('Actions for Medical imaging and robotics', 'Move down')
    await waitFor(() => expect(api.updateArea).toHaveBeenCalledWith('imaging', { position: 1 }))
    await waitFor(() => expect(screen.getAllByRole('heading', { level: 2 })[0]).toHaveTextContent('Building with AI agents'))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Actions for Medical imaging and robotics' })).toHaveFocus())
    expect(screen.getByRole('status', { name: 'Changes' })).toHaveTextContent('Moved Medical imaging and robotics to place 2 of 2.')
    // The list is now the other way round: moving the same area up uses its new place.
    choose('Actions for Medical imaging and robotics', 'Move up')
    await waitFor(() => expect(api.updateArea).toHaveBeenLastCalledWith('imaging', { position: 0 }))
  })

  it('sends one move at a time, because a place depends on the order the page shows', async () => {
    let finish: () => void = () => undefined
    api.updateArea.mockReturnValue(new Promise<void>((resolve) => (finish = resolve)))
    await renderPage()
    choose('Actions for Medical imaging and robotics', 'Move down')
    await waitFor(() => expect(api.updateArea).toHaveBeenCalledTimes(1))
    choose('Actions for Building with AI agents', 'Move up')
    expect(api.updateArea).toHaveBeenCalledTimes(1)
    finish()
  })

  it('returns focus to the menu button of the area or source whose dialog is closed', async () => {
    await renderPage()
    choose('Actions for Medical imaging and robotics', 'Edit…')
    await screen.findByRole('dialog', { name: 'Edit Medical imaging and robotics' })
    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Actions for Medical imaging and robotics' })).toHaveFocus())
    choose('Actions for Clinical AI Review', 'Rename…')
    await screen.findByRole('dialog', { name: 'Rename Clinical AI Review' })
    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Actions for Clinical AI Review' })).toHaveFocus())
  })

  it('returns focus to the page heading when the source it was opened for has left the page', async () => {
    api.removeSource.mockResolvedValue({})
    await renderPage()
    const without = aView()
    without.areas[0].sources = without.areas[0].sources.filter((source) => source.id !== 1)
    api.loadFollowing.mockResolvedValue(without)
    choose('Actions for Clinical AI Review', 'Remove…')
    const dialog = await screen.findByRole('dialog', { name: 'Remove Clinical AI Review?' })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Remove source' }))
    await waitFor(() => expect(screen.queryByText('Clinical AI Review')).toBeNull())
    await waitFor(() => expect(screen.getByRole('heading', { level: 1, name: 'Following' })).toHaveFocus())
  })

  it('holds the page behind a dialog inert, and the dialog traps Tab', async () => {
    await renderPage()
    choose('Actions for Medical imaging and robotics', 'Edit…')
    const dialog = await screen.findByRole('dialog', { name: 'Edit Medical imaging and robotics' })
    expect(screen.getByRole('heading', { level: 1, name: 'Following' }).closest('[inert]')).not.toBeNull()
    const stops = Array.from(dialog.querySelectorAll<HTMLElement>('input, textarea, button')).filter((node) => !node.hasAttribute('disabled'))
    const last = stops[stops.length - 1]
    last.focus()
    fireEvent.keyDown(last, { key: 'Tab' })
    expect(document.activeElement).toBe(stops[0])
  })

  it('loads the profile the other pages read again, along with the page, after the assistant changed something', async () => {
    await renderPage()
    const before = api.loadFollowing.mock.calls.length
    vi.mocked(clearResourceCache).mockClear()
    act(() => notifyPageChanged('sources'))
    await waitFor(() => expect(api.loadFollowing.mock.calls.length).toBeGreaterThan(before))
    expect(clearResourceCache).toHaveBeenCalledWith('profile')
  })
})

describe('what a kind means', () => {
  it('shows the meaning of each kind as text in the kind chooser, not only as a tip', async () => {
    await renderPage()
    choose('Actions for Medtech Dispatch', 'Set its kind…')
    const dialog = await screen.findByRole('dialog', { name: 'Kind of Medtech Dispatch' })
    for (const meaning of ['Bodies that make or enforce rules', 'Companies and other bodies speaking about themselves', 'Journals, studies and reports', 'Journalists and the trade press', 'Experts, practitioners and communities']) {
      expect(within(dialog).getByText(meaning)).toBeVisible()
    }
  })

  it('says in the remove confirmation that a source listed under two areas goes from both', async () => {
    const view = aView()
    const shared = aSource({ id: 1, name: 'Clinical AI Review', areas: ['imaging', 'agents'] })
    view.areas[0].sources = [shared]
    view.areas[1].sources = [shared]
    api.loadFollowing.mockResolvedValue(view)
    await renderPage()
    fireEvent.click(screen.getAllByRole('button', { name: 'Actions for Clinical AI Review' })[0])
    fireEvent.click(screen.getByRole('menuitem', { name: 'Remove…' }))
    expect(await screen.findByRole('dialog', { name: 'Remove Clinical AI Review?' })).toHaveTextContent('It is listed under 2 areas and goes from both')
  })
})
