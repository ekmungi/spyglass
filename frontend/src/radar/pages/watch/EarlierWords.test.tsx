// The earlier way (the Watch content inside the Following page's closed box) is shown with the words of
// the present model: the reader sees "area" and "detail" there, never "section" or "topic". This file
// opens the box, and the dialogs it holds, and checks everything the reader can read.
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { resetPageAgentState } from '../../assistant/pageAgentStore'
import { resetSectionState } from '../../ui/sectionStore'
import { ToastViewport } from '../../ui'
import FollowingPage from '../FollowingPage'
import { clearLoadCache } from '../sources/useLoad'
import { aView } from '../following/testKit'
import type { Track } from '../../api/trackTypes'
import { clearToasts, register, serveProfile } from './testFixtures'

const followingApi = vi.hoisted(() => ({
  loadFollowing: vi.fn(),
  loadSources: vi.fn(),
  loadStatus: vi.fn(),
}))
vi.mock('../following/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('../following/api')>()), ...followingApi }))
const watchApi = vi.hoisted(() => ({
  getWatch: vi.fn(),
  getTracks: vi.fn(),
  discoverTopic: vi.fn(),
  addEntry: vi.fn(),
  createTrack: vi.fn(),
  patchTrack: vi.fn(),
  deleteTrack: vi.fn(),
}))
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...watchApi }))

const TRACK: Track = {
  id: 7,
  label: 'Polyp detection',
  query: 'polyp detection',
  section: 'health',
  section_label: 'Health',
  kind: 'topic',
  status: 'active',
  created_at: '2026-11-01T08:00:00Z',
  last_new_at: null,
  count: 3,
} as unknown as Track

/** Every word the reader can read in the document: the text, and the labels, titles and placeholders. */
function readerWords(): string {
  const attributes = Array.from(document.querySelectorAll('[aria-label],[title],[placeholder],[alt]')).flatMap((node) =>
    ['aria-label', 'title', 'placeholder', 'alt'].map((name) => node.getAttribute(name) ?? ''),
  )
  return [document.body.textContent ?? '', ...attributes].join('\n')
}

const OLD_WORDS = /\bsections?\b|\btopics?\b/i

beforeEach(() => {
  clearLoadCache()
  clearToasts()
  resetSectionState()
  resetPageAgentState()
  vi.clearAllMocks()
  serveProfile()
  window.history.replaceState(null, '', '/#/following')
  followingApi.loadFollowing.mockResolvedValue(aView({ earlier: { watch_names: 3, subjects: 1 } }))
  followingApi.loadSources.mockResolvedValue({ feeds: [], collectors: [] })
  followingApi.loadStatus.mockResolvedValue({ lastCollectAt: new Date().toISOString(), nextBriefAt: new Date().toISOString(), running: false })
  watchApi.getWatch.mockResolvedValue(register())
  watchApi.getTracks.mockResolvedValue([TRACK])
})

async function openEarlierBox() {
  render(
    <>
      <FollowingPage />
      <ToastViewport />
    </>,
  )
  const heading = await screen.findByRole('heading', { name: 'Names and searches (the earlier way)' })
  fireEvent.click(within(heading.closest('section') as HTMLElement).getByRole('button', { name: /Names and searches/ }))
  await screen.findByText('Subjects you follow')
}

describe('the earlier way, opened', () => {
  it('shows no section or topic anywhere in the box', async () => {
    await openEarlierBox()
    expect(readerWords()).not.toMatch(OLD_WORDS)
  })

  it('counts the names and the searches of the box in singular and plural', async () => {
    followingApi.loadFollowing.mockResolvedValue(aView({ earlier: { watch_names: 1, subjects: 1 } }))
    await openEarlierBox()
    expect(screen.getByText('1 name · 1 search')).toBeInTheDocument()
    cleanup()
    clearLoadCache()
    followingApi.loadFollowing.mockResolvedValue(aView({ earlier: { watch_names: 3, subjects: 2 } }))
    await openEarlierBox()
    expect(screen.getByText('3 names · 2 searches')).toBeInTheDocument()
  })

  it('shows the suggestions with their note in the words of areas', async () => {
    await openEarlierBox()
    expect(readerWords()).toMatch(/up to 5 per area/)
  })

  it('shows no section or topic in the dialog that changes a followed subject, and calls its choice Area', async () => {
    await openEarlierBox()
    fireEvent.click(screen.getByRole('button', { name: /Subjects you follow/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Actions for Polyp detection' }))
    fireEvent.click(screen.getByRole('menuitem', { name: 'Edit' }))
    const edit = screen.getByRole('dialog')
    expect(await within(edit).findByLabelText('Area')).toBeInTheDocument()
    expect(readerWords()).not.toMatch(OLD_WORDS)
  })

  it('says an area is added on the Following page when the profile holds none', async () => {
    serveProfile([])
    watchApi.getTracks.mockResolvedValue([])
    render(
      <>
        <FollowingPage />
        <ToastViewport />
      </>,
    )
    const heading = await screen.findByRole('heading', { name: 'Names and searches (the earlier way)' })
    fireEvent.click(within(heading.closest('section') as HTMLElement).getByRole('button', { name: /Names and searches/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Follow a subject' }))
    expect(await screen.findByText(/An area is added on the Following page/)).toBeInTheDocument()
    expect(readerWords()).not.toMatch(OLD_WORDS)
  })
})
