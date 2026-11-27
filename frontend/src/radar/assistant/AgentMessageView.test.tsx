// Tests for one turn of a page agent's conversation: after a proposal that added an area is applied,
// a button leads on to the search for sources, in a new conversation.
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AgentMessageView, FIND_SOURCES_FOR_AREAS } from './AgentMessageView'
import { aMessage, aProposal, aStep } from './agentTestKit'
import { getPageAgentState } from './pageAgentStore'
import type { UiAgentMessage } from './useAgentThread'

afterEach(cleanup)

/** An agent's turn that holds an applied proposal with the given steps. */
function applied(steps: ReturnType<typeof aStep>[]): UiAgentMessage {
  return { ...aMessage({ proposal: aProposal({ applied: true, applied_steps: steps }) }), key: 'm1', status: 'done' }
}

describe('AgentMessageView after an applied proposal', () => {
  it('offers the search for sources when the proposal added an area, and starts it in a new conversation', () => {
    render(<AgentMessageView message={applied([aStep({ action: 'profile_add_section', label: 'Added the area', detail: 'Cell chemistry' })])} onApply={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: FIND_SOURCES_FOR_AREAS }))
    expect(getPageAgentState().queued).toMatchObject({ page: 'sources', content: 'Propose sources for every area of mine that has none.', fresh: true })
  })

  it('offers nothing when no area was added, or when adding it did not work', () => {
    const { rerender } = render(<AgentMessageView message={applied([aStep({ action: 'sources_add_feed' })])} onApply={vi.fn()} />)
    expect(screen.queryByRole('button', { name: FIND_SOURCES_FOR_AREAS })).toBeNull()
    rerender(<AgentMessageView message={applied([aStep({ action: 'profile_add_section', ok: false })])} onApply={vi.fn()} />)
    expect(screen.queryByRole('button', { name: FIND_SOURCES_FOR_AREAS })).toBeNull()
  })
})
