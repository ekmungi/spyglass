// Tests for reading the stream of a page agent's answer: each kind of event, a malformed line,
// a stream that ends too early, a stop, and a refused request (409 when no AI engine is set up).
import { afterEach, describe, expect, it } from 'vitest'
import { ApiError } from '../api/errors'
import { setFetchForTesting } from '../api/transport'
import { aProposal, aStep, json, sse } from './agentTestKit'
import { parseAgentEvent, streamAgentMessage, type AgentStreamEvent } from './agentStream'

afterEach(() => setFetchForTesting(null))

const body = { content: 'hello', attachment_ids: [] }

/** Run one send against a fixed answer and collect what arrived. */
async function run(answer: () => Response) {
  setFetchForTesting(async () => answer())
  const events: AgentStreamEvent[] = []
  const outcome = await streamAgentMessage(5, body, (event) => events.push(event))
  return { events, outcome }
}

describe('parseAgentEvent', () => {
  it('reads each kind of event', () => {
    expect(parseAgentEvent('{"type":"delta","text":"Hi"}')).toEqual({ type: 'delta', text: 'Hi' })
    expect(parseAgentEvent(JSON.stringify({ type: 'step', step: aStep() }))).toMatchObject({ type: 'step', step: { label: 'Added the feed' } })
    expect(parseAgentEvent(JSON.stringify({ type: 'proposal', proposal: aProposal() }))).toMatchObject({ type: 'proposal', proposal: { id: 7 } })
    expect(parseAgentEvent('{"type":"error","message":"Stopped."}')).toEqual({ type: 'error', message: 'Stopped.' })
    expect(parseAgentEvent('{"type":"done","message_id":9}')).toEqual({ type: 'done', message_id: 9 })
  })

  it('ignores a step without a label and a proposal without groups or with a chip that has no index', () => {
    expect(parseAgentEvent(JSON.stringify({ type: 'step', step: { action: 'x', ok: true } }))).toBeNull()
    expect(parseAgentEvent(JSON.stringify({ type: 'proposal', proposal: { ...aProposal(), groups: undefined } }))).toBeNull()
    expect(parseAgentEvent(JSON.stringify({ type: 'proposal', proposal: { ...aProposal(), groups: [] } }))).toBeNull()
    const noIndex = { ...aProposal(), groups: [{ label: 'Feeds', items: [{ label: 'A feed', selected: true }] }] }
    expect(parseAgentEvent(JSON.stringify({ type: 'proposal', proposal: noIndex }))).toBeNull()
  })

  it('fills the optional parts of a valid step', () => {
    expect(parseAgentEvent(JSON.stringify({ type: 'step', step: { label: 'Read the page' } }))).toEqual({
      type: 'step',
      step: { action: '', label: 'Read the page', detail: null, ok: true, refused: false, writes: false },
    })
  })

  it('gives null for anything it does not know or cannot read', () => {
    expect(parseAgentEvent('not json')).toBeNull()
    expect(parseAgentEvent('{"type":"mystery"}')).toBeNull()
    expect(parseAgentEvent('{"type":"step"}')).toBeNull()
  })
})

describe('streamAgentMessage', () => {
  it('delivers steps, words and a proposal in order and ends with done', async () => {
    const { events, outcome } = await run(() =>
      sse([{ type: 'step', step: aStep() }, { type: 'delta', text: 'Done. ' }, { type: 'proposal', proposal: aProposal() }, { type: 'done', message_id: 3 }]),
    )
    expect(outcome).toBe('done')
    expect(events.map((event) => event.type)).toEqual(['step', 'delta', 'proposal', 'done'])
  })

  it('stops at an error event and ignores what follows it', async () => {
    const { events, outcome } = await run(() => sse([{ type: 'error', message: 'No.' }, { type: 'delta', text: 'late' }]))
    expect(outcome).toBe('error')
    expect(events).toEqual([{ type: 'error', message: 'No.' }])
  })

  it('reports a stream that ends before done as an interrupted answer', async () => {
    const { events, outcome } = await run(() => sse([{ type: 'delta', text: 'Half' }]))
    expect(outcome).toBe('error')
    expect(events[events.length - 1]).toEqual({ type: 'error', message: 'The answer was cut off before it finished.' })
  })

  it('throws the service sentence for a refused request', async () => {
    setFetchForTesting(async () => json({ detail: 'No AI engine is set up. Add one in Settings.' }, 409))
    const failure = await streamAgentMessage(5, body, () => undefined).catch((cause) => cause)
    expect(failure).toBeInstanceOf(ApiError)
    expect((failure as ApiError).status).toBe(409)
    expect((failure as ApiError).message).toBe('No AI engine is set up. Add one in Settings.')
  })

  it('returns aborted when the signal fires first', async () => {
    const controller = new AbortController()
    controller.abort()
    setFetchForTesting(async () => {
      throw new DOMException('aborted', 'AbortError')
    })
    expect(await streamAgentMessage(5, body, () => undefined, controller.signal)).toBe('aborted')
  })
})
