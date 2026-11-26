// Sample-mode answers for the page agents: one conversation for each agent, a short answer with two
// steps and a proposal for every message, and an apply that returns the chosen items as steps. It lets
// the page assistant be shown without a service. Nothing is written anywhere.
import type { AgentMessage, AgentProposal, AgentStep, AgentThread, ApplyResult } from '../assistant/agentApi'

const AGENTS = ['profile', 'sources', 'settings']
let threads = new Map<string, AgentThread>()
let proposals = new Map<number, AgentProposal>()
let nextId = 100

/** Forget every sample conversation (tests, and a reset of the sample data). */
export function resetAgentsMock(): void {
  threads = new Map()
  proposals = new Map()
  nextId = 100
}

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
const step = (label: string, detail: string | null, writes: boolean): AgentStep => ({ action: 'sample', label, detail, ok: true, refused: false, writes })

/** The sample proposal for an agent: what its chips would be. */
function sampleProposal(agent: string): AgentProposal {
  const groups =
    agent === 'sources'
      ? [
          { label: 'Feeds to read', items: [{ index: 0, label: 'Battery recycling news', detail: null, selected: true }, { index: 1, label: 'EU battery rules', detail: null, selected: false }] },
          { label: 'Subjects to watch', items: [{ index: 2, label: 'Battery passport', detail: null, selected: true }] },
        ]
      : [
          { label: 'Sections of your brief', items: [{ index: 0, label: 'Recycling technology', detail: null, selected: true }, { index: 1, label: 'Rules and policy', detail: null, selected: true }] },
          { label: 'Topics', items: [{ index: 2, label: 'Direct recycling', detail: null, selected: true }, { index: 3, label: 'Second-life batteries', detail: null, selected: false }] },
        ]
  const id = nextId++
  const proposal: AgentProposal = {
    id,
    intro: 'These are example names, to show the shape of the answer. Select what you want.',
    groups,
    button: agent === 'sources' ? 'Add to my sources' : 'Put this in my profile',
    applied: false,
    applied_steps: [],
  }
  proposals.set(id, proposal)
  return proposal
}

function threadOf(agent: string, fresh: boolean): AgentThread {
  const existing = threads.get(agent)
  if (existing && !fresh) return existing
  const thread: AgentThread = { id: nextId++, agent, messages: [] }
  threads.set(agent, thread)
  return thread
}

/** The stream of one sample answer; the stored message holds the same words, steps and proposal. */
function answer(thread: AgentThread, content: string): Response {
  const proposal = thread.agent === 'settings' ? null : sampleProposal(thread.agent)
  const steps = [step('Read what you wrote', null, false)]
  const words = thread.agent === 'settings' ? 'Settings can be changed by hand on this page. Tell me which one you want to change.' : 'Here is my proposal. Switch off anything you do not want.'
  const user: AgentMessage = { id: nextId++, role: 'user', content, attachments: [], steps: [], proposal: null, error: null, created_at: new Date().toISOString() }
  const reply: AgentMessage = { id: nextId++, role: 'assistant', content: words, attachments: [], steps, proposal, error: null, created_at: new Date().toISOString() }
  thread.messages.push(user, reply)
  const events = [...steps.map((s) => ({ type: 'step', step: s })), { type: 'delta', text: words }, ...(proposal ? [{ type: 'proposal', proposal }] : []), { type: 'done', message_id: reply.id }]
  return new Response(events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join(''), { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
}

/** Apply the chosen items of a sample proposal: they come back as steps. */
function apply(proposalId: number, selected: number[]): Response {
  const proposal = proposals.get(proposalId)
  if (!proposal) return json({ detail: 'Not found' }, 404)
  const chosen = proposal.groups.flatMap((group) => group.items).filter((item) => selected.includes(item.index))
  const steps = chosen.map((item) => step(`Added ${item.label}`, null, true))
  proposal.applied = true
  proposal.applied_steps = steps
  const result: ApplyResult = { applied: true, steps, message: chosen.length ? 'It is all on this page now. Tell me what to correct.' : 'Nothing was selected, so I added nothing.' }
  return json(result)
}

/** Route one /agents request of the sample service. */
export function agentsRoute(method: string, parts: string[], body: Record<string, unknown>, form: FormData | null): Response {
  if (method === 'GET' && parts.length === 1) return json(AGENTS.map((name) => ({ name, page: name, title: name, actions: [] })))
  if (method === 'POST' && parts[2] === 'thread' && AGENTS.includes(parts[1])) return json(threadOf(parts[1], body.new === true))
  if (method === 'GET' && parts[1] === 'threads') {
    const thread = [...threads.values()].find((entry) => entry.id === Number(parts[2]))
    return thread ? json(thread) : json({ detail: 'Not found' }, 404)
  }
  if (method === 'POST' && parts[1] === 'threads' && parts[3] === 'attachments') {
    const file = form?.get('file')
    return json({ id: nextId++, filename: file instanceof File ? file.name : 'file', size: file instanceof File ? file.size : 0 })
  }
  if (method === 'POST' && parts[1] === 'threads' && parts[3] === 'messages') {
    const thread = [...threads.values()].find((entry) => entry.id === Number(parts[2]))
    return thread ? answer(thread, String(body.content ?? '')) : json({ detail: 'Not found' }, 404)
  }
  if (method === 'POST' && parts[1] === 'proposals' && parts[3] === 'apply') return apply(Number(parts[2]), (body.selected as number[] | undefined) ?? [])
  return json({ detail: 'Not found' }, 404)
}
