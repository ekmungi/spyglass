// Tests for the assistant button at the top right of every page title, and for the shell showing the
// page assistant's panel beside the page it belongs to.
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import RadarApp from '../App'
import { aThread, json, serveAgents } from './agentTestKit'
import { getAssistState, setAssistOpen, setAssistTarget } from './assistStore'
import { BUTTON_LABEL, PageAssistantButton, PageTitle } from './PageAssistantButton'
import { getPageAgentState, resetPageAgentState, usePageAgentState, type PanelPage } from './pageAgentStore'
import { NO_AGENT_TEXT, PageAgentPanel } from './PageAgentPanel'
import { navigate } from '../router'

beforeEach(() => {
  resetPageAgentState()
  setAssistTarget(null)
  setAssistOpen('today', false)
  setAssistOpen('feed', false)
  setAssistOpen('reader', false)
})

afterEach(() => {
  cleanup()
  setFetchForTesting(null)
})

describe('PageTitle', () => {
  it.each(['profile', 'sources', 'settings', 'papers', 'help', 'today', 'feed'] as const)('puts the same button after the title on %s', (page) => {
    render(<PageTitle page={page}>A title</PageTitle>)
    const heading = screen.getByRole('heading', { level: 1, name: 'A title' })
    const button = screen.getByRole('button', { name: BUTTON_LABEL })
    expect(heading.nextElementSibling).toBe(button.closest('.r-tip') ?? button)
    expect(button).toHaveAttribute('aria-pressed', 'false')
  })
})

describe('PageAssistantButton', () => {
  it.each(['profile', 'sources', 'settings'] as const)('opens the agent panel of %s, and closes it on a second press', (page) => {
    render(<PageAssistantButton page={page} />)
    const button = screen.getByRole('button', { name: BUTTON_LABEL })
    fireEvent.click(button)
    expect(getPageAgentState().open[page]).toBe(true)
    expect(button).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(button)
    expect(getPageAgentState().open[page]).toBe(false)
  })

  it.each(['today', 'feed', 'reader'] as const)('opens the assistant of Today, the Feed and the reader on %s, not the page assistant', (surface) => {
    render(<PageAssistantButton page={surface} />)
    fireEvent.click(screen.getByRole('button', { name: BUTTON_LABEL }))
    expect(getAssistState().open[surface]).toBe(true)
    expect(Object.values(getPageAgentState().open).some(Boolean)).toBe(false)
  })

  it.each(['papers', 'help'] as const)('opens the panel with its one sentence on %s', (page) => {
    serveAgents()
    render(
      <>
        <PageAssistantButton page={page} />
        <PageAgentPanelWhenOpen page={page} />
      </>,
    )
    expect(screen.queryByText(NO_AGENT_TEXT)).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: BUTTON_LABEL }))
    expect(screen.getByText(NO_AGENT_TEXT)).toBeInTheDocument()
  })
})

/** The panel as the shell shows it: only while its page's flag is on. */
function PageAgentPanelWhenOpen({ page }: { page: PanelPage }) {
  const state = usePageAgentState()
  return state.open[page] ? <PageAgentPanel page={page} /> : null
}

describe('the shell', () => {
  beforeEach(() => {
    serveAgents({ thread: aThread('profile') })
    const fallback = (url: string) => (url.endsWith('/agents/profile/thread') ? json(aThread('profile')) : json({ detail: 'Not found' }, 404))
    setFetchForTesting(async (url) => fallback(url))
  })

  it('shows the panel beside the Profile page when its button is pressed, and not on another page', async () => {
    window.history.replaceState(null, '', '/#/profile')
    render(<RadarApp />)
    const button = await screen.findByRole('button', { name: BUTTON_LABEL }, { timeout: 4000 })
    expect(screen.queryByRole('complementary', { name: 'Assistant' })).toBeNull()
    fireEvent.click(button)
    const panel = await screen.findByRole('complementary', { name: 'Assistant' })
    expect(panel).toHaveTextContent('For the Profile page')
    expect(document.querySelector('.r-app')).toHaveAttribute('data-assistant', 'open')
    act(() => navigate({ name: 'help' }))
    await waitFor(() => expect(screen.queryByText('For the Profile page')).toBeNull())
  })
})
