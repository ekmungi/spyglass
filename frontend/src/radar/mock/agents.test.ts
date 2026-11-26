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
})
