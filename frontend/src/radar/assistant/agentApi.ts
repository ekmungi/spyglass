// The page agents' addresses (under /api/radar) and the shapes they answer with. One conversation
// belongs to each agent; the service writes only what the reader selects in a proposal.
import { request, requestForm } from '../api/client'

/** The pages that have an agent. */
export type AgentName = 'profile' | 'sources' | 'settings'

/** One thing the agent did or was refused; `writes` says it changed the page. */
export interface AgentStep {
  action: string
  label: string
  detail: string | null
  ok: boolean
  refused: boolean
  writes: boolean
}

/** One chip of a proposal. `index` counts over the whole proposal, across its groups. */
export interface ProposalItem {
  index: number
  label: string
  detail: string | null
  selected: boolean
  /** The source's kind word, written by the service on a feed chip; null when there is none. */
  tag?: string | null
  /** The checks that passed for a source, such as "feed found" and "12 items"; empty when there are none. */
  checks?: string[]
}

export interface ProposalGroup {
  label: string
  items: ProposalItem[]
}

export interface AgentProposal {
  id: number
  intro: string
  groups: ProposalGroup[]
  /** The button's words without the count, such as "Add to the watch list". */
  button: string
  applied: boolean
  applied_steps: AgentStep[]
}

export interface AgentAttachment {
  id: number
  filename: string
  size: number
}

export interface AgentMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  attachments: AgentAttachment[]
  steps: AgentStep[]
  proposal: AgentProposal | null
  error: string | null
  created_at: string
}

export interface AgentThread {
  id: number
  agent: string
  messages: AgentMessage[]
}

export interface ApplyResult {
  applied: boolean
  steps: AgentStep[]
  message: string
}

/** The one conversation of an agent, or a new empty one when `fresh` is true. */
export const openAgentThread = (agent: AgentName, fresh = false, signal?: AbortSignal) =>
  request<AgentThread>('POST', `/agents/${agent}/thread`, fresh ? { new: true } : {}, signal)

/** Upload one file to a conversation; a refused file throws with the service's sentence. */
export function uploadAgentFile(threadId: number, file: File, signal?: AbortSignal): Promise<AgentAttachment> {
  const form = new FormData()
  form.append('file', file)
  return requestForm<AgentAttachment>(`/agents/threads/${threadId}/attachments`, form, signal)
}

/** Write the chosen items (by index) of a proposal; a second call returns the first result. */
export const applyAgentProposal = (proposalId: number, selected: number[]) =>
  request<ApplyResult>('POST', `/agents/proposals/${proposalId}/apply`, { selected })
