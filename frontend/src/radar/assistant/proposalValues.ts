// The values of a proposal while the reader changes them: what a field sends when it differs from the
// service's draft, and which rows of the reader's own are filled in. Pure functions, no state.
import type { AgentProposal, AreasValue, DetailChip, FieldValue, ProposalChoice, ProposalField, ProposalItem } from './agentApi'

/** The values the reader has typed into one item's fields, by the field's key. */
export type ItemValues = Record<string, FieldValue>

/**
 * One row the reader is filling in: the text of its fields by key, and an id that stays with the row
 * while rows above it come and go, so a box never takes over another row's text.
 */
export interface OwnRow {
  id: number
  text: Record<string, string>
}

/** The rows the reader is filling in for one group, in the order they are shown. */
export type OwnRows = OwnRow[]

/** Whether two field values are the same (they are small plain data, so their JSON text is compared). */
export function sameValue(a: FieldValue, b: FieldValue): boolean {
  return JSON.stringify(a) === JSON.stringify(b)
}

/** A field's value in the form the service reads: the details that are on, otherwise the value itself. */
function sent(field: ProposalField, value: FieldValue): unknown {
  if (field.kind === 'chips') return (value as DetailChip[]).filter((chip) => chip.on).map((chip) => chip.name)
  if (field.kind === 'areas') return { areas: (value as AreasValue).areas, general: (value as AreasValue).general }
  return value
}

/** The changes of one item: only the fields whose value differs from the service's draft. */
export function itemEdits(item: ProposalItem, values: ItemValues | undefined): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const field of item.fields ?? []) {
    const value = values?.[field.key]
    if (value !== undefined && !sameValue(value, field.value)) out[field.key] = sent(field, value)
  }
  return out
}

/**
 * Whether a row of the reader's own counts: any of its fields holds text. A row without its name or
 * address is still sent, so the service says what is missing instead of the text being dropped unseen.
 */
export function isFilled(row: OwnRow): boolean {
  return Object.values(row.text).some((text) => text.trim() !== '')
}

/**
 * A group's rows with exactly one empty row at the end, so there is always a place to type. Only
 * empty rows after the last filled one are dropped. The one that stays is the row with the id
 * `keep`, which is the row the reader is typing in, so its box never disappears under the cursor;
 * without one, the first of them stays.
 */
export function withEmptyRow(rows: OwnRows, keep?: number): OwnRows {
  const last = rows.reduce((found, row, at) => (isFilled(row) ? at : found), -1)
  const empty = rows.slice(last + 1)
  const spare = empty.find((row) => row.id === keep) ?? empty[0] ?? { id: rows.reduce((highest, row) => Math.max(highest, row.id), -1) + 1, text: {} }
  return [...rows.slice(0, last + 1), spare]
}

/** How many characters a text holds as the service counts them: an emoji is one, not two. */
export function lengthOf(text: string): number {
  return Array.from(text).length
}

/** How many rows of the reader's own are filled in, over all groups. */
export function countOwnRows(proposal: AgentProposal, rows: Record<number, OwnRows>): number {
  return proposal.groups.reduce((total, group, position) => (group.add ? total + (rows[position] ?? []).filter(isFilled).length : total), 0)
}

/**
 * Whether a chosen item holds a text longer than its field takes. The service would refuse the whole
 * press for it, so the button waits until the reader shortens the text or switches the row off.
 */
export function overLimit(proposal: AgentProposal, chosen: ReadonlySet<number>, values: Record<number, ItemValues>): boolean {
  return proposal.groups.some((group) =>
    group.items.some(
      (item) =>
        chosen.has(item.index) &&
        (item.fields ?? []).some((field) => {
          const value = values[item.index]?.[field.key] ?? field.value
          return field.limit !== undefined && typeof value === 'string' && lengthOf(value) > field.limit
        }),
    ),
  )
}

/**
 * The filled-in rows in the order a press sends them, each with its group and its id. The service
 * answers a press that wrote part of a proposal with the places of the rows it wrote in this order.
 */
export function sentRows(proposal: AgentProposal, rows: Record<number, OwnRows>): Array<{ group: number; row: OwnRow }> {
  return proposal.groups.flatMap((group, position) => (group.add ? (rows[position] ?? []).filter(isFilled).map((row) => ({ group: position, row })) : []))
}

/**
 * The reader's choice when it differs from the proposal as it was offered, otherwise null. It differs
 * once an item is switched on or off, a value of a chosen item is changed, or a row of the reader's
 * own is filled in.
 */
export function standingChoice(
  proposal: AgentProposal,
  chosen: ReadonlySet<number>,
  values: Record<number, ItemValues>,
  rows: Record<number, OwnRows>,
): ProposalChoice | null {
  const choice = buildChoice(proposal, chosen, values, rows)
  const offered = proposal.groups.flatMap((group) => group.items.filter((item) => item.selected).map((item) => item.index))
  const sameItems = offered.length === chosen.size && offered.every((index) => chosen.has(index))
  return sameItems && Object.keys(choice.edits).length === 0 && choice.added.length === 0 ? null : choice
}

/** What one press sends: the chosen indexes, the changed values of chosen items, and the filled-in rows. */
export function buildChoice(
  proposal: AgentProposal,
  chosen: ReadonlySet<number>,
  values: Record<number, ItemValues>,
  rows: Record<number, OwnRows>,
): ProposalChoice {
  const edits: ProposalChoice['edits'] = {}
  for (const group of proposal.groups) {
    for (const item of group.items) {
      if (!chosen.has(item.index)) continue
      const changed = itemEdits(item, values[item.index])
      if (Object.keys(changed).length > 0) edits[String(item.index)] = changed
    }
  }
  const added = sentRows(proposal, rows).map(({ group, row }) => ({
    group,
    values: Object.fromEntries(Object.entries(row.text).filter(([, text]) => text.trim() !== '')),
  }))
  return { selected: [...chosen].sort((a, b) => a - b), edits, added }
}
