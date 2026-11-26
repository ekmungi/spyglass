// Tests for the set-up page a new, empty Spyglass shows on Today: the wording and order of the four
// steps, which buttons are on, where each button goes, and what Today shows once set-up is finished
// (a "Collecting and judging" notice, then the brief). The service's answers are mocked.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import type { TodayResponse } from '../api/types'
import { clearResourceCache } from '../hooks/useResource'
import { buildBrief } from '../mock/brief'
import { buildItems } from '../mock/items'
import { TodayPage } from '../pages/TodayPage'
import { CollectingNotice, COLLECTING_POLL_MS } from './CollectingNotice'
import { SetupPage } from './SetupPage'
import { getSetup, setupStepStates, type SetupState } from './setupApi'

const NOT_STARTED: SetupState = {
  assistant_engine: false,
  judging_engine: false,
  profile: false,
  sources: false,
  ready: false,
  missing: ['engine', 'profile', 'sources'],
}
const ENGINE_DONE: SetupState = { ...NOT_STARTED, assistant_engine: true, judging_engine: true, missing: ['profile', 'sources'] }
const READY: SetupState = { assistant_engine: true, judging_engine: true, profile: true, sources: true, ready: true, missing: [] }

beforeEach(() => {
  clearResourceCache()
  window.history.replaceState(null, '', '/#/today')
})

afterEach(() => {
  cleanup()
  setFetchForTesting(null)
})

describe('setupStepStates', () => {
  it('marks the first missing step as the current one and the later ones as waiting', () => {
    expect(setupStepStates(NOT_STARTED)).toEqual(['current', 'waiting', 'waiting', 'waiting'])
    expect(setupStepStates(ENGINE_DONE)).toEqual(['done', 'current', 'waiting', 'waiting'])
  })

  it('counts the engine as done only when both the assistant and the judging engine are set', () => {
    const onlyAssistant: SetupState = { ...NOT_STARTED, assistant_engine: true, missing: ['engine', 'profile', 'sources'] }
    expect(setupStepStates(onlyAssistant)[0]).toBe('current')
  })

  it('shows a later step as done when it is not missing, even if an earlier one is', () => {
    const noProfile: SetupState = { ...READY, ready: false, profile: false, missing: ['profile'] }
    expect(setupStepStates(noProfile)).toEqual(['done', 'current', 'done', 'waiting'])
  })
})

describe('getSetup', () => {
  it('reads the set-up state from the service', async () => {
    setFetchForTesting(async (url) => new Response(JSON.stringify(url.endsWith('/setup') ? ENGINE_DONE : {}), { status: 200 }))
    expect(await getSetup()).toEqual(ENGINE_DONE)
  })

  it('answers null when this copy of the service does not offer set-up yet', async () => {
    setFetchForTesting(async () => new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 }))
    expect(await getSetup()).toBeNull()
  })
})

describe('SetupPage', () => {
  it('shows the title, the lead and the four steps in order, in the mock-up wording', () => {
    render(<SetupPage state={NOT_STARTED} />)
    expect(screen.getByRole('heading', { level: 1, name: 'Set up Spyglass' })).toBeInTheDocument()
    expect(screen.getByText(/Spyglass is empty\. It collects nothing and judges nothing until the three steps below are done/)).toBeInTheDocument()
    const steps = screen.getAllByRole('listitem')
    expect(steps).toHaveLength(4)
    const names = ['Set up the AI', 'Introduce yourself', 'Choose where your material comes from', 'Your first brief']
    names.forEach((name, index) => expect(within(steps[index]).getByText(name, { selector: 'span' })).toBeInTheDocument())
    expect(within(steps[0]).getByText(/the assistant that helps you on every page, and the daily judging/)).toBeInTheDocument()
    expect(within(steps[1]).getByText(/The assistant interviews you/)).toBeInTheDocument()
    expect(within(steps[2]).getByText(/The assistant proposes sources to read/)).toBeInTheDocument()
    expect(within(steps[3]).getByText(/It starts by itself when step 3 is done/)).toBeInTheDocument()
    steps.forEach((step) => expect(within(step).getByText('What you do:')).toBeInTheDocument())
  })

  it('says where each step stands', () => {
    const { rerender } = render(<SetupPage state={NOT_STARTED} />)
    const states = () => screen.getAllByRole('listitem').map((step) => within(step).getByTestId('setup-state').textContent)
    expect(states()).toEqual(['Not set', 'After step 1', 'After step 2', 'After step 3'])
    rerender(<SetupPage state={ENGINE_DONE} />)
    expect(states()).toEqual(['Done', 'Not started', 'After step 2', 'After step 3'])
  })

  it('gives step 1 the primary button and switches steps 2 and 3 off until the engine is set', () => {
    render(<SetupPage state={NOT_STARTED} />)
    const ai = screen.getByRole('button', { name: 'Set up the AI' })
    expect(ai).toBeEnabled()
    expect(ai).toHaveClass('r-btn--primary')
    expect(screen.getByRole('button', { name: 'Start the interview' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Choose sources' })).toBeDisabled()
    // The last step has no button.
    expect(within(screen.getAllByRole('listitem')[3]).queryByRole('button')).toBeNull()
  })

  it('moves the primary button to step 2 once the engine is set, and keeps step 3 off until the profile is done', () => {
    render(<SetupPage state={ENGINE_DONE} />)
    expect(screen.getByRole('button', { name: 'Set up the AI' })).not.toHaveClass('r-btn--primary')
    expect(screen.getByRole('button', { name: 'Start the interview' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Start the interview' })).toHaveClass('r-btn--primary')
    expect(screen.getByRole('button', { name: 'Choose sources' })).toBeDisabled()
  })

  it('takes each button to its page', () => {
    const { rerender } = render(<SetupPage state={NOT_STARTED} />)
    fireEvent.click(screen.getByRole('button', { name: 'Set up the AI' }))
    expect(window.location.hash).toBe('#/settings?section=engines')
    rerender(<SetupPage state={ENGINE_DONE} />)
    fireEvent.click(screen.getByRole('button', { name: 'Start the interview' }))
    expect(window.location.hash).toBe('#/profile')
    rerender(<SetupPage state={{ ...ENGINE_DONE, profile: true, missing: ['sources'] }} />)
    fireEvent.click(screen.getByRole('button', { name: 'Choose sources' }))
    expect(window.location.hash).toBe('#/sources')
  })
})

/** Serve /setup from a function (so a test can change the answer) and /today with no brief. */
function serve(setup: () => SetupState | null, today: () => TodayResponse): string[] {
  const calls: string[] = []
  setFetchForTesting(async (url) => {
    calls.push(url)
    if (url.endsWith('/setup')) {
      const state = setup()
      return state ? new Response(JSON.stringify(state), { status: 200 }) : new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 })
    }
    if (url.endsWith('/today')) return new Response(JSON.stringify(today()), { status: 200 })
    return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 })
  })
  return calls
}

const NO_BRIEF: TodayResponse = { brief: null, days: [], status: {} }

describe('Today before set-up is finished', () => {
  it('shows the set-up page instead of "No brief yet today" while the service says it is not ready', async () => {
    serve(() => NOT_STARTED, () => NO_BRIEF)
    render(<TodayPage />)
    expect(await screen.findByRole('heading', { name: 'Set up Spyglass' })).toBeInTheDocument()
    expect(screen.queryByText('No brief yet today')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Compose now' })).toBeNull()
  })

  it('shows "Collecting and judging" when set-up finishes, then the brief once it exists', async () => {
    let setup = NOT_STARTED
    let today: TodayResponse = NO_BRIEF
    serve(() => setup, () => today)
    const { rerender } = render(<TodayPage active />)
    await screen.findByRole('heading', { name: 'Set up Spyglass' })
    // The reader finishes the steps elsewhere and comes back: Today is entered again.
    setup = READY
    rerender(<TodayPage active={false} />)
    rerender(<TodayPage active />)
    expect(await screen.findByText('Collecting and judging')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Set up Spyglass' })).toBeNull()
    expect(screen.queryByText('No brief yet today')).toBeNull()
    const brief = buildBrief(buildItems(), '2026-11-12')
    today = { brief, days: ['2026-11-12'], status: {} }
    await act(async () => rerender(<TodayPage active={false} />))
    await act(async () => rerender(<TodayPage active />))
    await waitFor(() => expect(screen.getByText('Top stories')).toBeInTheDocument())
    expect(screen.queryByText('Collecting and judging')).toBeNull()
  })

  it('leaves Today as it was when the service does not offer set-up (an older copy)', async () => {
    serve(() => null, () => NO_BRIEF)
    render(<TodayPage />)
    expect(await screen.findByText('No brief yet today')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Set up Spyglass' })).toBeNull()
  })

  it('shows the brief when one exists, whatever set-up says', async () => {
    const brief = buildBrief(buildItems(), '2026-11-12')
    serve(() => NOT_STARTED, () => ({ brief, days: ['2026-11-12'], status: {} }))
    render(<TodayPage />)
    await screen.findByText('Top stories')
    expect(screen.queryByRole('heading', { name: 'Set up Spyglass' })).toBeNull()
  })

  it('goes straight to "No brief yet today" for a ready service that has no brief', async () => {
    serve(() => READY, () => NO_BRIEF)
    render(<TodayPage />)
    expect(await screen.findByText('No brief yet today')).toBeInTheDocument()
    expect(screen.queryByText('Collecting and judging')).toBeNull()
  })
})

describe('CollectingNotice', () => {
  it('asks the page to look again every few seconds, and stops when it goes away', () => {
    vi.useFakeTimers()
    try {
      const poll = vi.fn()
      const { unmount } = render(<CollectingNotice onPoll={poll} />)
      expect(poll).not.toHaveBeenCalled()
      vi.advanceTimersByTime(COLLECTING_POLL_MS * 2)
      expect(poll).toHaveBeenCalledTimes(2)
      unmount()
      vi.advanceTimersByTime(COLLECTING_POLL_MS * 2)
      expect(poll).toHaveBeenCalledTimes(2)
    } finally {
      vi.useRealTimers()
    }
  })
})
