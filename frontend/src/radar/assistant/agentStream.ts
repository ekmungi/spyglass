// The stream of one page-agent answer: the same server-sent framing as the assistant stream, with two
// more kinds of event (a step, a proposal). Aborting the signal stops the read.
import { ApiError, httpError, transportError } from '../api/errors'
import { createSseParser } from '../api/stream'
import { apiFetch } from '../api/transport'
import type { AgentProposal, AgentStep, OpenChoice } from './agentApi'
import { cleanProposal, cleanStep } from './agentShapes'

export type AgentStreamEvent =
  | { type: 'delta'; text: string }
  | { type: 'step'; step: AgentStep }
  | { type: 'proposal'; proposal: AgentProposal }
  | { type: 'error'; message: string }
  | { type: 'done'; message_id: number }

export interface AgentSendBody {
  content: string
  attachment_ids: number[]
  /** The reader's changes in the newest proposal that they have not applied, so the assistant builds on them. */
  open_proposal?: OpenChoice
}

/** 'done' when the answer finished, 'error' when the service sent an error sentence, 'aborted' when stopped. */
export type AgentStreamOutcome = 'done' | 'error' | 'aborted'

/** Turn one `data:` payload into an event; anything unknown or malformed gives null. */
export function parseAgentEvent(data: string): AgentStreamEvent | null {
  let value: unknown
  try {
    value = JSON.parse(data)
  } catch {
    return null
  }
  if (!value || typeof value !== 'object') return null
  const event = value as Record<string, unknown>
  if (event.type === 'delta' && typeof event.text === 'string') return { type: 'delta', text: event.text }
  // A step or a proposal that does not have the contract's shape is ignored, never passed on.
  if (event.type === 'step') {
    const step = cleanStep(event.step)
    return step ? { type: 'step', step } : null
  }
  if (event.type === 'proposal') {
    const proposal = cleanProposal(event.proposal)
    return proposal ? { type: 'proposal', proposal } : null
  }
  if (event.type === 'error') {
    return { type: 'error', message: typeof event.message === 'string' && event.message ? event.message : 'The assistant stopped with an error.' }
  }
  if (event.type === 'done') return { type: 'done', message_id: Number(event.message_id ?? 0) }
  return null
}

/**
 * Send a message to an agent's conversation and read the answer as it arrives. Resolves with how the
 * answer ended; rejects with an ApiError when the request itself failed (a 409 means no AI engine is set up).
 */
export async function streamAgentMessage(
  threadId: number,
  body: AgentSendBody,
  onEvent: (event: AgentStreamEvent) => void,
  signal?: AbortSignal,
): Promise<AgentStreamOutcome> {
  const path = `/agents/threads/${threadId}/messages`
  let response: Response
  try {
    response = await apiFetch(path, {
      method: 'POST',
      signal,
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify(body),
    })
  } catch (cause) {
    const error = transportError(cause, path)
    if (error.kind === 'aborted') return 'aborted'
    throw error
  }
  if (!response.ok) {
    const text = await response.text().catch(() => '')
    let parsed: unknown = text
    try {
      parsed = text ? JSON.parse(text) : null
    } catch {
      /* keep the raw text as the detail */
    }
    throw httpError(response.status, parsed, path)
  }
  if (!response.body) throw new ApiError('The assistant reply arrived without a body.', { status: response.status, kind: 'parse', path })

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  const parser = createSseParser<AgentStreamEvent>(parseAgentEvent)
  // One mutable holder, because the handler below assigns it from inside a closure.
  const end: { outcome: AgentStreamOutcome | null } = { outcome: null }
  const handle = (events: AgentStreamEvent[]) => {
    for (const event of events) {
      if (end.outcome) return // nothing after done or error counts
      if (event.type === 'done') end.outcome = 'done'
      if (event.type === 'error') end.outcome = 'error'
      onEvent(event)
    }
  }
  const onAbort = () => {
    reader.cancel().catch(() => undefined)
  }
  signal?.addEventListener('abort', onAbort)
  try {
    while (!end.outcome) {
      if (signal?.aborted) return 'aborted'
      const { done, value } = await reader.read()
      if (done) break
      handle(parser.push(decoder.decode(value, { stream: true })))
    }
    if (!end.outcome) {
      handle(parser.push(decoder.decode()))
      handle(parser.flush())
    }
  } catch (cause) {
    if (signal?.aborted) return 'aborted'
    onEvent({ type: 'error', message: cause instanceof Error ? cause.message : 'The connection dropped.' })
    return 'error'
  } finally {
    signal?.removeEventListener('abort', onAbort)
  }
  if (signal?.aborted && end.outcome !== 'done') return 'aborted'
  if (!end.outcome) {
    onEvent({ type: 'error', message: 'The answer was cut off before it finished.' })
    return 'error'
  }
  return end.outcome
}
