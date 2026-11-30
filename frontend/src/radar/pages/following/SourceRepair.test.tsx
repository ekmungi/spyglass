// Tests for repairing a failing source from its opened row: the real address in an editable field,
// "Test and save", "Try fixes" and "Ask the assistant" while it fails, a fix's offer, the warning before a
// built-in's address changes, Hacker News's search words, and the start-up refusal.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import { SourceRow } from './SourceRow'
import { aSource } from './testKit'
import type { FollowingSource } from './types'
import type { TestNote } from './useFollowingChanges'

const api = vi.hoisted(() => ({
  changeAddress: vi.fn(),
  followAsPage: vi.fn(),
  storiesTotal: vi.fn(),
  patchSource: vi.fn(),
  renameSource: vi.fn(),
}))
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...api }))
const agent = vi.hoisted(() => ({ openPageAgentWith: vi.fn() }))
vi.mock('../../assistant/pageAgentStore', async (importOriginal) => ({ ...(await importOriginal<typeof import('../../assistant/pageAgentStore')>()), ...agent }))

const PAPERS = 'https://huggingface.co/api/daily_papers'
const NOT_READ = 'Nothing was saved, because the new address could not be read: the site did not answer.'
const STARTING = 'Spyglass is still starting. Try again in a moment.'

beforeEach(() => {
  vi.clearAllMocks()
  api.changeAddress.mockResolvedValue(aSource({ id: 5, name: 'Journal' }))
  api.storiesTotal.mockResolvedValue(446)
  api.patchSource.mockResolvedValue(aSource({ id: 5, name: 'Journal' }))
})
afterEach(cleanup)

/** Render one row and open it; returns the row's callbacks. */
function openRow(source: FollowingSource, note?: TestNote) {
  const onAction = vi.fn()
  const onChanged = vi.fn()
  render(
    <ul>
      <SourceRow source={source} areas={[]} busy={false} note={note} onToggle={vi.fn()} onAction={onAction} onChanged={onChanged} />
    </ul>,
  )
  fireEvent.click(screen.getByRole('button', { name: `Details of ${source.name}` }))
  return { onAction, onChanged }
}

const failing = (over: Partial<FollowingSource> = {}) =>
  aSource({ id: 5, name: 'Journal', state: 'failing', state_detail: 'The feed could not be read: the site did not answer.', reason: 'no_answer', ...over })

const addressBox = () => screen.getByRole('textbox', { name: 'Address' }) as HTMLInputElement

describe('the address of a source', () => {
  it('shows the real address and never spyglass-builtin:', () => {
    openRow(aSource({ id: 2, name: 'Community papers (Hugging Face)', builtin: 'community_papers', address: PAPERS }))
    expect(addressBox().value).toBe(PAPERS)
    expect(screen.getByText('Built-in')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open the address in the browser' })).toHaveAttribute('href', PAPERS)
    expect(document.body.textContent).not.toContain('spyglass-builtin:')
    cleanup()
    openRow(aSource({ id: 3, name: 'Old label', builtin: 'hacker_news', address: 'spyglass-builtin:hacker_news' }))
    expect(addressBox().value).toBe('')
    expect(document.body.textContent).not.toContain('spyglass-builtin:')
  })

  it('test and save keeps the typed address when the read fails', async () => {
    api.changeAddress.mockRejectedValue(new ApiError(NOT_READ, { status: 422, kind: 'http', path: '/x' }))
    openRow(aSource({ id: 5, name: 'Journal' }))
    fireEvent.change(addressBox(), { target: { value: 'https://journal.example/rss/' } })
    fireEvent.click(screen.getByRole('button', { name: 'Test and save' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(NOT_READ)
    expect(api.changeAddress).toHaveBeenCalledWith(5, 'https://journal.example/rss/')
    expect(addressBox().value).toBe('https://journal.example/rss/')
    expect(screen.getByRole('button', { name: 'Try fixes' })).toBeInTheDocument()
  })

  it('start-up refusal shows the sentence and keeps the address', async () => {
    api.changeAddress.mockRejectedValue(new ApiError(STARTING, { status: 503, kind: 'http', path: '/x' }))
    openRow(aSource({ id: 5, name: 'Journal' }))
    fireEvent.change(addressBox(), { target: { value: 'https://journal.example/rss/' } })
    fireEvent.click(screen.getByRole('button', { name: 'Test and save' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(STARTING)
    expect(addressBox().value).toBe('https://journal.example/rss/')
  })

  it('saves a new address that reads and closes the row', async () => {
    const { onChanged } = openRow(aSource({ id: 5, name: 'Journal' }))
    fireEvent.change(addressBox(), { target: { value: 'https://journal.example/rss/' } })
    fireEvent.click(screen.getByRole('button', { name: 'Test and save' }))
    await waitFor(() => expect(onChanged).toHaveBeenCalled())
  })
})

describe('repairing a failing source', () => {
  it('try fixes appears only when failing', () => {
    openRow(aSource({ id: 5, name: 'Journal' }))
    expect(screen.queryByRole('button', { name: 'Try fixes' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Ask the assistant' })).not.toBeInTheDocument()
    cleanup()
    const { onAction } = openRow(failing())
    fireEvent.click(screen.getByRole('button', { name: 'Try fixes' }))
    expect(onAction).toHaveBeenCalledWith('fix', expect.objectContaining({ id: 5 }))
  })

  it('use this address saves through changeAddress', async () => {
    const note: TestNote = { text: 'Spyglass found a feed.', ok: false, testing: false, fix: { fixed: false, tried: ['find_feed'], offer: { kind: 'address', address: 'https://journal.example/rss/', items: 9, newest_at: null, in_place: false }, reason_code: 'not_found', message: 'Spyglass found a feed.' } }
    const { onChanged } = openRow(failing({ reason: 'not_found' }), note)
    expect(screen.getByText(/journal\.example\/rss\//)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Use this address' }))
    await waitFor(() => expect(api.changeAddress).toHaveBeenCalledWith(5, 'https://journal.example/rss/'))
    await waitFor(() => expect(onChanged).toHaveBeenCalled())
  })

  it('follow as a page source adds the page through followAsPage', async () => {
    api.followAsPage.mockResolvedValue({ source: aSource({ id: 9, name: 'Journal', page: true }), old: failing({ enabled: false }) })
    const note: TestNote = { text: 'No feed was found.', ok: false, testing: false, fix: { fixed: false, tried: ['find_feed', 'page_offer'], offer: { kind: 'page_source', address: 'https://journal.example/news/', items: 12, newest_at: null, in_place: false }, reason_code: 'not_a_feed', message: 'No feed was found.' } }
    const { onChanged } = openRow(failing({ reason: 'not_a_feed' }), note)
    fireEvent.click(screen.getByRole('button', { name: 'Follow as a page source' }))
    await waitFor(() => expect(api.followAsPage).toHaveBeenCalledWith(5, 'https://journal.example/news/'))
    await waitFor(() => expect(onChanged).toHaveBeenCalled())
  })

  it("warns that the row itself changes when the page is at the feed's own address", async () => {
    api.followAsPage.mockResolvedValue({ source: failing({ page: true }), old: failing({ page: true }) })
    const note: TestNote = { text: 'No feed was found.', ok: false, testing: false, fix: { fixed: false, tried: ['find_feed', 'page_offer'], offer: { kind: 'page_source', address: 'https://example.org/5/feed', items: 12, newest_at: null, in_place: true }, reason_code: 'not_a_feed', message: 'No feed was found.' } }
    const { onChanged } = openRow(failing({ reason: 'not_a_feed' }), note)
    expect(screen.getByText(/changes this row itself into a page source/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Follow as a page source' }))
    await waitFor(() => expect(api.followAsPage).toHaveBeenCalledWith(5, 'https://example.org/5/feed'))
    await waitFor(() => expect(onChanged).toHaveBeenCalled())
  })

  it('ask the assistant sends number and reason only', () => {
    openRow(failing({ name: 'Secret Name From Outside' }))
    fireEvent.click(screen.getByRole('button', { name: 'Ask the assistant' }))
    expect(agent.openPageAgentWith).toHaveBeenCalledTimes(1)
    const [page, message, options] = agent.openPageAgentWith.mock.calls[0]
    expect(page).toBe('sources')
    expect(options).toEqual({ fresh: true })
    expect(message).toContain('Source 5')
    expect(message).toContain('the site did not answer')
    expect(message).not.toContain('Secret Name')
  })
})

describe('a built-in source', () => {
  it('built-in edit shows the warning with the count', async () => {
    openRow(aSource({ id: 2, name: 'Community papers (Hugging Face)', builtin: 'community_papers', address: PAPERS }))
    expect(screen.queryByText(/turns this into an ordinary/)).not.toBeInTheDocument()
    fireEvent.change(addressBox(), { target: { value: 'https://papers.example/daily.xml' } })
    const warning = await screen.findByText(/446 stories/)
    expect(warning).toHaveTextContent('Saving a new address turns this into an ordinary feed or page source.')
    expect(warning).toHaveTextContent('You can add Community papers (Hugging Face) back from Add source.')
    expect(api.storiesTotal).toHaveBeenCalledWith(2)
  })

  it('saves Hacker News search words without changing its address', async () => {
    openRow(aSource({ id: 3, name: 'Hacker News', builtin: 'hacker_news', address: 'https://hn.algolia.com/api/v1/search', search_words: '' }))
    fireEvent.change(screen.getByRole('textbox', { name: 'Search words' }), { target: { value: 'medical imaging' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.patchSource).toHaveBeenCalledWith(3, { search_words: 'medical imaging' }))
    expect(api.changeAddress).not.toHaveBeenCalled()
  })
})
