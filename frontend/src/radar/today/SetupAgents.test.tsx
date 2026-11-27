// Tests that the set-up page's buttons open the page assistants: "Start the interview" on Profile with the
// interview, "Choose areas" on Following with its invitation to name areas, and "Find sources" on Following
// on a new conversation with the request to propose sources for the areas that have none.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import { aThread, serveAgents } from '../assistant/agentTestKit'
import { PageAgentPanel } from '../assistant/PageAgentPanel'
import { getPageAgentState, peekQueuedMessage, resetPageAgentState } from '../assistant/pageAgentStore'
import { SetupPage } from './SetupPage'
import type { SetupState } from './setupApi'

const ENGINE_DONE: SetupState = {
  assistant_engine: true,
  judging_engine: true,
  introduced: false,
  areas: false,
  profile: false,
  sources: false,
  ready: false,
  missing: ['introduction', 'areas', 'sources'],
}
const INTRODUCED: SetupState = { ...ENGINE_DONE, introduced: true, missing: ['areas', 'sources'] }
const HAS_AREAS: SetupState = { ...INTRODUCED, areas: true, profile: true, missing: ['sources'] }

beforeEach(() => {
  resetPageAgentState()
  window.history.replaceState(null, '', '/#/today')
})

afterEach(() => {
  cleanup()
  setFetchForTesting(null)
})

describe('SetupPage opens the assistants', () => {
  it('opens Profile with its panel open and sends the request to be interviewed', async () => {
    const service = serveAgents({ thread: aThread('profile') })
    render(<SetupPage state={ENGINE_DONE} />)
    fireEvent.click(screen.getByRole('button', { name: 'Start the interview' }))
    expect(window.location.hash).toBe('#/profile')
    expect(getPageAgentState().open.profile).toBe(true)
    cleanup()
    render(<PageAgentPanel page="profile" />)
    await waitFor(() => expect(service.lastMessage()).toEqual({ content: 'Help me introduce myself.', attachment_ids: [] }))
    expect(getPageAgentState().queued).toBeNull()
  })

  it('opens Following on a new conversation, sends nothing, and shows the invitation to name areas', async () => {
    const service = serveAgents({ thread: aThread('sources') })
    render(<SetupPage state={INTRODUCED} />)
    fireEvent.click(screen.getByRole('button', { name: 'Choose areas' }))
    expect(window.location.hash).toBe('#/following')
    expect(getPageAgentState().open.sources).toBe(true)
    // An empty first message that asks for a new conversation: the panel starts one and sends nothing.
    expect(peekQueuedMessage('sources')).toEqual({ content: '', fresh: true })
    cleanup()
    render(<PageAgentPanel page="sources" />)
    expect(await screen.findByText('Name the areas you want to follow, or ask me to suggest some.')).toBeInTheDocument()
    expect(service.lastMessage()).toBeNull()
    expect(getPageAgentState().queued).toBeNull()
  })

  it('opens Following on a new conversation with the request to propose sources for the areas that have none', async () => {
    const service = serveAgents({ thread: aThread('sources') })
    render(<SetupPage state={HAS_AREAS} />)
    fireEvent.click(screen.getByRole('button', { name: 'Find sources' }))
    expect(window.location.hash).toBe('#/following')
    expect(getPageAgentState().open.sources).toBe(true)
    expect(peekQueuedMessage('sources')).toEqual({ content: 'Propose sources for every area of mine that has none.', fresh: true })
    cleanup()
    render(<PageAgentPanel page="sources" />)
    await waitFor(() =>
      expect(service.lastMessage()).toEqual({ content: 'Propose sources for every area of mine that has none.', attachment_ids: [] }),
    )
  })

  it('does not hand a message queued for Profile to the Following panel', async () => {
    const service = serveAgents({ thread: aThread('sources') })
    render(<SetupPage state={ENGINE_DONE} />)
    fireEvent.click(screen.getByRole('button', { name: 'Start the interview' }))
    cleanup()
    render(<PageAgentPanel page="sources" />)
    await screen.findByLabelText('Message the assistant')
    expect(service.lastMessage()).toBeNull()
    expect(getPageAgentState().queued).not.toBeNull()
  })
})
