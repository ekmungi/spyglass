// Tests that the Following page asks the service in the exact words it documents. They do not replace the
// page's own functions: a fake service answers at the level of the network, so a wrong address, a wrong
// body or a wrong field name fails here and nowhere is hidden by a mock of the page's own calls.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setFetchForTesting } from '../../api/transport'
import { resetSectionState } from '../../ui/sectionStore'
import FollowingPage from '../FollowingPage'
import { clearLoadCache } from '../sources/useLoad'
import { aSource, aView } from './testKit'

interface Call {
  method: string
  url: string
  body: unknown
}

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const hoursAgo = (hours: number) => new Date(Date.now() - hours * 3600_000).toISOString()

let calls: Call[] = []
let view = aView()
let testReply: () => Response = () => json({ works: true, items: 12, newest_at: hoursAgo(3), reason: null, suggested_kind: null })
let discoverReply: () => Response = () => json({ candidates: [], reason: null })

/** The fake service: the addresses the page uses, answering from `view` and the replies above. */
async function service(url: string, init?: RequestInit): Promise<Response> {
  const method = init?.method ?? 'GET'
  calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined })
  if (url === '/api/radar/following' && method === 'GET') return json(view)
  if (/^\/api\/radar\/following\/sources\/\d+\/test$/.test(url)) return testReply()
  if (url === '/api/radar/status') return json({ cycle_running: false, last_collect_at: null, next_brief_at: null })
  if (url === '/api/radar/sources') return json({ feeds: [], collectors: [] })
  if (url === '/api/feeds/discover') return discoverReply()
  if (url === '/api/feeds' && method === 'POST') {
    view = { ...view, unassigned: [...view.unassigned, aSource({ id: 9, name: 'Space Weekly' })] }
    return json({ id: 9, name: 'Space Weekly' })
  }
  return json({ detail: 'Not found' }, 404)
}

beforeEach(() => {
  calls = []
  view = aView()
  testReply = () => json({ works: true, items: 12, newest_at: hoursAgo(3), reason: null, suggested_kind: null })
  discoverReply = () => json({ candidates: [], reason: null })
  clearLoadCache()
  resetSectionState()
  window.history.replaceState(null, '', '/#/following')
  setFetchForTesting(service)
  vi.stubGlobal('fetch', service)
})

afterEach(() => {
  cleanup()
  setFetchForTesting(null)
  vi.unstubAllGlobals()
})

const open = async () => {
  render(<FollowingPage />)
  await screen.findByRole('heading', { name: 'Medical imaging and robotics' })
}

/** Open the menu of actions with this name and choose an entry. */
function choose(menu: string, entry: string) {
  fireEvent.click(screen.getByRole('button', { name: menu }))
  fireEvent.click(screen.getByRole('menuitem', { name: entry }))
}

describe('Test now', () => {
  it('asks POST /api/radar/following/sources/{id}/test with no body and shows the answer in the row', async () => {
    await open()
    choose('Actions for Clinical AI Review', 'Test now')
    await waitFor(() => expect(calls.some((call) => call.url === '/api/radar/following/sources/1/test')).toBe(true))
    const call = calls.find((entry) => entry.url === '/api/radar/following/sources/1/test') as Call
    expect(call.method).toBe('POST')
    expect(call.body).toBeUndefined()
    const row = screen.getByText('Clinical AI Review').closest('li') as HTMLElement
    expect(await within(row).findByText('Works: 12 items, the newest 3 h ago.')).toBeInTheDocument()
  })

  it('says the reason of the service in the row when the source does not work', async () => {
    testReply = () => json({ works: false, items: 0, newest_at: null, reason: 'The feed returned HTTP 404.', suggested_kind: null })
    await open()
    choose('Actions for Clinical AI Review', 'Test now')
    const row = screen.getByText('Clinical AI Review').closest('li') as HTMLElement
    expect(await within(row).findByText('Does not work: The feed returned HTTP 404.')).toBeInTheDocument()
  })

  it('says it is testing while the service reads the source, and says so in words when the address fails', async () => {
    let release: (response: Response) => void = () => undefined
    testReply = () => new Response(null) as Response
    const slow = new Promise<Response>((resolve) => (release = resolve))
    setFetchForTesting(async (url, init) => (/\/test$/.test(url) ? slow : service(url, init)))
    await open()
    choose('Actions for Clinical AI Review', 'Test now')
    const row = screen.getByText('Clinical AI Review').closest('li') as HTMLElement
    expect(await within(row).findByText('Testing the source…')).toBeInTheDocument()
    release(json({ detail: 'That source does not exist.' }, 404))
    expect(await within(row).findByText('That source does not exist.')).toBeInTheDocument()
    expect(within(row).queryByText('Testing the source…')).toBeNull()
  })
})

describe('Add source', () => {
  /** Type an address, press Find, and wait for the checks. */
  async function find(address: string) {
    fireEvent.click(screen.getByRole('button', { name: 'Add source' }))
    const dialog = await screen.findByRole('dialog', { name: 'Add a source' })
    fireEvent.change(within(dialog).getByLabelText('Address of a site or feed'), { target: { value: address } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Find' }))
    return dialog
  }

  it('reads suggested_kind from each candidate of POST /api/feeds/discover, shows it as a suggestion, and sends the kind chosen', async () => {
    discoverReply = () => json({ candidates: [{ feed_url: 'https://example.org/space/feed', name: 'Space Weekly', kind: 'rss', already_subscribed: false, suggested_kind: 'news' }], reason: null })
    await open()
    const dialog = await find('https://example.org/space')
    expect(await within(dialog).findByText('Found a feed: Space Weekly')).toBeInTheDocument()
    const discover = calls.find((call) => call.url === '/api/feeds/discover') as Call
    expect(discover.body).toEqual({ url: 'https://example.org/space', depth: 0 })
    expect(within(dialog).getByLabelText('Kind')).toHaveValue('news')
    expect(within(dialog).getByText('Suggested by Spyglass. You can change it.')).toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Medical imaging and robotics' }))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add source' }))
    await waitFor(() => expect(calls.some((call) => call.url === '/api/feeds' && call.method === 'POST')).toBe(true))
    const add = calls.find((call) => call.url === '/api/feeds' && call.method === 'POST') as Call
    expect(add.body).toEqual({ url: 'https://example.org/space/feed', name: 'Space Weekly', areas: ['imaging'], kind: 'news' })
  })

  it('leaves the kind on "Not set" when the service suggests none', async () => {
    discoverReply = () => json({ candidates: [{ feed_url: 'https://example.org/space/feed', name: 'Space Weekly', kind: 'rss', already_subscribed: false }], reason: null })
    await open()
    const dialog = await find('https://example.org/space')
    await within(dialog).findByText('Found a feed: Space Weekly')
    expect(within(dialog).getByLabelText('Kind')).toHaveValue('')
    expect(within(dialog).queryByText('Suggested by Spyglass. You can change it.')).toBeNull()
  })

  it('tests the new source once after adding it and shows what it found in the row', async () => {
    discoverReply = () => json({ candidates: [{ feed_url: 'https://example.org/space/feed', name: 'Space Weekly', kind: 'rss', already_subscribed: false }], reason: null })
    await open()
    const dialog = await find('https://example.org/space')
    await within(dialog).findByText('Found a feed: Space Weekly')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add source' }))
    await waitFor(() => expect(calls.some((call) => call.url === '/api/radar/following/sources/9/test')).toBe(true))
    const row = (await screen.findByText('Space Weekly', { selector: '.rs-name' })).closest('li') as HTMLElement
    expect(await within(row).findByText('Works: 12 items, the newest 3 h ago.')).toBeInTheDocument()
  })
})
