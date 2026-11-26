// Tests for the Sources page: its three tabs (Feeds, Watch, From you) and how the chosen tab lives in the
// address, wording, the feed switch, removal, adding a feed, a page or a built-in source, Collect now
// (including "already running"), and the error state.
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import { ToastViewport } from '../../ui'
import SourcesPage from '../SourcesPage'
import type { CollectorRow, FeedRow, SourcesView, StatusView } from './api'
import { currentRoute } from '../../router'
import { clearToasts, register, serveProfile } from '../watch/testFixtures'
import { timing } from './timing'
import { clearLoadCache } from './useLoad'

const api = vi.hoisted(() => ({
  loadSources: vi.fn(),
  loadStatus: vi.fn(),
  startCollect: vi.fn(),
  addFeed: vi.fn(),
  discoverFeeds: vi.fn(),
  setFeedEnabled: vi.fn(),
  removeFeed: vi.fn(),
  captureLink: vi.fn(),
  addBuiltinFeed: vi.fn(),
}))
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...api }))
// The Watch tab loads the watch list and the followed subjects; keep this file offline.
const watchApi = vi.hoisted(() => ({ getWatch: vi.fn(), getTracks: vi.fn() }))
vi.mock('../watch/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('../watch/api')>()), ...watchApi }))

const recent = new Date(Date.now() - 3600_000).toISOString()

function feed(over: Partial<FeedRow> & { id: number; name: string }): FeedRow {
  return { url: `https://example.org/${over.id}/feed`, kind: 'rss', enabled: true, lastFetchAt: recent, status: 'ok', error: null, items: 4, ...over }
}

function collector(over: Partial<CollectorRow> & { key: string; label: string }): CollectorRow {
  return { status: 'ok', detail: null, lastRun: recent, newItems: 3, enabled: null, ...over }
}

function view(): SourcesView {
  return {
    feeds: [
      feed({ id: 1, name: 'Signal Ledger' }),
      feed({ id: 2, name: 'Policy Notes', status: 'error', error: 'HTTPError: 404 Client Error: Not Found for url' }),
    ],
    collectors: [
      collector({ key: 'news', label: 'News search', newItems: 11 }),
      collector({ key: 'gmail', label: 'Email', status: 'ok' }),
      collector({ key: 'slack', label: 'Slack links', status: 'skipped', detail: 'not configured: no token' }),
      collector({ key: 'raindrop', label: 'Raindrop bookmarks', status: 'never', lastRun: null, newItems: null }),
    ],
  }
}

const idle: StatusView = { lastCollectAt: recent, nextBriefAt: new Date(Date.now() + 8 * 3600_000).toISOString(), running: false }

beforeEach(() => {
  clearLoadCache()
  clearToasts()
  serveProfile()
  window.history.replaceState(null, '', '/#/sources')
  vi.clearAllMocks()
  watchApi.getWatch.mockResolvedValue(register())
  watchApi.getTracks.mockResolvedValue([])
  timing.pollMs = 20
  api.loadSources.mockResolvedValue(view())
  api.loadStatus.mockResolvedValue(idle)
  api.setFeedEnabled.mockResolvedValue({})
  api.removeFeed.mockResolvedValue({})
})

/** Open a tab of the strip by the start of its name (a count or an alert may follow the label). */
const openTab = async (name: string) => fireEvent.click(await screen.findByRole('tab', { name: new RegExp(`^${name}`) }))

describe('SourcesPage', () => {
  it('shows the collecting line above one strip of exactly three tabs, and one group at a time', async () => {
    render(<SourcesPage />)
    const line = await screen.findByText(/Last collected/)
    expect(line).toHaveTextContent(/Next brief/)
    const strip = await screen.findByRole('tablist', { name: 'Sources' })
    expect(line.compareDocumentPosition(strip) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(within(strip).getAllByRole('tab').map((entry) => entry.textContent)).toEqual(['Feeds', 'Watch', 'From you'])
    // With no tab in the address the page opens on Feeds.
    expect(screen.getByRole('tab', { name: /^Feeds/ })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('heading', { name: 'Feeds' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'From you' })).not.toBeInTheDocument()
    await openTab('From you')
    expect(screen.getByRole('heading', { name: 'From you' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Feeds' })).not.toBeInTheDocument()
  })

  it('has no tab for the automatic searches or the FDA decisions, and no word FDA anywhere on the page', async () => {
    render(<SourcesPage />)
    await screen.findByRole('tab', { name: /^Feeds/ })
    expect(screen.queryByRole('tab', { name: /^Searches/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: /FDA/ })).not.toBeInTheDocument()
    expect(document.body.textContent).not.toMatch(/FDA/i)
    await openTab('Feeds')
    expect(document.body.textContent).not.toMatch(/FDA/i)
    // The sample data of the sample mode names no FDA search either; a watched name is not that.
    await openTab('Watch')
    await screen.findByText('Subjects you follow: none yet.')
  })

  it('keeps the chosen tab in the address, so a reload opens on it', async () => {
    const first = render(<SourcesPage />)
    await openTab('From you')
    expect(currentRoute()).toEqual({ name: 'sources', tab: 'from-you' })
    expect(window.location.hash).toBe('#/sources?tab=from-you')
    await openTab('Feeds')
    expect(window.location.hash).toBe('#/sources')
    first.unmount()
    // A reload is a fresh mount at the stored address.
    window.history.replaceState(null, '', '/#/sources?tab=from-you')
    render(<SourcesPage />)
    expect(await screen.findByRole('tab', { name: /^From you/ })).toHaveAttribute('aria-selected', 'true')
    expect(await screen.findByRole('heading', { name: 'From you' })).toBeInTheDocument()
  })

  it('changes a tab without adding a history entry for each tab', async () => {
    render(<SourcesPage />)
    const before = window.history.length
    await openTab('Feeds')
    await openTab('Watch')
    expect(window.history.length).toBe(before)
  })

  it('shows the present Watch page content in the Watch tab, with its own words for what is followed', async () => {
    render(
      <>
        <SourcesPage />
        <ToastViewport />
      </>,
    )
    await openTab('Watch')
    expect(window.location.hash).toBe('#/sources?tab=watch')
    expect(await screen.findByRole('heading', { name: 'Watch' })).toBeInTheDocument()
    expect(screen.getByText(/Spyglass searches the news for each of these once a day/)).toBeInTheDocument()
    expect(await screen.findByRole('group', { name: 'Imaging AI' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Review with AI' })).toBeInTheDocument()
    expect(await screen.findByText('Subjects you follow: none yet.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Add' }))
    expect(within(screen.getByRole('dialog')).getByRole('button', { name: /Follow a subject/ })).toBeInTheDocument()
    expect(within(screen.getByRole('dialog')).getByRole('button', { name: /Find who matters for a subject/ })).toBeInTheDocument()
    expect(document.body.textContent).not.toMatch(/topic/i)
  })

  it('opens on the Watch tab for the old Watch address, with or without parameters', async () => {
    window.history.replaceState(null, '', '/#/watch?add=follow')
    render(<SourcesPage />)
    expect(await screen.findByRole('tab', { name: /^Watch/ })).toHaveAttribute('aria-selected', 'true')
    expect(await screen.findByRole('group', { name: 'Imaging AI' })).toBeInTheDocument()
    expect(currentRoute()).toEqual({ name: 'sources', tab: 'watch', params: { add: 'follow' } })
  })

  it('does not load the watch list until the Watch tab is opened', async () => {
    render(<SourcesPage />)
    await screen.findByRole('tab', { name: /^Feeds/ })
    expect(watchApi.getWatch).not.toHaveBeenCalled()
    await openTab('Watch')
    await waitFor(() => expect(watchApi.getWatch).toHaveBeenCalled())
  })

  it('gives each source its name and state, and keeps the explanation behind Details', async () => {
    render(<SourcesPage />)
    await openTab('From you')
    const fromYou = await screen.findByRole('region', { name: 'From you' })
    expect(within(fromYou).getByText('Not set up')).toBeInTheDocument() // Slack
    expect(within(fromYou).getByText('Configured')).toBeInTheDocument() // Gmail
    expect(within(fromYou).getByText('Waiting for its first run')).toBeInTheDocument() // Raindrop
    expect(within(fromYou).queryByText(/Slack needs a bot token/)).not.toBeInTheDocument()
    expect(within(fromYou).queryByText(/Post a link in your Spyglass channel/)).not.toBeInTheDocument()
    expect(within(fromYou).queryByRole('link', { name: /^set up / })).not.toBeInTheDocument()
    expect(within(fromYou).queryByRole('button', { name: 'How to set it up' })).not.toBeInTheDocument()

    fireEvent.click(within(fromYou).getAllByRole('button', { name: 'Details' })[0])
    expect(within(fromYou).getByText(/Post a link in your Spyglass channel/)).toBeInTheDocument()
    expect(within(fromYou).getByText(/Slack needs a bot token/)).toBeInTheDocument()
    expect(within(fromYou).getByText(/Set it up once under Plugins and tools in Settings/)).toBeInTheDocument()
    expect(within(fromYou).getByRole('link', { name: 'set up Slack channel' })).toHaveAttribute('href', '#/settings?section=plugin-slack')
    expect(fromYou).not.toHaveTextContent('.env')
    fireEvent.click(within(fromYou).getByRole('button', { name: 'Hide details' }))
    expect(within(fromYou).queryByText(/Slack needs a bot token/)).not.toBeInTheDocument()
  })

  it('puts an alert on the Feeds tab and a mark on the failing feed, and none on a switched-off feed', async () => {
    api.loadSources.mockResolvedValue({
      ...view(),
      feeds: [
        feed({ id: 1, name: 'Signal Ledger' }),
        feed({ id: 2, name: 'Policy Notes', status: 'error', error: 'HTTPError: 404' }),
        feed({ id: 3, name: 'Old Blog', enabled: false, status: 'error', error: 'x' }),
      ],
    })
    render(<SourcesPage />)
    const feedsTab = await screen.findByRole('tab', { name: /^Feeds/ })
    expect(within(feedsTab).getByRole('img', { name: '1 feed is failing' })).toBeInTheDocument()
    expect(within(screen.getByRole('tab', { name: /^From you/ })).queryByRole('img')).not.toBeInTheDocument()
    await openTab('Feeds')
    const failing = screen.getByText('Policy Notes').closest('li') as HTMLElement
    expect(within(failing).getByRole('img', { name: 'This feed is failing' })).toBeInTheDocument()
    // The row says why in a sentence, never the raw error.
    expect(within(failing).getByText('The address no longer exists; the site answered "not found".')).toBeInTheDocument()
    expect(within(failing).queryByText(/HTTPError/)).not.toBeInTheDocument()
    const off = screen.getByText('Old Blog').closest('li') as HTMLElement
    expect(within(off).queryByRole('img', { name: 'This feed is failing' })).not.toBeInTheDocument()
    expect(within(off).getByText('Switched off')).toBeInTheDocument()
    expect(screen.getAllByRole('img', { name: 'This feed is failing' })).toHaveLength(1)
  })

  it('puts an alert on the From you tab for a channel that is set up but failing, and none for one only not set up', async () => {
    api.loadSources.mockResolvedValue({
      ...view(),
      collectors: [...view().collectors.filter((row) => row.key !== 'raindrop'), collector({ key: 'raindrop', label: 'Raindrop bookmarks', status: 'error', detail: '401 Unauthorized' })],
    })
    const first = render(<SourcesPage />)
    const fromYou = await screen.findByRole('tab', { name: /^From you/ })
    expect(within(fromYou).getByRole('img', { name: '1 channel is failing' })).toBeInTheDocument()
    expect(screen.getByText('Set up, but failing')).toBeInTheDocument()
    first.unmount()
    clearLoadCache()
    // Slack is only not set up in the usual view: no mark.
    api.loadSources.mockResolvedValue(view())
    render(<SourcesPage />)
    expect(within(await screen.findByRole('tab', { name: /^From you/ })).queryByRole('img')).not.toBeInTheDocument()
    expect(screen.getByText('Not set up')).toBeInTheDocument()
    // A channel that is not set up reads in the neutral colour, not as a problem.
    expect(screen.getByText('Not set up')).toHaveClass('r-meta')
  })

  it('says how many feeds fail when there are several, and has no alert when none does', async () => {
    api.loadSources.mockResolvedValue({
      ...view(),
      feeds: [feed({ id: 1, name: 'A', status: 'error' }), feed({ id: 2, name: 'B', status: 'error' })],
    })
    const first = render(<SourcesPage />)
    expect(within(await screen.findByRole('tab', { name: /^Feeds/ })).getByRole('img', { name: '2 feeds are failing' })).toBeInTheDocument()
    first.unmount()
    clearLoadCache()
    api.loadSources.mockResolvedValue({ ...view(), feeds: [feed({ id: 1, name: 'A' }), feed({ id: 2, name: 'B', enabled: false })] })
    render(<SourcesPage />)
    const feedsTab = await screen.findByRole('tab', { name: /^Feeds/ })
    expect(within(feedsTab).queryByRole('img')).not.toBeInTheDocument()
  })

  it('keeps what was typed and not yet submitted when the reader visits another tab and comes back', async () => {
    render(<SourcesPage />)
    await openTab('Feeds')
    fireEvent.change(await screen.findByLabelText('Add a feed'), { target: { value: 'https://half.example/fe' } })
    await openTab('Watch')
    await screen.findByRole('group', { name: 'Imaging AI' })
    await openTab('From you')
    fireEvent.change(screen.getByLabelText('Add a link'), { target: { value: 'https://half.example/story' } })
    await openTab('Feeds')
    expect(screen.getByLabelText('Add a feed')).toHaveValue('https://half.example/fe')
    await openTab('From you')
    expect(screen.getByLabelText('Add a link')).toHaveValue('https://half.example/story')
  })

  it('replaces the working feeds by one line of counts and lists them on request', async () => {
    api.loadSources.mockResolvedValue({
      ...view(),
      feeds: [
        feed({ id: 1, name: 'Good One' }),
        feed({ id: 2, name: 'Good Two' }),
        feed({ id: 3, name: 'Good Three' }),
        feed({ id: 4, name: 'Quiet A', enabled: false }),
        feed({ id: 5, name: 'Quiet B', enabled: false }),
        feed({ id: 6, name: 'Broken', status: 'error', error: 'HTTPError: 404' }),
      ],
    })
    render(<SourcesPage />)
    await openTab('Feeds')
    expect(screen.getByText('2 switched off, 1 failing. 3 working.')).toBeInTheDocument()
    expect(screen.getByText('Broken')).toBeInTheDocument()
    expect(screen.getByText('Quiet A')).toBeInTheDocument()
    expect(screen.queryByText('Good One')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Show the working feeds' }))
    expect(screen.getByText('Good One')).toBeInTheDocument()
    expect(screen.getByText('Good Three')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Hide the working feeds' }))
    expect(screen.queryByText('Good One')).not.toBeInTheDocument()
  })

  it('switches a feed off once the server has confirmed it', async () => {
    render(<SourcesPage />)
    await openTab('Feeds')
    fireEvent.click(await screen.findByRole('button', { name: 'Show the working feeds' }))
    const toggle = await screen.findByRole('switch', { name: 'Signal Ledger on or off' })
    expect(toggle).toHaveAttribute('aria-checked', 'true')
    fireEvent.click(toggle)
    await waitFor(() => expect(api.setFeedEnabled).toHaveBeenCalledWith(1, false))
    await waitFor(() => expect(screen.getByRole('switch', { name: 'Signal Ledger on or off' })).toHaveAttribute('aria-checked', 'false'))
  })

  it('keeps a switched-off feed in view, with the focus, when the reader switches it on', async () => {
    api.loadSources.mockResolvedValue({ ...view(), feeds: [feed({ id: 1, name: 'Good One' }), feed({ id: 4, name: 'Quiet A', enabled: false })] })
    render(<SourcesPage />)
    await openTab('Feeds')
    expect(screen.getByText('1 switched off. 1 working.')).toBeInTheDocument()
    const toggle = await screen.findByRole('switch', { name: 'Quiet A on or off' })
    toggle.focus()
    fireEvent.click(toggle)
    await waitFor(() => expect(api.setFeedEnabled).toHaveBeenCalledWith(4, true))
    // Now working, it would belong to the folded working feeds; it stays where the reader is.
    await waitFor(() => expect(screen.getByText('2 working.')).toBeInTheDocument())
    expect(screen.getByRole('switch', { name: 'Quiet A on or off' })).toBe(toggle)
    expect(toggle).toHaveAttribute('aria-checked', 'true')
    expect(document.activeElement).toBe(toggle)
    expect(screen.queryByText('Good One')).not.toBeInTheDocument()
  })

  it('keeps a working feed in its place, with the focus, when the reader switches it off', async () => {
    render(<SourcesPage />)
    await openTab('Feeds')
    fireEvent.click(await screen.findByRole('button', { name: 'Show the working feeds' }))
    const toggle = await screen.findByRole('switch', { name: 'Signal Ledger on or off' })
    toggle.focus()
    fireEvent.click(toggle)
    await waitFor(() => expect(screen.getByRole('switch', { name: 'Signal Ledger on or off' })).toHaveAttribute('aria-checked', 'false'))
    expect(screen.getByRole('switch', { name: 'Signal Ledger on or off' })).toBe(toggle)
    expect(document.activeElement).toBe(toggle)
    // Folding the working feeds lets the list sort it again: it is now with the feeds that need a look.
    fireEvent.click(screen.getByRole('button', { name: 'Hide the working feeds' }))
    expect(screen.getByRole('switch', { name: 'Signal Ledger on or off' })).toBeInTheDocument()
  })

  it('leaves the switch alone and reports the problem when the change fails', async () => {
    api.setFeedEnabled.mockRejectedValue(new ApiError('feed not found', { status: 404, kind: 'http', path: '/api/feeds/1' }))
    render(<SourcesPage />)
    await openTab('Feeds')
    fireEvent.click(await screen.findByRole('button', { name: 'Show the working feeds' }))
    fireEvent.click(await screen.findByRole('switch', { name: 'Signal Ledger on or off' }))
    await waitFor(() => expect(api.setFeedEnabled).toHaveBeenCalled())
    expect(screen.getByRole('switch', { name: 'Signal Ledger on or off' })).toHaveAttribute('aria-checked', 'true')
  })

  it('removes a feed after confirmation', async () => {
    render(<SourcesPage />)
    await openTab('Feeds')
    fireEvent.click(await screen.findByRole('button', { name: 'Actions for Policy Notes' }))
    fireEvent.click(screen.getByRole('menuitem', { name: 'Remove…' }))
    expect(within(screen.getByRole('dialog')).getByText('The feed and every item it collected are deleted from Spyglass. This cannot be undone.')).toBeInTheDocument()
    expect(api.removeFeed).not.toHaveBeenCalled()
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Remove feed' }))
    await waitFor(() => expect(api.removeFeed).toHaveBeenCalledWith(2))
    await waitFor(() => expect(screen.queryByText('Policy Notes')).not.toBeInTheDocument())
  })

  it('lists Hacker News and the community papers on the Feeds tab with a switch and a remove action', async () => {
    api.loadSources.mockResolvedValue({
      ...view(),
      feeds: [
        feed({ id: 1, name: 'Signal Ledger' }),
        feed({ id: 5, name: 'Hacker News', kind: 'hacker_news', url: '', enabled: false }),
        feed({ id: 6, name: 'Community papers (Hugging Face)', kind: 'community_papers', url: '', status: 'error', error: 'HTTPError: 500' }),
      ],
    })
    render(<SourcesPage />)
    await openTab('Feeds')
    const hn = (await screen.findByText('Hacker News')).closest('li') as HTMLElement
    expect(within(hn).getByRole('switch', { name: 'Hacker News on or off' })).toHaveAttribute('aria-checked', 'false')
    fireEvent.click(within(hn).getByRole('switch', { name: 'Hacker News on or off' }))
    await waitFor(() => expect(api.setFeedEnabled).toHaveBeenCalledWith(5, true))
    const papers = screen.getByText('Community papers (Hugging Face)').closest('li') as HTMLElement
    fireEvent.click(within(papers).getByRole('button', { name: 'Actions for Community papers (Hugging Face)' }))
    fireEvent.click(screen.getByRole('menuitem', { name: 'Remove…' }))
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByText(/This source is removed from the list\. The items it already collected stay in Spyglass/)).toBeInTheDocument()
    expect(within(dialog).queryByText(/every item it collected are deleted/)).not.toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Remove feed' }))
    await waitFor(() => expect(api.removeFeed).toHaveBeenCalledWith(6))
  })

  it('offers the two built-in sources by name beside Add a feed, and adds the one the reader picks', async () => {
    api.addBuiltinFeed.mockResolvedValue({ id: 20, name: 'Hacker News', feed_url: '', kind: 'hacker_news', enabled: true, last_fetch_status: null })
    render(
      <>
        <SourcesPage />
        <ToastViewport />
      </>,
    )
    await openTab('Feeds')
    fireEvent.click(await screen.findByRole('button', { name: 'Choose a source' }))
    expect(screen.getAllByRole('menuitem').map((item) => item.textContent)).toEqual([
      expect.stringContaining('Hacker News'),
      expect.stringContaining('Community papers (Hugging Face)'),
    ])
    fireEvent.click(screen.getByRole('menuitem', { name: /^Hacker News/ }))
    await waitFor(() => expect(api.addBuiltinFeed).toHaveBeenCalledWith('hacker_news'))
    expect(await screen.findByText('Added Hacker News')).toBeInTheDocument()
    expect(screen.getByText('Hacker News', { selector: '.rs-name' })).toBeInTheDocument()
    // The one that was added is no longer offered.
    fireEvent.click(screen.getByRole('button', { name: 'Choose a source' }))
    expect(screen.getAllByRole('menuitem').map((item) => item.textContent)).toEqual([expect.stringContaining('Community papers (Hugging Face)')])
  })

  it('hides a built-in source that is already in the list, and the whole control when both are there', async () => {
    api.loadSources.mockResolvedValue({
      ...view(),
      feeds: [
        feed({ id: 5, name: 'Hacker News', kind: 'hacker_news', url: '' }),
        feed({ id: 6, name: 'Community papers (Hugging Face)', kind: 'community_papers', url: '' }),
      ],
    })
    render(<SourcesPage />)
    await openTab('Feeds')
    await screen.findByLabelText('Add a feed')
    expect(screen.queryByRole('button', { name: 'Choose a source' })).not.toBeInTheDocument()
    expect(screen.queryByText('Add a source')).not.toBeInTheDocument()
  })

  it('says why a built-in source could not be added and leaves the list as it was', async () => {
    api.addBuiltinFeed.mockRejectedValue(new ApiError('That source is already in your list.', { status: 409, kind: 'http', path: '/api/feeds/builtin' }))
    render(
      <>
        <SourcesPage />
        <ToastViewport />
      </>,
    )
    await openTab('Feeds')
    fireEvent.click(await screen.findByRole('button', { name: 'Choose a source' }))
    fireEvent.click(screen.getByRole('menuitem', { name: /^Community papers/ }))
    expect(await screen.findByText('That source is already in your list.')).toBeInTheDocument()
    expect(screen.queryByText('Community papers (Hugging Face)', { selector: '.rs-name' })).not.toBeInTheDocument()
  })

  it('adds a feed from its address', async () => {
    api.addFeed.mockResolvedValue({ id: 9, name: 'New Blog', feed_url: 'https://new.example/feed', enabled: true })
    render(<SourcesPage />)
    await openTab('Feeds')
    fireEvent.change(await screen.findByLabelText('Add a feed'), { target: { value: 'https://new.example/feed' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add feed' }))
    expect(await screen.findByText('Added New Blog.')).toBeInTheDocument()
    expect(api.addFeed).toHaveBeenCalledWith('https://new.example/feed')
    expect(screen.getByText('New Blog', { selector: '.rs-name' })).toBeInTheDocument()
  })

  it('finds the feeds on a web page and follows the one the reader picks', async () => {
    api.addFeed.mockRejectedValueOnce(new ApiError('That address is a web page, not a feed.', { status: 422, kind: 'http', path: '/api/feeds' }))
    api.discoverFeeds.mockResolvedValue({
      candidates: [{ feed_url: 'https://site.example/rss', name: 'Site RSS', kind: 'rss', already_subscribed: false }],
      reason: null,
    })
    api.addFeed.mockResolvedValueOnce({ id: 10, name: 'Site RSS', feed_url: 'https://site.example/rss', enabled: true })
    render(<SourcesPage />)
    await openTab('Feeds')
    fireEvent.change(await screen.findByLabelText('Add a feed'), { target: { value: 'https://site.example/' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add feed' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Follow Site RSS' }))
    expect(await screen.findByText('Added Site RSS.')).toBeInTheDocument()
    expect(api.addFeed).toHaveBeenLastCalledWith('https://site.example/rss')
  })

  it('explains in words when an address has no feed', async () => {
    api.addFeed.mockRejectedValue(new ApiError('Nothing at that address looks like a feed.', { status: 422, kind: 'http', path: '/api/feeds' }))
    api.discoverFeeds.mockResolvedValue({ candidates: [], reason: 'No feeds were found on that page.' })
    render(<SourcesPage />)
    await openTab('Feeds')
    fireEvent.change(await screen.findByLabelText('Add a feed'), { target: { value: 'https://nofeed.example/' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add feed' }))
    expect(await screen.findByText('No feeds were found on that page.')).toBeInTheDocument()
  })

  it('rejects an address that is not a web address before asking the server', async () => {
    render(<SourcesPage />)
    await openTab('Feeds')
    fireEvent.change(await screen.findByLabelText('Add a feed'), { target: { value: 'not a url' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add feed' }))
    expect(await screen.findByText(/Enter a full web address/)).toBeInTheDocument()
    expect(api.addFeed).not.toHaveBeenCalled()
  })

  it('collects now, waits for the run to end, then reloads the lists', async () => {
    api.startCollect.mockResolvedValue({ background: true, found: null })
    api.loadStatus.mockResolvedValueOnce(idle).mockResolvedValueOnce({ ...idle, running: true }).mockResolvedValue(idle)
    render(<SourcesPage />)
    await screen.findByText(/Last collected/)
    fireEvent.click(screen.getByRole('button', { name: 'Collect now' }))
    expect(await screen.findByRole('button', { name: 'Collecting…' })).toBeDisabled()
    expect(screen.getByText(/Collecting now/)).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Collect now' })).toBeEnabled()
    expect(api.loadSources.mock.calls.length).toBeGreaterThanOrEqual(2)
  })

  it('says automatic collection is switched off when the service answers 503, without a retry', async () => {
    api.startCollect.mockRejectedValue(new ApiError('Spyglass or a service it relies on is not responding. Try again shortly.', { status: 503, kind: 'http', path: '/collect', detail: 'the scheduler is not running' }))
    api.loadStatus.mockResolvedValue(idle)
    render(<SourcesPage />)
    await screen.findByText(/Last collected/)
    fireEvent.click(screen.getByRole('button', { name: 'Collect now' }))
    expect(await screen.findByText('Automatic collection is switched off in this copy of Spyglass.')).toBeInTheDocument()
    expect(screen.queryByText(/Try again/i)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Collect now' })).toBeDisabled()
  })

  it('says a collection is already running when the server answers 409', async () => {
    api.startCollect.mockRejectedValue(new ApiError('This is already in progress. Try again in a moment.', { status: 409, kind: 'http', path: '/collect' }))
    api.loadStatus.mockResolvedValueOnce(idle).mockResolvedValue({ ...idle, running: true })
    render(<SourcesPage />)
    await screen.findByText(/Last collected/)
    fireEvent.click(screen.getByRole('button', { name: 'Collect now' }))
    expect(await screen.findByRole('button', { name: 'Collecting…' })).toBeDisabled()
    await act(async () => {})
    expect(screen.getByText(/Collecting now/)).toBeInTheDocument()
  })

  it('shows the reason when Collect now is refused because set-up is not finished', async () => {
    const reason = 'Spyglass is not set up yet. Still missing: the AI engine and your profile.'
    api.startCollect.mockRejectedValue(new ApiError(reason, { status: 409, kind: 'http', path: '/collect', detail: reason }))
    render(<SourcesPage />)
    await screen.findByText(/Last collected/)
    fireEvent.click(screen.getByRole('button', { name: 'Collect now' }))
    expect(await screen.findByText(reason)).toBeInTheDocument()
    expect(screen.queryByText(/Collecting now/)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Collect now' })).toBeEnabled()
  })

  it('shows the failure and a retry when the sources cannot be loaded', async () => {
    api.loadSources.mockRejectedValueOnce(new ApiError('Spyglass is not reachable. Check that the service is running, then try again.', { status: 0, kind: 'network', path: '/sources' }))
    render(<SourcesPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Spyglass is not reachable')
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('tab', { name: /^Feeds/ })).toBeInTheDocument()
  })

  it('sends a link in from the Add a link box', async () => {
    api.captureLink.mockResolvedValue({ id: 1 })
    render(<SourcesPage />)
    await openTab('From you')
    fireEvent.change(await screen.findByLabelText('Add a link'), { target: { value: 'https://example.org/story' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add link' }))
    await waitFor(() => expect(api.captureLink).toHaveBeenCalledWith({ url: 'https://example.org/story' }))
    expect(await screen.findByText(/Added\. It appears under From you/)).toBeInTheDocument()
  })
})

describe('SourcesPage sections as rows that open', () => {
  it('opens the one section of the Feeds tab and of the From you tab on a first visit, with the forms inside it', async () => {
    render(<SourcesPage />)
    const feeds = await screen.findByRole('button', { name: 'Feeds' })
    expect(feeds).toHaveAttribute('aria-expanded', 'true')
    // "Add a feed" and "Add a source" are forms inside the Feeds row, not rows of their own.
    const feedsRegion = screen.getByRole('region', { name: 'Feeds' })
    expect(within(feedsRegion).getByLabelText('Add a feed')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { expanded: true }).filter((node) => node.classList.contains('r-srow__toggle'))).toHaveLength(1)
    await openTab('From you')
    expect(screen.getByRole('button', { name: 'From you' })).toHaveAttribute('aria-expanded', 'true')
    // "Add a link" is a form drawn as a row; it stays inside the From you row and is not a row that opens.
    const region = screen.getByRole('region', { name: 'From you' })
    expect(within(region).getByLabelText('Add a link')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Add a link' })).not.toBeInTheDocument()
    expect(screen.getAllByRole('button', { expanded: true }).filter((node) => node.classList.contains('r-srow__toggle'))).toHaveLength(1)
  })

  it('remembers a folded section, so a reload keeps the page as the reader left it', async () => {
    window.history.replaceState(null, '', '/#/sources?tab=from-you')
    api.loadSources.mockResolvedValue({ ...view(), feeds: [] })
    const first = render(<SourcesPage />)
    fireEvent.click(await screen.findByRole('button', { name: 'From you' }))
    expect(screen.getByRole('button', { name: 'From you' })).toHaveAttribute('aria-expanded', 'false')
    first.unmount()
    render(<SourcesPage />)
    expect(await screen.findByRole('button', { name: 'From you' })).toHaveAttribute('aria-expanded', 'false')
  })

  it('keeps a row open while a feed in it is failing, because the problem must stay in sight', async () => {
    render(<SourcesPage />)
    const feeds = await screen.findByRole('button', { name: 'Feeds' })
    await waitFor(() => expect(feeds).toHaveAttribute('aria-disabled', 'true'))
    fireEvent.click(feeds)
    expect(feeds).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Policy Notes')).toBeVisible()
  })

  it('keeps From you open while a link is typed and not yet sent, and lets it close once the box is empty', async () => {
    api.loadSources.mockResolvedValue({ ...view(), collectors: [] })
    window.history.replaceState(null, '', '/#/sources?tab=from-you')
    render(<SourcesPage />)
    const box = await screen.findByLabelText('Add a link')
    fireEvent.change(box, { target: { value: 'https://example.org/story' } })
    const row = screen.getByRole('button', { name: 'From you' })
    fireEvent.click(row)
    expect(row).toHaveAttribute('aria-expanded', 'true')
    expect(box).toBeVisible()
    fireEvent.change(box, { target: { value: '' } })
    fireEvent.click(row)
    expect(row).toHaveAttribute('aria-expanded', 'false')
    // The row is closed, and the page still holds the (empty) box, so nothing typed is ever lost.
    expect(box).not.toBeVisible()
  })

  it('keeps an address typed into Add a feed when the Feeds row is open, and holds the row open until it is sent', async () => {
    api.loadSources.mockResolvedValue({ ...view(), feeds: [feed({ id: 1, name: 'Signal Ledger' })] })
    render(<SourcesPage />)
    const box = await screen.findByLabelText('Add a feed')
    const row = screen.getByRole('button', { name: /^Feeds/ })
    fireEvent.change(box, { target: { value: 'https://example.org/feed' } })
    fireEvent.click(row)
    expect(row).toHaveAttribute('aria-expanded', 'true')
    expect(box).toHaveValue('https://example.org/feed')
  })
})

