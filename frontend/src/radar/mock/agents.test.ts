// Tests for the sample-mode page agents: one conversation for each agent, an answer with a proposal,
// an upload, and an apply that returns the chosen items as steps.
import { beforeEach, describe, expect, it } from 'vitest'
import { mockFetch, resetMockState } from './index'

beforeEach(() => resetMockState())

const post = (path: string, body: unknown) => mockFetch(`/api/radar${path}`, { method: 'POST', body: JSON.stringify(body) })

describe('sample page agents', () => {
  it('keeps one conversation for each agent and starts a new one on request', async () => {
    const first = await (await post('/agents/profile/thread', {})).json()
    expect((await (await post('/agents/profile/thread', {})).json()).id).toBe(first.id)
    expect((await (await post('/agents/profile/thread', { new: true })).json()).id).not.toBe(first.id)
    expect((await post('/agents/nobody/thread', {})).status).toBe(404)
  })

  it('answers a message with steps, words and a proposal, then applies the chosen items', async () => {
    const thread = await (await post('/agents/sources/thread', {})).json()
    const stream = await (await post(`/agents/threads/${thread.id}/messages`, { content: 'hello', attachment_ids: [] })).text()
    expect(stream).toContain('"type":"step"')
    expect(stream).toContain('"type":"proposal"')
    expect(stream).toContain('"type":"done"')
    const stored = await (await mockFetch(`/api/radar/agents/threads/${thread.id}`)).json()
    const proposal = stored.messages[1].proposal
    const applied = await (await post(`/agents/proposals/${proposal.id}/apply`, { selected: [0] })).json()
    expect(applied.applied).toBe(true)
    expect(applied.steps).toHaveLength(1)
  })

  it('proposes sources grouped by area with their kinds from the Following assistant, and only text and leave-out lines from the Profile assistant', async () => {
    const proposalOf = async (agent: string) => {
      const thread = await (await post(`/agents/${agent}/thread`, { new: true })).json()
      await (await post(`/agents/threads/${thread.id}/messages`, { content: 'hello', attachment_ids: [] })).text()
      return (await (await mockFetch(`/api/radar/agents/threads/${thread.id}`)).json()).messages[1].proposal
    }
    const sources = await proposalOf('sources')
    expect(sources.groups.map((group: { label: string }) => group.label)).toEqual(['Medical imaging and robotics', 'AI in healthcare', 'General outlets'])
    expect(sources.groups[0].items[0].label).toMatch(/· (Authorities|Organisations|Research|News|Voices)$/)
    const profile = await proposalOf('profile')
    expect(profile.groups.map((group: { label: string }) => group.label)).toEqual(['Text about you', 'Leave out'])
    expect(JSON.stringify(profile)).not.toMatch(/section|topic/i)
  })
})
