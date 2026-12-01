// Tests for the two parts the Following page takes over unchanged from the Sources page: the line that
// collects now (and what it says when a run is already going, refused or switched off), and the box "Sent
// by you" with the ways a link gets in. The areas and their sources are tested in FollowingPage.test.tsx.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import { resetSectionState } from '../../ui/sectionStore'
import FollowingPage from '../FollowingPage'
import type { CollectorRow, StatusView } from '../sources/api'
import { timing } from '../sources/timing'
import { clearLoadCache } from '../sources/useLoad'
import { register } from '../watch/testFixtures'
import { aView } from './testKit'

const sourcesApi = vi.hoisted(() => ({ loadSources: vi.fn(), loadStatus: vi.fn(), startCollect: vi.fn(), captureLink: vi.fn() }))
vi.mock('../sources/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('../sources/api')>()), ...sourcesApi }))
const followingApi = vi.hoisted(() => ({ loadFollowing: vi.fn() }))
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...followingApi }))
// The earlier way shows the Watch page as it was; keep this file offline.
const watchApi = vi.hoisted(() => ({ getWatch: vi.fn(), getTracks: vi.fn() }))
vi.mock('../watch/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('../watch/api')>()), ...watchApi }))

const recent = new Date(Date.now() - 3600_000).toISOString()
const idle: StatusView = { lastCollectAt: recent, nextBriefAt: new Date(Date.now() + 8 * 3600_000).toISOString(), running: false }

function collector(over: Partial<CollectorRow> & { key: string; label: string }): CollectorRow {
  return { status: 'ok', detail: null, lastRun: recent, newItems: 3, enabled: null, ...over }
}

const collectors = (): CollectorRow[] => [
  collector({ key: 'news', label: 'News search', newItems: 11 }),
  collector({ key: 'gmail', label: 'Email', status: 'ok' }),
  collector({ key: 'slack', label: 'Slack links', status: 'skipped', detail: 'not configured: no token' }),
  collector({ key: 'raindrop', label: 'Raindrop bookmarks', status: 'never', lastRun: null, newItems: null }),
]

beforeEach(() => {
  clearLoadCache()
  resetSectionState()
  vi.clearAllMocks()
  window.history.replaceState(null, '', '/#/following')
  timing.pollMs = 20
  followingApi.loadFollowing.mockResolvedValue(aView())
  sourcesApi.loadSources.mockResolvedValue({ feeds: [], collectors: collectors() })
  sourcesApi.loadStatus.mockResolvedValue(idle)
  watchApi.getWatch.mockResolvedValue(register())
  watchApi.getTracks.mockResolvedValue([])
})

describe('Collect now on the Following page', () => {
  it('collects now, waits for the run to end, then loads the page again', async () => {
    sourcesApi.startCollect.mockResolvedValue({ background: true, found: null })
    sourcesApi.loadStatus.mockResolvedValueOnce(idle).mockResolvedValueOnce({ ...idle, running: true }).mockResolvedValue(idle)
    render(<FollowingPage />)
    await screen.findByText(/Last collected/)
    fireEvent.click(screen.getByRole('button', { name: 'Collect now' }))
    expect(await screen.findByRole('button', { name: 'Collecting…' })).toBeDisabled()
    expect(screen.getByText(/Collecting now/)).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Collect now' })).toBeEnabled()
    // The page reads its list again in an effect that runs after the button has changed back, so wait for it.
    await waitFor(() => expect(followingApi.loadFollowing.mock.calls.length).toBeGreaterThanOrEqual(2))
  })

  it('says automatic collection is switched off when the service answers 503, without a retry', async () => {
    sourcesApi.startCollect.mockRejectedValue(new ApiError('Spyglass or a service it relies on is not responding. Try again shortly.', { status: 503, kind: 'http', path: '/collect', detail: 'the scheduler is not running' }))
    render(<FollowingPage />)
    await screen.findByText(/Last collected/)
    fireEvent.click(screen.getByRole('button', { name: 'Collect now' }))
    expect(await screen.findByText('Automatic collection is switched off in this copy of Spyglass.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Collect now' })).toBeDisabled()
  })

  it('says a collection is already running when the service answers 409', async () => {
    sourcesApi.startCollect.mockRejectedValue(new ApiError('This is already in progress. Try again in a moment.', { status: 409, kind: 'http', path: '/collect' }))
    sourcesApi.loadStatus.mockResolvedValueOnce(idle).mockResolvedValue({ ...idle, running: true })
    render(<FollowingPage />)
    await screen.findByText(/Last collected/)
    fireEvent.click(screen.getByRole('button', { name: 'Collect now' }))
    expect(await screen.findByRole('button', { name: 'Collecting…' })).toBeDisabled()
    // A bounded wait, never an empty act(): the status keeps saying "running" and is read every 20 ms, so act()
    // keeps flushing the new reads and returns only when it happens to find a gap, which under load can take longer
    // than the test's time limit.
    expect(await screen.findByText(/Collecting now/)).toBeInTheDocument()
  })

  it('shows the reason when Collect now is refused because set-up is not finished', async () => {
    const reason = 'Spyglass is not set up yet. Still missing: the AI engine and your profile.'
    sourcesApi.startCollect.mockRejectedValue(new ApiError(reason, { status: 409, kind: 'http', path: '/collect', detail: reason }))
    render(<FollowingPage />)
    await screen.findByText(/Last collected/)
    fireEvent.click(screen.getByRole('button', { name: 'Collect now' }))
    expect(await screen.findByText(reason)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Collect now' })).toBeEnabled()
  })
})

describe('Sent by you', () => {
  const open = async () => {
    render(<FollowingPage />)
    const row = await screen.findByRole('button', { name: 'Sent by you' })
    fireEvent.click(row)
    return screen.getByRole('region', { name: 'Sent by you' })
  }

  it('says whether a channel is set up on the closed row, and is closed at first', async () => {
    render(<FollowingPage />)
    const row = await screen.findByRole('button', { name: 'Sent by you' })
    expect(row).toHaveAttribute('aria-expanded', 'false')
    expect(row).toHaveAccessibleDescription('Set up')
  })

  it('gives each channel its name and state, and keeps the explanation behind Details', async () => {
    const box = await open()
    expect(within(box).getByText('Not set up')).toBeInTheDocument()
    expect(within(box).getByText('Configured')).toBeInTheDocument()
    expect(within(box).getByText('Waiting for its first run')).toBeInTheDocument()
    expect(within(box).queryByText(/Slack needs a bot token/)).not.toBeInTheDocument()
    fireEvent.click(within(box).getAllByRole('button', { name: 'Details' })[0])
    expect(within(box).getByText(/Post a link in your Spyglass channel/)).toBeInTheDocument()
    expect(within(box).getByRole('link', { name: 'set up Slack channel' })).toHaveAttribute('href', '#/settings?section=plugin-slack')
  })

  it('sends a link in from the Add a link box', async () => {
    sourcesApi.captureLink.mockResolvedValue({ id: 1 })
    await open()
    fireEvent.change(await screen.findByLabelText('Add a link'), { target: { value: 'https://example.org/story' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add link' }))
    await waitFor(() => expect(sourcesApi.captureLink).toHaveBeenCalledWith({ url: 'https://example.org/story' }))
  })

  it('stays open while a link is typed and not yet sent, so the text is never hidden', async () => {
    const box = await open()
    const field = within(box).getByLabelText('Add a link')
    fireEvent.change(field, { target: { value: 'https://example.org/story' } })
    const row = screen.getByRole('button', { name: 'Sent by you' })
    fireEvent.click(row)
    expect(row).toHaveAttribute('aria-expanded', 'true')
    expect(field).toBeVisible()
  })
})

describe('the page when it cannot be read', () => {
  it('shows the failure and a retry when the sources cannot be loaded', async () => {
    followingApi.loadFollowing.mockRejectedValueOnce(new ApiError('Spyglass is not reachable. Check that the service is running, then try again.', { status: 0, kind: 'network', path: '/following' }))
    render(<FollowingPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Spyglass is not reachable')
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: 'Medical imaging and robotics' })).toBeInTheDocument()
  })
})
