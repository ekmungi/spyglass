// Helpers for the page-agent tests: builders for the shapes of the agent contract and a fake service
// that answers the agent addresses. Not used by the app itself.
import { setFetchForTesting } from '../api/transport'
import type { AgentAttachment, AgentMessage, AgentProposal, AgentStep, AgentThread, ApplyResult, OpenChoice } from './agentApi'

/** A JSON answer. */
export const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

/** A stream answer: each object becomes one `data:` line. */
export function sse(events: object[]): Response {
  const body = events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join('')
  return new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
}

export const aStep = (over: Partial<AgentStep> = {}): AgentStep => ({
  action: 'add_feed',
  label: 'Added the feed',
  detail: 'Environment | The Guardian',
  ok: true,
  refused: false,
  writes: true,
  ...over,
})

export const aProposal = (over: Partial<AgentProposal> = {}): AgentProposal => ({
  id: 7,
  intro: 'There are two ways to follow this. Select what you want.',
  groups: [
    {
      label: 'Feeds to read',
      items: [
        { index: 0, label: 'FDA press announcements', detail: null, selected: true },
        { index: 1, label: 'FDA medical device recalls', detail: null, selected: false },
      ],
    },
    { label: 'Subjects to watch', items: [{ index: 2, label: '510(k) clearance', detail: 'A search on the topic', selected: true }] },
  ],
  button: 'Add to watch list',
  applied: false,
  applied_steps: [],
  ...over,
})

export const aMessage = (over: Partial<AgentMessage> = {}): AgentMessage => ({
  id: 1,
  role: 'assistant',
  content: '',
  attachments: [],
  steps: [],
  proposal: null,
  error: null,
  created_at: '2026-11-26T10:00:00Z',
  ...over,
})

export const aThread = (agent: string, messages: AgentMessage[] = []): AgentThread => ({ id: 5, agent, messages })

export interface FakeAgents {
  /** Every request the panel made, as "METHOD path". */
  calls: string[]
  /** The parsed body of the last message sent. */
  lastMessage: () => { content: string; attachment_ids: number[]; open_proposal?: OpenChoice } | null
}

export interface FakeAgentsOptions {
  thread?: AgentThread
  /** The empty conversation a request for a new one answers with. */
  fresh?: AgentThread
  /** What the message address answers; default is an empty finished answer. */
  messages?: () => Response | Promise<Response>
  attach?: () => Response
  /** The set-up state the service answers with; default is 404 (not known). */
  setup?: () => object
  /** The engines list the service answers with; without it that address answers 404. */
  engines?: () => object[]
  apply?: (selected: number[]) => ApplyResult
  attachment?: AgentAttachment
}

/** Install a fake service for the agent addresses; other addresses answer 404. */
export function serveAgents(options: FakeAgentsOptions = {}): FakeAgents {
  const calls: string[] = []
  let last: { content: string; attachment_ids: number[]; open_proposal?: OpenChoice } | null = null
  setFetchForTesting(async (url, init) => {
    const method = init?.method ?? 'GET'
    calls.push(`${method} ${url.replace('/api/radar', '')}`)
    if (/\/agents\/\w+\/thread$/.test(url)) {
      const wantsNew = JSON.parse(String(init?.body ?? '{}')).new === true
      return json(wantsNew && options.fresh ? options.fresh : (options.thread ?? aThread('profile')))
    }
    if (url.endsWith('/setup') && options.setup) return json(options.setup())
    if (url.endsWith('/engines') && options.engines) return json(options.engines())
    if (/\/attachments$/.test(url)) return options.attach ? options.attach() : json(options.attachment ?? { id: 21, filename: 'report.pdf', size: 1200 })
    if (/\/messages$/.test(url)) {
      last = JSON.parse(String(init?.body ?? '{}'))
      return options.messages ? options.messages() : sse([{ type: 'done', message_id: 9 }])
    }
    if (/\/apply$/.test(url)) {
      const selected = (JSON.parse(String(init?.body ?? '{}')) as { selected: number[] }).selected
      return json(options.apply ? options.apply(selected) : { applied: true, steps: [aStep()], message: 'It is all on this page now.' })
    }
    return json({ detail: 'Not found' }, 404)
  })
  return { calls, lastMessage: () => last }
}

/** A stream answer that stays open until the reader is cancelled (an answer still being written). */
export function openStream(): Response {
  const encoder = new TextEncoder()
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(encoder.encode(`data: ${JSON.stringify({ type: 'delta', text: 'Working' })}

`))
    },
  })
  return new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
}
