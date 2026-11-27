// Tests that the set-up page's buttons for steps 2 and 3 open the page's assistant and send its first
// message for the reader: "Start the interview" on Profile, "Choose sources" on Sources.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import { aThread, serveAgents } from '../assistant/agentTestKit'
import { PageAgentPanel } from '../assistant/PageAgentPanel'
import { getPageAgentState, resetPageAgentState } from '../assistant/pageAgentStore'
import { SetupPage } from './SetupPage'
import type { SetupState } from './setupApi'

const ENGINE_DONE: SetupState = { assistant_engine: true, judging_engine: true, profile: false, sources: false, ready: false, missing: ['profile', 'sources'] }

beforeEach(() => {
  resetPageAgentState()
  window.history.replaceState(null, '', '/#/today')
})

afterEach(() => {
  cleanup()
  setFetchForTesting(null)
})

describe('SetupPage opens the assistants', () => {
  it('opens Profile with its panel open and sends "Help me set up my profile."', async () => {
    const service = serveAgents({ thread: aThread('profile') })
    render(<SetupPage state={ENGINE_DONE} />)
    fireEvent.click(screen.getByRole('button', { name: 'Start the interview' }))
    expect(window.location.hash).toBe('#/profile')
    expect(getPageAgentState().open.profile).toBe(true)
    cleanup()
    render(<PageAgentPanel page="profile" />)
    await waitFor(() => expect(service.lastMessage()).toEqual({ content: 'Help me set up my profile.', attachment_ids: [] }))
    expect(getPageAgentState().queued).toBeNull()
  })

  it('opens Sources with its panel open and sends "Propose sources from my profile."', async () => {
    const service = serveAgents({ thread: aThread('sources') })
    render(<SetupPage state={ENGINE_DONE} />)
    fireEvent.click(screen.getByRole('button', { name: 'Choose sources' }))
    expect(window.location.hash).toBe('#/following')
    expect(getPageAgentState().open.sources).toBe(true)
    cleanup()
    render(<PageAgentPanel page="sources" />)
    await waitFor(() => expect(service.lastMessage()).toEqual({ content: 'Propose sources from my profile.', attachment_ids: [] }))
  })

  it('does not hand a message queued for Profile to the Sources panel', async () => {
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
