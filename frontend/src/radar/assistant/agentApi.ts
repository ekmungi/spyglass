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

/** How a field is shown: a long text, one line, a short note, chips, one choice, areas, a switch or a number. */
export type FieldKind = 'text' | 'line' | 'note' | 'chips' | 'choice' | 'areas' | 'switch' | 'number'

/** One choice of a field: the value the service reads and the word the reader sees. */
export interface FieldOption {
  value: string
  label: string
}

/** One detail of an area row, switched on or off. */
export interface DetailChip {
  name: string
  on: boolean
}

/** What a source is read for: some areas (by key), or every area. */
export interface AreasValue {
  areas: string[]
  general: boolean
}

export type FieldValue = string | number | boolean | DetailChip[] | AreasValue

/** A value of an item that the reader may change before the press. The service decides which values are fields. */
export interface ProposalField {
  key: string
  label: string
  kind: FieldKind
  value: FieldValue
  /** The most characters a text may hold. */
  limit?: number
  options?: FieldOption[]
  /** A setting's value as it is now, beside the proposed one. */
  was?: string | number | boolean | null
}

/** One item of a proposal: a chip, or a row when it has fields. `index` counts over the whole proposal. */
export interface ProposalItem {
  index: number
  label: string
  detail: string | null
  selected: boolean
  /** The source's kind word, written by the service on a feed chip; null when there is none. */
  tag?: string | null
  /** The checks that passed for a source, such as "feed found" and "12 items"; empty when there are none. */
  checks?: string[]
  /** The values the reader may change; empty for an item that stays a chip. */
  fields?: ProposalField[]
  /** The whole address of a proposed source, shown small under its row; it cannot be changed there. */
  site?: string | null
  /** True when the row shows its label above its fields, because the fields alone do not say what it changes. */
  caption?: boolean
  /** True when an earlier press wrote this item while the proposal stayed open: it is locked and not sent again. */
  done?: boolean
}

/** The empty row of a group, which the reader fills in to add something of their own. */
export interface ProposalAddRow {
  kind: string
  label: string
  fields: ProposalField[]
}

/** A site the service tested in the conversation and could not read, with its own words about it. */
export interface UnreadSite {
  site: string
  reason: string
}

export interface ProposalGroup {
  label: string
  items: ProposalItem[]
  add?: ProposalAddRow | null
  /** The sites that could not be read; a group that holds them has no items. */
  unread?: UnreadSite[]
}

/** What one press sends: the chosen indexes, the changed values by item index, and the filled-in rows. */
export interface ProposalChoice {
  selected: number[]
  edits: Record<string, Record<string, unknown>>
  added: Array<{ group: number; values: Record<string, unknown> }>
}

/** How an open proposal stands when the reader sends a message: its id, and the choice as a press would send it. */
export interface OpenChoice extends ProposalChoice {
  id: number
}

export interface AgentProposal {
  id: number
  intro: string
  groups: ProposalGroup[]
  /** The button's words without the count, such as "Add to watch list". */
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
  /** False when the press left the proposal open, because a value of the reader's own could not be taken. */
  applied: boolean
  /** While the proposal stays open: the indexes of the items written so far. */
  done?: number[]
  /** While the proposal stays open: the places, among the rows this press sent, of the rows it wrote. */
  added_done?: number[]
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

/** Write the reader's choice of a proposal; a second call returns the first result. */
export const applyAgentProposal = (proposalId: number, choice: ProposalChoice) =>
  request<ApplyResult>('POST', `/agents/proposals/${proposalId}/apply`, choice)
