// Tests for the line about a missing brief: it appears above an older brief only, its button asks the
// service for today's, it follows a brief that is on its way until it arrives, and it names a failure.
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import type { BriefDoc, TodayResponse, TodayStatus } from '../api/types'
import { clearResourceCache } from '../hooks/useResource'
import { buildBrief } from '../mock/brief'
import { buildItems } from '../mock/items'
import { TodayPage } from '../pages/TodayPage'
import { resetItemState } from '../state/itemState'
import { COLLECTING_POLL_MS as MISSING_POLL_MS } from './CollectingNotice'

const TODAY = '2026-12-23'
const OLD = '2026-12-03'
const OLDER = '2026-12-02'
const MISSING = "Today's brief has not been written yet."
const MAKE = "Make today's brief"

const briefOf = (day: string): BriefDoc => buildBrief(buildItems(), day)
const answer = (day: string, status: Partial<TodayStatus> = {}): TodayResponse => ({
  brief: briefOf(day), days: [...new Set([day, OLD, OLDER])], status: { today: TODAY, has_today: day === TODAY, ...status },
})

/** Serve /today from `state.today` and the request from `state.request`; returns the calls made. */
function serve(state: { today: TodayResponse; request?: () => Response; hold?: Promise<void> }): string[] {
  const calls: string[] = []
  setFetchForTesting(async (url, init) => {
    calls.push(`${init?.method ?? 'GET'} ${url.replace(/^.*\/api\/radar/, '')}`)
    if (url.endsWith('/today')) {
      const body = JSON.stringify(state.today) // what the service knew when it was asked
      await state.hold
      return new Response(body, { status: 200 })
    }
    if (url.endsWith('/briefs/request') && state.request) return state.request()
    if (url.endsWith('/briefs/generate')) return new Response(JSON.stringify(briefOf(TODAY)), { status: 200 })
    if (url.endsWith(`/briefs/${OLDER}`)) return new Response(JSON.stringify(briefOf(OLDER)), { status: 200 })
    return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 })
  })
  return calls
}

const reply = (body: unknown, status = 200) => () => new Response(JSON.stringify(body), { status })
const settle = (ms = 0) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })

beforeEach(() => {
  vi.useFakeTimers()
  clearResourceCache()
  resetItemState()
  window.history.replaceState(null, '', '/#/today')
})

afterEach(() => {
  cleanup()
  setFetchForTesting(null)
  vi.useRealTimers()
})

describe('the line about a missing brief', () => {
  it('says that the brief of today is missing and offers to make it', async () => {
    serve({ today: answer(OLD) })
    render(<TodayPage />)
    await settle()
    expect(screen.getByRole('heading', { level: 1 }).textContent).toMatch(/3 December/)
    expect(screen.getByText(MISSING)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: MAKE })).toBeEnabled()
  })

  it('stays away when the brief of today is there, and on an earlier day the reader chose', async () => {
    const state = { today: answer(TODAY) }
    serve(state)
    const first = render(<TodayPage />)
    await settle()
    expect(screen.getByText('Top stories')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: MAKE })).toBeNull()
    first.unmount()

    clearResourceCache()
    state.today = answer(OLD)
    render(<TodayPage day={OLDER} />)
    await settle()
    expect(screen.getByRole('heading', { level: 1 }).textContent).toMatch(/2 December/)
    expect(screen.queryByText(MISSING)).toBeNull()
  })

  it('stays away when the service does not say whether the brief exists', async () => {
    serve({ today: { brief: briefOf(OLD), days: [OLD], status: {} } })
    render(<TodayPage />)
    await settle()
    expect(screen.queryByText(MISSING)).toBeNull()
  })

  it('asks the service, says the brief is on its way, and shows it when it arrives', async () => {
    const state = { today: answer(OLD), request: reply({ started: true, brief_coming: true }) }
    const calls = serve(state)
    render(<TodayPage />)
    await settle()
    state.today = answer(OLD, { brief_coming: true })
    fireEvent.click(screen.getByRole('button', { name: MAKE }))
    await settle()
    expect(calls).toContain('POST /briefs/request')
    expect(screen.getByRole('status').textContent).toMatch(/The brief is on its way/)
    expect(screen.queryByRole('button', { name: MAKE })).toBeNull()
    expect(screen.getByText('Top stories')).toBeInTheDocument() // the older brief stays readable

    state.today = answer(TODAY)
    await settle(MISSING_POLL_MS + 50)
    expect(screen.getByRole('heading', { level: 1 }).textContent).toMatch(/23 December/)
    expect(screen.queryByRole('status')).toBeNull()
    const asked = calls.length
    await settle(MISSING_POLL_MS * 3)
    expect(calls).toHaveLength(asked) // it no longer asks once the brief is there
  })

  it('shows a brief that is on its way after a reload, and does not ask while the page is hidden', async () => {
    const calls = serve({ today: answer(OLD, { brief_coming: true }) })
    const view = render(<TodayPage />)
    await settle()
    expect(screen.getByText(/The brief is on its way/)).toBeInTheDocument()
    view.rerender(<TodayPage active={false} />)
    await settle()
    const asked = calls.length
    await settle(MISSING_POLL_MS * 3)
    expect(calls).toHaveLength(asked)
  })

  it('is not misled by an answer from before the request that arrives after it', async () => {
    const state: Parameters<typeof serve>[0] = { today: answer(OLD), request: reply({ started: true, brief_coming: true }) }
    serve(state)
    render(<TodayPage />)
    await settle(60_000)
    let letGo = () => {}
    state.hold = new Promise<void>((resolve) => { letGo = resolve })
    fireEvent.focus(window) // the window comes back: a refresh starts, and its answer is slow
    await settle()
    state.today = answer(OLD, { brief_coming: true })
    fireEvent.click(screen.getByRole('button', { name: MAKE }))
    await settle()
    letGo()
    await settle()
    expect(screen.getByText(/The brief is on its way/)).toBeInTheDocument()
  })

  it('does not ask while the browser tab is in the background, where nobody opens the brief', async () => {
    const calls = serve({ today: answer(OLD, { brief_coming: true }) })
    render(<TodayPage />)
    await settle()
    const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
    const asked = calls.length
    await settle(MISSING_POLL_MS * 3)
    expect(calls).toHaveLength(asked)
    visibility.mockReturnValue('visible')
    await settle(MISSING_POLL_MS + 50)
    expect(calls.length).toBeGreaterThan(asked)
    visibility.mockRestore()
  })

  it('announces a failure in the same place that said the brief was on its way', async () => {
    const state = { today: answer(OLD, { brief_coming: true }) }
    serve(state)
    render(<TodayPage />)
    await settle()
    const line = screen.getByRole('status')
    state.today = answer(OLD, { brief_problem: 'The model did not answer.' })
    await settle(MISSING_POLL_MS + 50)
    expect(screen.getByRole('status')).toBe(line)
    expect(line.textContent).toMatch(/could not be written/)
  })

  it('writes the brief at once with Compose now while the reader waits', async () => {
    const calls = serve({ today: answer(OLD, { brief_coming: true }) })
    render(<TodayPage />)
    await settle()
    fireEvent.click(screen.getByRole('button', { name: 'Compose now' }))
    await settle()
    expect(calls).toContain('POST /briefs/generate')
    expect(screen.getByRole('heading', { level: 1 }).textContent).toMatch(/23 December/)
    expect(screen.queryByText(/on its way/)).toBeNull()
  })

  it('names the reason of a failed try and keeps the button', async () => {
    serve({ today: answer(OLD, { brief_problem: 'The model did not answer.' }) })
    render(<TodayPage />)
    await settle()
    expect(screen.getByText(/could not be written.*The model did not answer\./)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: MAKE })).toBeEnabled()
  })

  it('shows why the service refused, and the button can be pressed again', async () => {
    serve({ today: answer(OLD), request: reply({ detail: 'Spyglass still needs an AI engine.' }, 409) })
    render(<TodayPage />)
    await settle()
    fireEvent.click(screen.getByRole('button', { name: MAKE }))
    await settle()
    expect(screen.getByRole('alert').textContent).toContain('Spyglass still needs an AI engine.')
    expect(screen.getByRole('button', { name: MAKE })).toBeEnabled()
  })

  it('loads the brief when another window made it meanwhile', async () => {
    const state = { today: answer(OLD), request: reply({ started: false, brief_coming: false }) }
    serve(state)
    render(<TodayPage />)
    await settle()
    state.today = answer(TODAY)
    fireEvent.click(screen.getByRole('button', { name: MAKE }))
    await settle()
    expect(screen.getByRole('heading', { level: 1 }).textContent).toMatch(/23 December/)
  })
})
