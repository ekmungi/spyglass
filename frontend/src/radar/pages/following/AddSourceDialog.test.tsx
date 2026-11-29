// Tests for the "Add source" dialog: find the feed behind an address, show the checks, choose a name, what
// the source is for and its kind (suggested where the service gives one), and add it; a refusal is shown in
// the dialog and adds nothing. Ready-made sources are offered by name.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import { AddSourceDialog } from './AddSourceDialog'

const api = vi.hoisted(() => ({ discoverFeeds: vi.fn(), addSource: vi.fn(), addBuiltinSource: vi.fn() }))
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...api }))

const AREAS = [
  { key: 'imaging', label: 'Medical imaging and robotics' },
  { key: 'agents', label: 'Building with AI agents' },
]

const onAdded = vi.fn()
const onClose = vi.fn()

function open(haveBuiltins: string[] = ['hacker_news', 'community_papers']) {
  render(<AddSourceDialog open areas={AREAS} haveBuiltins={haveBuiltins} onClose={onClose} onAdded={onAdded} />)
  return screen.getByRole('dialog', { name: 'Add a source' })
}

const candidate = (over: Record<string, unknown> = {}) => ({ feed_url: 'https://example.org/clinical/feed', name: 'Clinical AI Review', kind: 'rss', already_subscribed: false, ...over })

/** Type an address and press Find. */
async function find(dialog: HTMLElement, address = 'https://example.org/clinical') {
  fireEvent.change(within(dialog).getByLabelText('Address of a site or feed'), { target: { value: address } })
  fireEvent.click(within(dialog).getByRole('button', { name: 'Find' }))
}

beforeEach(() => {
  vi.clearAllMocks()
  api.discoverFeeds.mockResolvedValue({ candidates: [candidate()], reason: null })
  api.addSource.mockResolvedValue({ id: 9, name: 'Clinical AI Review' })
})

describe('AddSourceDialog with a page that has no feed', () => {
  const offer = (over: Record<string, unknown> = {}) => ({
    address: 'https://example.org/research',
    name: 'Example Research',
    count: 25,
    titles: ['First study', 'Second study'],
    already_followed: false,
    suggested_kind: 'research',
    ...over,
  })

  it('offers the page with the number of articles and their titles', async () => {
    api.discoverFeeds.mockResolvedValue({ candidates: [], reason: null, page: offer() })
    const dialog = open()
    await find(dialog, 'https://example.org/research')
    expect(await within(dialog).findByText('This page has no feed. Spyglass will read the page itself.')).toBeInTheDocument()
    expect(within(dialog).getByText('You do not follow it yet')).toBeInTheDocument()
    expect(within(dialog).getByText('It lists 25 articles now, for example:')).toBeInTheDocument()
    const titles = within(dialog).getByRole('list', { name: 'Articles on the page' })
    expect(within(titles).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['First study', 'Second study'])
    expect(within(dialog).getByLabelText('Name')).toHaveValue('Example Research')
    expect(within(dialog).getByLabelText('Kind')).toHaveValue('research')
    expect(within(dialog).queryByRole('button', { name: 'Test as feed' })).not.toBeInTheDocument()
  })

  it('adds the page with the same button and says that it is a page', async () => {
    api.discoverFeeds.mockResolvedValue({ candidates: [], reason: null, page: offer() })
    api.addSource.mockResolvedValue({ id: 12, name: 'Example Research' })
    const dialog = open()
    await find(dialog, 'https://example.org/research')
    await within(dialog).findByText('This page has no feed. Spyglass will read the page itself.')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add source' }))
    await waitFor(() =>
      expect(api.addSource).toHaveBeenCalledWith({ url: 'https://example.org/research', name: 'Example Research', kind: 'research', page: true }),
    )
    await waitFor(() => expect(onAdded).toHaveBeenCalledWith('Example Research', 12))
  })

  it('does not send the page mark for a feed', async () => {
    const dialog = open()
    await find(dialog)
    await within(dialog).findByText('Found a feed: Clinical AI Review')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add source' }))
    await waitFor(() => expect(api.addSource).toHaveBeenCalledTimes(1))
    expect(api.addSource.mock.calls[0][0]).not.toHaveProperty('page')
  })

  it('says that a page is already followed and does not add it again', async () => {
    api.discoverFeeds.mockResolvedValue({ candidates: [], reason: null, page: offer({ already_followed: true }) })
    const dialog = open()
    await find(dialog, 'https://example.org/research')
    expect(await within(dialog).findByText('You already follow this page')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Add source' })).toBeDisabled()
  })

  it('shows the titles as plain text and ignores what is not a title', async () => {
    api.discoverFeeds.mockResolvedValue({ candidates: [], reason: null, page: offer({ titles: ['<b>Bold</b> claim', 7, ''], count: 3 }) })
    const dialog = open()
    await find(dialog, 'https://example.org/research')
    const titles = await within(dialog).findByRole('list', { name: 'Articles on the page' })
    expect(within(titles).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['<b>Bold</b> claim'])
    expect(titles.querySelector('b')).toBeNull()
  })

  it('says that neither a feed nor a list of articles was found, and keeps Test as feed', async () => {
    const reason = 'No feed and no list of articles were found on this page. Some pages can only be read by a browser, which Spyglass does not do for pages yet.'
    api.discoverFeeds.mockResolvedValue({ candidates: [], reason, page: null })
    const dialog = open()
    await find(dialog, 'https://example.org/about')
    expect(await within(dialog).findByText(reason)).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Test as feed' })).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Add source' })).toBeDisabled()
  })
})

describe('AddSourceDialog', () => {
  it('starts with the address field and Find, and cannot add before a feed is found', () => {
    const dialog = open()
    expect(within(dialog).getByRole('button', { name: 'Find' })).toBeDisabled()
    expect(within(dialog).getByRole('button', { name: 'Add source' })).toBeDisabled()
  })

  it('shows the checks, the name of the feed, the areas as chips and the five kinds once a feed is found', async () => {
    const dialog = open()
    await find(dialog)
    expect(await within(dialog).findByText('Found a feed: Clinical AI Review')).toBeInTheDocument()
    expect(within(dialog).getByText('You do not follow it yet')).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Name')).toHaveValue('Clinical AI Review')
    const group = within(dialog).getByRole('group', { name: 'What is it for?' })
    expect(within(group).getAllByRole('button').map((chip) => chip.textContent)).toEqual(['Medical imaging and robotics', 'Building with AI agents', 'General (every area)'])
    expect(within(within(dialog).getByLabelText('Kind')).getAllByRole('option')).toHaveLength(6)
  })

  it('adds the feed with the chosen name, the ticked areas and the chosen kind', async () => {
    const dialog = open()
    await find(dialog)
    await within(dialog).findByText('Found a feed: Clinical AI Review')
    fireEvent.change(within(dialog).getByLabelText('Name'), { target: { value: 'Clinical AI' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Medical imaging and robotics' }))
    fireEvent.change(within(dialog).getByLabelText('Kind'), { target: { value: 'research' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add source' }))
    await waitFor(() =>
      expect(api.addSource).toHaveBeenCalledWith({ url: 'https://example.org/clinical/feed', name: 'Clinical AI', areas: ['imaging'], kind: 'research' }),
    )
    await waitFor(() => expect(onAdded).toHaveBeenCalledWith('Clinical AI Review', 9))
  })

  it('adds a general source, and a source with no area and no kind when nothing is chosen', async () => {
    let dialog = open()
    await find(dialog)
    await within(dialog).findByText('Found a feed: Clinical AI Review')
    fireEvent.click(within(dialog).getByRole('button', { name: 'General (every area)' }))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add source' }))
    await waitFor(() => expect(api.addSource).toHaveBeenLastCalledWith({ url: 'https://example.org/clinical/feed', name: 'Clinical AI Review', general: true }))
    cleanup()
    dialog = open()
    await find(dialog)
    await within(dialog).findByText('Found a feed: Clinical AI Review')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add source' }))
    await waitFor(() => expect(api.addSource).toHaveBeenLastCalledWith({ url: 'https://example.org/clinical/feed', name: 'Clinical AI Review' }))
  })

  it('takes the kind the service suggests, says so, and lets the reader change it', async () => {
    api.discoverFeeds.mockResolvedValue({ candidates: [candidate({ suggested_kind: 'news' })], reason: null })
    const dialog = open()
    await find(dialog)
    await within(dialog).findByText('Found a feed: Clinical AI Review')
    expect(within(dialog).getByLabelText('Kind')).toHaveValue('news')
    expect(within(dialog).getByText('Suggested by Spyglass. You can change it.')).toBeInTheDocument()
    fireEvent.change(within(dialog).getByLabelText('Kind'), { target: { value: 'voices' } })
    expect(within(dialog).queryByText('Suggested by Spyglass. You can change it.')).not.toBeInTheDocument()
  })

  it('lets the reader choose among several feeds on a page', async () => {
    api.discoverFeeds.mockResolvedValue({ candidates: [candidate(), candidate({ feed_url: 'https://example.org/clinical/atom', name: 'Clinical AI Atom' })], reason: null })
    const dialog = open()
    await find(dialog)
    fireEvent.click(await within(dialog).findByRole('button', { name: 'Use Clinical AI Atom' }))
    expect(await within(dialog).findByText('Found a feed: Clinical AI Atom')).toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add source' }))
    await waitFor(() => expect(api.addSource).toHaveBeenCalledWith(expect.objectContaining({ url: 'https://example.org/clinical/atom' })))
  })

  it('says so when a feed is already followed, and does not offer to add it', async () => {
    api.discoverFeeds.mockResolvedValue({ candidates: [candidate({ already_subscribed: true })], reason: null })
    const dialog = open()
    await find(dialog)
    expect(await within(dialog).findByText('You already follow this feed')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Add source' })).toBeDisabled()
  })

  it('gives the reason when no feed is found, and lets the reader try the address as a feed', async () => {
    api.discoverFeeds.mockResolvedValue({ candidates: [], reason: 'That page does not point to a feed.' })
    const dialog = open()
    await find(dialog)
    expect(await within(dialog).findByText('That page does not point to a feed.')).toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Test as feed' }))
    expect(await within(dialog).findByText(/Spyglass checks the address when you add it/)).toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add source' }))
    await waitFor(() => expect(api.addSource).toHaveBeenCalledWith(expect.objectContaining({ url: 'https://example.org/clinical' })))
  })

  it('shows a refusal in the dialog and adds nothing', async () => {
    api.addSource.mockRejectedValue(new ApiError('That address is a web page, not a feed.', { status: 422, kind: 'http', path: '/api/feeds' }))
    const dialog = open()
    await find(dialog)
    await within(dialog).findByText('Found a feed: Clinical AI Review')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add source' }))
    expect(await within(dialog).findByText('That address is a web page, not a feed.')).toBeInTheDocument()
    expect(onAdded).not.toHaveBeenCalled()
  })

  it('asks for a full web address first', async () => {
    const dialog = open()
    await find(dialog, 'example.org')
    expect(await within(dialog).findByText('Enter a full web address starting with http:// or https://.')).toBeInTheDocument()
    expect(api.discoverFeeds).not.toHaveBeenCalled()
  })

  it('offers the ready-made sources that are not followed yet, and adds one by name', async () => {
    api.addBuiltinSource.mockResolvedValue({ id: 5, name: 'Hacker News' })
    const dialog = open(['community_papers'])
    expect(within(dialog).queryByRole('button', { name: /Community papers/ })).not.toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add Hacker News' }))
    await waitFor(() => expect(api.addBuiltinSource).toHaveBeenCalledWith('hacker_news'))
    await waitFor(() => expect(onAdded).toHaveBeenCalledWith('Hacker News', 5))
  })

  it('offers no ready-made source when both are followed', () => {
    const dialog = open()
    expect(within(dialog).queryByText(/ready-made/i)).not.toBeInTheDocument()
  })
})

describe('AddSourceDialog late answers and kinds', () => {
  it('never fills the form for another address than the one now in the field', async () => {
    let answerFirst: (value: unknown) => void = () => undefined
    api.discoverFeeds.mockImplementationOnce(() => new Promise((resolve) => (answerFirst = resolve)))
    const dialog = open()
    await find(dialog, 'https://old.example/')
    fireEvent.change(within(dialog).getByLabelText('Address of a site or feed'), { target: { value: 'https://new.example/' } })
    answerFirst({ candidates: [candidate({ feed_url: 'https://old.example/feed', name: 'The old feed' })], reason: null })
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(within(dialog).queryByText('Found a feed: The old feed')).not.toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Add source' })).toBeDisabled()
    // The address now in the field can still be found, and is the one that is added.
    api.discoverFeeds.mockResolvedValueOnce({ candidates: [candidate({ feed_url: 'https://new.example/feed', name: 'The new feed' })], reason: null })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Find' }))
    await within(dialog).findByText('Found a feed: The new feed')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add source' }))
    await waitFor(() => expect(api.addSource).toHaveBeenCalledWith(expect.objectContaining({ url: 'https://new.example/feed' })))
  })

  it('shows the meaning of each kind as text beside the kind chooser', async () => {
    const dialog = open()
    await find(dialog)
    await within(dialog).findByText('Found a feed: Clinical AI Review')
    expect(within(dialog).getByText('Bodies that make or enforce rules')).toBeVisible()
    expect(within(dialog).getByText('Experts, practitioners and communities')).toBeVisible()
  })
})
