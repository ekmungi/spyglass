// Tests for the set-up page a new, empty Spyglass shows on Today: the wording and order of the three
// steps, which buttons are on, where each button goes, and what Today shows once set-up is finished
// (a "Collecting and judging" notice, then the brief). The service's answers are mocked.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import type { BriefDoc, TodayResponse } from '../api/types'
import { clearResourceCache } from '../hooks/useResource'
import { buildBrief } from '../mock/brief'
import { buildItems } from '../mock/items'
import { TodayPage } from '../pages/TodayPage'
import { COLLECTING_COMPOSE_AFTER_MS, COLLECTING_POLL_MS, CollectingNotice } from './CollectingNotice'
import { SetupPage } from './SetupPage'
import { getSetup, isStepDisabled, setupStepStates, STEP_COUNT, type SetupState } from './setupApi'

const NOT_STARTED: SetupState = {
  assistant_engine: false,
  judging_engine: false,
  introduced: false,
  areas: false,
  profile: false,
  sources: false,
  ready: false,
  missing: ['engine', 'introduction', 'areas', 'sources'],
}
const ENGINE_DONE: SetupState = { ...NOT_STARTED, assistant_engine: true, judging_engine: true, missing: ['introduction', 'areas', 'sources'] }
const INTRODUCED: SetupState = { ...ENGINE_DONE, introduced: true, missing: ['areas', 'sources'] }
const HAS_AREAS: SetupState = { ...INTRODUCED, areas: true, profile: true, missing: ['sources'] }
/** The assistant has an engine and the daily judging has none yet. */
const HALF_ENGINE: SetupState = { ...NOT_STARTED, assistant_engine: true, missing: ['engine', 'introduction', 'areas', 'sources'] }
const READY: SetupState = {
  assistant_engine: true,
  judging_engine: true,
  introduced: true,
  areas: true,
  profile: true,
  sources: true,
  ready: true,
  missing: [],
}

beforeEach(() => {
  clearResourceCache()
  window.history.replaceState(null, '', '/#/today')
})

afterEach(() => {
  cleanup()
  setFetchForTesting(null)
})

describe('setupStepStates', () => {
  it('has three steps', () => {
    expect(STEP_COUNT).toBe(3)
  })

  it('marks the first step still to do as the current one and every later one as waiting', () => {
    expect(setupStepStates(NOT_STARTED)).toEqual(['current', 'waiting', 'waiting'])
    expect(setupStepStates(ENGINE_DONE)).toEqual(['done', 'current', 'waiting'])
    expect(setupStepStates(INTRODUCED)).toEqual(['done', 'done', 'current'])
    expect(setupStepStates(HAS_AREAS)).toEqual(['done', 'done', 'current'])
  })

  it('finishes step 3 only when both the areas and the sources are there', () => {
    expect(setupStepStates(READY)).toEqual(['done', 'done', 'done'])
    expect(setupStepStates({ ...INTRODUCED, sources: true })).toEqual(['done', 'done', 'current'])
  })

  it('counts step 1 as done only when both the assistant and the judging engine are set, and opens step 2 as soon as the assistant works', () => {
    expect(setupStepStates(HALF_ENGINE)).toEqual(['current', 'open', 'waiting'])
    expect(setupStepStates({ ...HALF_ENGINE, introduced: true })).toEqual(['current', 'done', 'open'])
    expect(setupStepStates({ ...HALF_ENGINE, introduced: true, areas: true })).toEqual(['current', 'done', 'open'])
  })

  it('shows a later step as done when its own part is done, even if an earlier step is not', () => {
    const noIntroduction: SetupState = { ...READY, ready: false, introduced: false, profile: false, missing: ['introduction'] }
    expect(setupStepStates(noIntroduction)).toEqual(['done', 'current', 'done'])
  })
})

describe('isStepDisabled', () => {
  it('opens a step when the assistant works and the step before it, from step 2 onward, is done', () => {
    const off = (state: SetupState) => [1, 2].map((index) => isStepDisabled(index, state))
    expect(off(NOT_STARTED)).toEqual([true, true])
    expect(off(ENGINE_DONE)).toEqual([false, true])
    expect(off(INTRODUCED)).toEqual([false, false])
    expect(off(HAS_AREAS)).toEqual([false, false])
  })

  it('never lets the judging engine block steps 2 and 3 once the assistant works', () => {
    const off = (state: SetupState) => [1, 2].map((index) => isStepDisabled(index, state))
    expect(off(HALF_ENGINE)).toEqual([false, true])
    expect(off({ ...HALF_ENGINE, introduced: true })).toEqual([false, false])
  })

  it('never switches the first step off', () => {
    expect(isStepDisabled(0, NOT_STARTED)).toBe(false)
  })

  it('keeps steps 2 and 3 off while the assistant has no engine, even when the judging engine works', () => {
    const judgingOnly: SetupState = { ...NOT_STARTED, judging_engine: true }
    expect([1, 2].map((index) => isStepDisabled(index, judgingOnly))).toEqual([true, true])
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
  it('shows the title, the lead and the three steps in order', () => {
    render(<SetupPage state={NOT_STARTED} />)
    expect(screen.getByRole('heading', { level: 1, name: 'Set up Spyglass' })).toBeInTheDocument()
    expect(
      screen.getByText(
        'Spyglass is empty. It collects nothing and judges nothing until the three steps below are done. They take about ten minutes, and you can change everything later.',
      ),
    ).toBeInTheDocument()
    const steps = screen.getAllByRole('listitem')
    expect(steps).toHaveLength(3)
    const names = ['Set up the AI', 'Introduce yourself', 'Choose what you follow']
    names.forEach((name, index) => expect(within(steps[index]).getByText(name, { selector: 'span' })).toBeInTheDocument())
    expect(within(steps[0]).getByText(/the assistant that helps you on every page, and the daily judging/)).toBeInTheDocument()
    expect(within(steps[1]).getByText(/The assistant asks you once who you are: what you do, which fields you work in and how well you know them/)).toBeInTheDocument()
    expect(within(steps[1]).getByText(/answer in your own words, correct the draft, and save it\./)).toBeInTheDocument()
    expect(within(steps[2]).getByText(/An area of interest is a broad field you want to keep up with/)).toBeInTheDocument()
    expect(within(steps[2]).getByText(/checks that Spyglass can read every one before it offers it/)).toBeInTheDocument()
    expect(within(steps[2]).getByText(/choose your areas, then the sources for them\. The assistant suggests both, and you change what does not fit\./)).toBeInTheDocument()
    steps.forEach((step) => expect(within(step).getByText('What you do:')).toBeInTheDocument())
  })

  it('says under the list, outside the steps, that the first brief is made by itself', () => {
    render(<SetupPage state={NOT_STARTED} />)
    const after = screen.getByTestId('setup-after')
    expect(after).toHaveTextContent('Spyglass makes your first brief by itself when the three steps are done.')
    expect(after).toHaveClass('r-meta')
    expect(screen.getAllByRole('listitem').some((step) => step.contains(after))).toBe(false)
  })

  it('does not use the words section or topic anywhere on the page', () => {
    render(<SetupPage state={NOT_STARTED} />)
    expect(screen.getByRole('region', { name: 'Set up Spyglass' }).textContent).not.toMatch(/\b(section|topic)s?\b/i)
  })

  it('says where each step stands', () => {
    const { rerender } = render(<SetupPage state={NOT_STARTED} />)
    const states = () => screen.getAllByRole('listitem').map((step) => within(step).getByTestId('setup-state').textContent)
    expect(states()).toEqual(['Not set', 'After step 1', 'After step 2'])
    rerender(<SetupPage state={ENGINE_DONE} />)
    expect(states()).toEqual(['Done', 'Not started', 'After step 2'])
    rerender(<SetupPage state={INTRODUCED} />)
    expect(states()).toEqual(['Done', 'Done', 'Not started'])
    rerender(<SetupPage state={HAS_AREAS} />)
    expect(states()).toEqual(['Done', 'Done', 'Sources still to choose'])
    rerender(<SetupPage state={READY} />)
    expect(states()).toEqual(['Done', 'Done', 'Done'])
  })

  it('shows the two parts of step 3 with their own state', () => {
    const { rerender } = render(<SetupPage state={INTRODUCED} />)
    const parts = () => screen.getAllByTestId('setup-part').map((part) => part.textContent)
    expect(screen.getAllByTestId('setup-part')).toHaveLength(2)
    expect(parts()).toEqual(['Your areas of interestNot yet', 'Sources for your areasNot yet'])
    rerender(<SetupPage state={HAS_AREAS} />)
    expect(parts()).toEqual(['Your areas of interestDone', 'Sources for your areasNot yet'])
    rerender(<SetupPage state={READY} />)
    expect(parts()).toEqual(['Your areas of interestDone', 'Sources for your areasDone'])
    const steps = screen.getAllByRole('listitem')
    screen.getAllByTestId('setup-part').forEach((part) => expect(steps[2].contains(part)).toBe(true))
  })

  it('marks a finished part with the same check circle as a finished step', () => {
    const { rerender } = render(<SetupPage state={INTRODUCED} />)
    const [areas] = screen.getAllByTestId('setup-part')
    expect(areas.querySelector('.r-setup__check')).toBeNull()
    rerender(<SetupPage state={HAS_AREAS} />)
    const [areasDone, sourcesOpen] = screen.getAllByTestId('setup-part')
    const check = areasDone.querySelector('.r-setup__check')
    expect(check).not.toBeNull()
    expect(check?.querySelector('svg')).not.toBeNull()
    expect(check).toHaveAttribute('aria-hidden', 'true')
    expect(sourcesOpen.querySelector('.r-setup__check')).toBeNull()
  })

  it('marks a finished step with a check circle beside the word "Done", and no other step with one', () => {
    const { rerender } = render(<SetupPage state={NOT_STARTED} />)
    expect(screen.queryByTestId('setup-check')).toBeNull()
    rerender(<SetupPage state={ENGINE_DONE} />)
    const steps = screen.getAllByRole('listitem')
    const state = within(steps[0]).getByTestId('setup-state')
    const check = within(state).getByTestId('setup-check')
    expect(check.querySelector('svg')).not.toBeNull()
    expect(check).toHaveAttribute('aria-hidden', 'true')
    expect(state).toHaveTextContent('Done')
    expect(screen.getAllByTestId('setup-check')).toHaveLength(1)
    expect(within(steps[1]).queryByTestId('setup-check')).toBeNull()
  })

  it('paints the check circle with the green fill token and a white check in both themes, and adds no colour value of its own', () => {
    const css = readFileSync(resolve(__dirname, 'setup.css'), 'utf8')
    const rule = /\.r-setup__check\s*\{([^}]*)\}/.exec(css)?.[1] ?? ''
    expect(rule).toContain('background: var(--ok-fill)')
    expect(rule).toContain('color: var(--on-ok-fill)')
    expect(rule).toContain('border-radius: 50%')
    expect(css).not.toMatch(/#[0-9a-f]{3,8}\b/i)
    // The check is white in the light theme and in both places that define the dark theme.
    const tokens = readFileSync(resolve(__dirname, '../ui/tokens.css'), 'utf8')
    expect(tokens.match(/--on-ok-fill:\s*#ffffff/g)).toHaveLength(3)
    expect(tokens.match(/--ok-fill:\s*#[0-9a-f]{6}/g)).toHaveLength(3)
  })

  it('says what is left when the assistant works but the judging engine does not', () => {
    const half: SetupState = { ...NOT_STARTED, assistant_engine: true, judging_engine: false }
    render(<SetupPage state={half} />)
    const first = screen.getAllByRole('listitem')[0]
    expect(within(first).getByTestId('setup-state')).toHaveTextContent(
      'The assistant works. The daily judging still needs an engine that can judge.',
    )
  })

  it('lets the reader start step 2 while only the assistant has an engine, and keeps the primary button on step 1', () => {
    render(<SetupPage state={HALF_ENGINE} />)
    expect(screen.getByRole('button', { name: 'Set up the AI' })).toHaveClass('r-btn--primary')
    const interview = screen.getByRole('button', { name: 'Introduce yourself' })
    expect(interview).toBeEnabled()
    expect(interview).not.toHaveClass('r-btn--primary')
    expect(within(screen.getAllByRole('listitem')[1]).getByTestId('setup-state')).toHaveTextContent('Not started')
    expect(screen.getByRole('button', { name: 'Choose areas' })).toBeDisabled()
    expect(within(screen.getAllByRole('listitem')[0]).queryByTestId('setup-check')).toBeNull()
  })

  it('gives step 1 the primary button and switches the other steps off until the steps before them are done', () => {
    render(<SetupPage state={NOT_STARTED} />)
    const ai = screen.getByRole('button', { name: 'Set up the AI' })
    expect(ai).toBeEnabled()
    expect(ai).toHaveClass('r-btn--primary')
    expect(screen.getByRole('button', { name: 'Introduce yourself' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Choose areas' })).toBeDisabled()
    expect(screen.getAllByRole('button')).toHaveLength(3)
  })

  it('moves the primary button to the next step as each step is done, and opens only the steps reached', () => {
    const { rerender } = render(<SetupPage state={ENGINE_DONE} />)
    expect(screen.getByRole('button', { name: 'Set up the AI' })).not.toHaveClass('r-btn--primary')
    expect(screen.getByRole('button', { name: 'Introduce yourself' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Introduce yourself' })).toHaveClass('r-btn--primary')
    expect(screen.getByRole('button', { name: 'Choose areas' })).toBeDisabled()
    rerender(<SetupPage state={INTRODUCED} />)
    expect(screen.getByRole('button', { name: 'Choose areas' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Choose areas' })).toHaveClass('r-btn--primary')
  })

  it('names the button of step 3 Choose areas until an area exists and Find sources after', () => {
    const { rerender } = render(<SetupPage state={INTRODUCED} />)
    expect(screen.queryByRole('button', { name: 'Find sources' })).toBeNull()
    rerender(<SetupPage state={HAS_AREAS} />)
    expect(screen.queryByRole('button', { name: 'Choose areas' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Find sources' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Find sources' })).toHaveClass('r-btn--primary')
  })

  it('keeps steps 2 and 3 off while the assistant has no engine', () => {
    const none: SetupState = { ...READY, assistant_engine: false, ready: false, missing: ['engine'] }
    render(<SetupPage state={none} />)
    expect(screen.getByRole('button', { name: 'Introduce yourself' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Set up the AI' })).toBeEnabled()
  })

  it('takes each button to its page', () => {
    const { rerender } = render(<SetupPage state={NOT_STARTED} />)
    fireEvent.click(screen.getByRole('button', { name: 'Set up the AI' }))
    expect(window.location.hash).toBe('#/settings?section=engines')
    rerender(<SetupPage state={ENGINE_DONE} />)
    fireEvent.click(screen.getByRole('button', { name: 'Introduce yourself' }))
    expect(window.location.hash).toBe('#/profile')
    rerender(<SetupPage state={INTRODUCED} />)
    fireEvent.click(screen.getByRole('button', { name: 'Choose areas' }))
    expect(window.location.hash).toBe('#/following')
    window.history.replaceState(null, '', '/#/today')
    rerender(<SetupPage state={HAS_AREAS} />)
    fireEvent.click(screen.getByRole('button', { name: 'Find sources' }))
    expect(window.location.hash).toBe('#/following')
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

/** Serve /status (the running flag) and /briefs/generate for the notice's own calls. */
function serveStatus(running: boolean, generated?: BriefDoc): string[] {
  const calls: string[] = []
  setFetchForTesting(async (url, init) => {
    calls.push(`${init?.method ?? 'GET'} ${url}`)
    if (url.endsWith('/status')) return new Response(JSON.stringify({ cycle_running: running }), { status: 200 })
    if (url.endsWith('/briefs/generate') && generated) return new Response(JSON.stringify(generated), { status: 200 })
    return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 })
  })
  return calls
}

describe('CollectingNotice', () => {
  afterEach(() => vi.useRealTimers())

  it('asks the page to look again every few seconds, and stops when it goes away', () => {
    vi.useFakeTimers()
    serveStatus(true)
    const poll = vi.fn()
    const { unmount } = render(<CollectingNotice active onPoll={poll} onComposed={() => {}} />)
    expect(poll).not.toHaveBeenCalled()
    vi.advanceTimersByTime(COLLECTING_POLL_MS * 2)
    expect(poll).toHaveBeenCalledTimes(2)
    unmount()
    vi.advanceTimersByTime(COLLECTING_POLL_MS * 2)
    expect(poll).toHaveBeenCalledTimes(2)
  })

  it('does not poll while the page is not active', () => {
    vi.useFakeTimers()
    const calls = serveStatus(true)
    const poll = vi.fn()
    render(<CollectingNotice active={false} onPoll={poll} onComposed={() => {}} />)
    vi.advanceTimersByTime(COLLECTING_COMPOSE_AFTER_MS * 2)
    expect(poll).not.toHaveBeenCalled()
    expect(calls).toHaveLength(0)
  })

  it('offers Compose now after about thirty seconds, and composes on a click', async () => {
    vi.useFakeTimers()
    const brief = buildBrief(buildItems(), '2026-11-12')
    const calls = serveStatus(true, brief)
    const onComposed = vi.fn()
    render(<CollectingNotice active onPoll={() => {}} onComposed={onComposed} />)
    expect(screen.queryByRole('button', { name: 'Compose now' })).toBeNull()
    await act(async () => {
      await vi.advanceTimersByTimeAsync(COLLECTING_COMPOSE_AFTER_MS)
    })
    const button = screen.getByRole('button', { name: 'Compose now' })
    expect(screen.getByText('Collecting and judging')).toBeInTheDocument()
    await act(async () => {
      fireEvent.click(button)
      await vi.advanceTimersByTimeAsync(10)
    })
    expect(calls).toContain('POST /api/radar/briefs/generate')
    expect(onComposed).toHaveBeenCalledWith(brief)
  })

  it('offers Compose now sooner when the service says no collection is running', async () => {
    vi.useFakeTimers()
    serveStatus(false)
    render(<CollectingNotice active onPoll={() => {}} onComposed={() => {}} />)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(COLLECTING_POLL_MS + 50)
    })
    expect(screen.getByRole('button', { name: 'Compose now' })).toBeInTheDocument()
  })

  it('keeps waiting without a button while the service says a collection is running', async () => {
    vi.useFakeTimers()
    serveStatus(true)
    render(<CollectingNotice active onPoll={() => {}} onComposed={() => {}} />)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(COLLECTING_POLL_MS * 2 + 50)
    })
    expect(screen.queryByRole('button', { name: 'Compose now' })).toBeNull()
  })

  it('shows the reason when composing is refused', async () => {
    vi.useFakeTimers()
    setFetchForTesting(async (url) => {
      if (url.endsWith('/briefs/generate')) return new Response(JSON.stringify({ detail: 'Nothing has been collected yet.' }), { status: 409 })
      return new Response(JSON.stringify({ cycle_running: false }), { status: 200 })
    })
    render(<CollectingNotice active onPoll={() => {}} onComposed={() => {}} />)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(COLLECTING_POLL_MS + 50)
    })
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Compose now' }))
      await vi.advanceTimersByTimeAsync(10)
    })
    expect(screen.getByRole('alert')).toHaveTextContent('Nothing has been collected yet.')
  })
})

describe('Today after set-up: the notice does not come back', () => {
  afterEach(() => vi.useRealTimers())

  it('does not show the notice again when a later day has no brief yet', async () => {
    let setup = NOT_STARTED
    let today: TodayResponse = NO_BRIEF
    serve(() => setup, () => today)
    const { rerender } = render(<TodayPage active />)
    await screen.findByRole('heading', { name: 'Set up Spyglass' })
    setup = READY
    await act(async () => rerender(<TodayPage active={false} />))
    await act(async () => rerender(<TodayPage active />))
    await screen.findByText('Collecting and judging')
    // The first brief arrives and is shown.
    today = { brief: buildBrief(buildItems(), '2026-11-12'), days: ['2026-11-12'], status: {} }
    await act(async () => rerender(<TodayPage active={false} />))
    await act(async () => rerender(<TodayPage active />))
    await screen.findByText('Top stories')
    // Next day: the service has no brief yet. The page is an ordinary empty Today, not the notice.
    today = NO_BRIEF
    await act(async () => rerender(<TodayPage active={false} />))
    await act(async () => rerender(<TodayPage active />))
    expect(await screen.findByText('No brief yet today')).toBeInTheDocument()
    expect(screen.queryByText('Collecting and judging')).toBeNull()
  })

  it('shows the set-up page again when set-up stops being ready before the first brief exists', async () => {
    let setup = NOT_STARTED
    serve(() => setup, () => NO_BRIEF)
    const { rerender } = render(<TodayPage active />)
    await screen.findByRole('heading', { name: 'Set up Spyglass' })
    setup = READY
    await act(async () => rerender(<TodayPage active={false} />))
    await act(async () => rerender(<TodayPage active />))
    await screen.findByText('Collecting and judging')
    // The reader removes every source the same day: set-up is not ready any more.
    setup = { ...READY, sources: false, ready: false, missing: ['sources'] }
    await act(async () => rerender(<TodayPage active={false} />))
    await act(async () => rerender(<TodayPage active />))
    expect(await screen.findByRole('heading', { name: 'Set up Spyglass' })).toBeInTheDocument()
    expect(screen.queryByText('Collecting and judging')).toBeNull()
  })

  it('drops the notice when the local day changes before any brief has arrived', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 10, 12, 23, 50) })
    let setup = NOT_STARTED
    serve(() => setup, () => NO_BRIEF)
    const { rerender } = render(<TodayPage active />)
    await screen.findByRole('heading', { name: 'Set up Spyglass' })
    setup = READY
    await act(async () => rerender(<TodayPage active={false} />))
    await act(async () => rerender(<TodayPage active />))
    await screen.findByText('Collecting and judging')
    vi.setSystemTime(new Date(2026, 10, 13, 8, 0))
    await act(async () => rerender(<TodayPage active={false} />))
    await act(async () => rerender(<TodayPage active />))
    expect(await screen.findByText('No brief yet today')).toBeInTheDocument()
    expect(screen.queryByText('Collecting and judging')).toBeNull()
  })
})
