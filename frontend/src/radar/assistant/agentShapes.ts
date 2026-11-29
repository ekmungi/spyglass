// Checks of the shapes the page agents send, before the panel uses them. A step or a proposal that does
// not have the shape of the contract is dropped, so a malformed answer can never crash the panel or
// write the wrong item (an item without an index is never guessed).
import type { AgentAttachment, AgentMessage, AgentProposal, AgentStep, ApplyResult, ProposalGroup } from './agentApi'
import { cleanAddRow, cleanFields } from './fieldShapes'

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value)
const isText = (value: unknown): value is string => typeof value === 'string'

/** A step with its words, or null when it has none (a step without a label is ignored). */
export function cleanStep(value: unknown): AgentStep | null {
  if (!isObject(value) || !isText(value.label) || value.label.trim() === '') return null
  return {
    action: isText(value.action) ? value.action : '',
    label: value.label,
    detail: isText(value.detail) ? value.detail : null,
    ok: value.ok !== false,
    refused: value.refused === true,
    writes: value.writes === true,
  }
}

/** The valid steps of a list; anything else in it is dropped. */
export function cleanSteps(value: unknown): AgentStep[] {
  return Array.isArray(value) ? value.flatMap((entry) => cleanStep(entry) ?? []) : []
}

/** One group of chips, or null when it or any of its items is malformed. */
function cleanGroup(value: unknown): ProposalGroup | null {
  if (!isObject(value) || !isText(value.label) || !Array.isArray(value.items)) return null
  const items: ProposalGroup['items'] = []
  for (const entry of value.items) {
    if (!isObject(entry) || !Number.isInteger(entry.index) || !isText(entry.label)) return null
    items.push({
      index: entry.index as number,
      label: entry.label,
      detail: isText(entry.detail) ? entry.detail : null,
      selected: entry.selected === true,
      tag: isText(entry.tag) ? entry.tag : null,
      checks: Array.isArray(entry.checks) ? entry.checks.filter((check): check is string => isText(check) && check.trim() !== '') : [],
      fields: cleanFields(entry.fields),
      site: isText(entry.site) ? entry.site : null,
      caption: entry.caption === true,
      done: entry.done === true,
    })
  }
  const unread = Array.isArray(value.unread)
    ? value.unread.flatMap((entry) => (isObject(entry) && isText(entry.site) && isText(entry.reason) ? [{ site: entry.site, reason: entry.reason }] : []))
    : []
  return { label: value.label, items, add: cleanAddRow(value.add), unread }
}

/** A proposal with at least one chip, or null when it has no groups, no chips or a chip without an index. */
export function cleanProposal(value: unknown): AgentProposal | null {
  if (!isObject(value) || !Number.isInteger(value.id) || !Array.isArray(value.groups) || value.groups.length === 0) return null
  const groups: ProposalGroup[] = []
  for (const entry of value.groups) {
    const group = cleanGroup(entry)
    if (!group) return null
    groups.push(group)
  }
  if (groups.every((group) => group.items.length === 0)) return null
  return {
    id: value.id as number,
    intro: isText(value.intro) ? value.intro : '',
    groups,
    button: isText(value.button) && value.button.trim() !== '' ? value.button : 'Apply',
    applied: value.applied === true,
    applied_steps: cleanSteps(value.applied_steps),
  }
}

/** A stored message made safe to show; null when it is not a message at all. */
export function cleanMessage(value: unknown): AgentMessage | null {
  if (!isObject(value) || !Number.isInteger(value.id) || (value.role !== 'user' && value.role !== 'assistant')) return null
  const attachments: AgentAttachment[] = Array.isArray(value.attachments)
    ? value.attachments.flatMap((file) =>
        isObject(file) && Number.isInteger(file.id) && isText(file.filename) ? [{ id: file.id as number, filename: file.filename, size: typeof file.size === 'number' ? file.size : 0 }] : [],
      )
    : []
  return {
    id: value.id as number,
    role: value.role,
    content: isText(value.content) ? value.content : '',
    attachments,
    steps: cleanSteps(value.steps),
    proposal: cleanProposal(value.proposal),
    error: isText(value.error) ? value.error : null,
    created_at: isText(value.created_at) ? value.created_at : '',
  }
}

/** A list of whole numbers that are not negative; anything else in it is left out. */
function cleanIndexes(value: unknown): number[] {
  return Array.isArray(value) ? value.filter((entry): entry is number => Number.isInteger(entry) && entry >= 0) : []
}

/** The answer of an apply request with only valid steps and indexes. */
export function cleanApplyResult(value: ApplyResult): ApplyResult {
  return {
    applied: value?.applied === true,
    steps: cleanSteps(value?.steps),
    message: isText(value?.message) ? value.message : '',
    done: cleanIndexes(value?.done),
    added_done: cleanIndexes(value?.added_done),
  }
}
