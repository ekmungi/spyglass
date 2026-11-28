// The values of a proposal while the reader changes them: what a field sends when it differs from the
// service's draft, and which rows of the reader's own are filled in. Pure functions, no state.
import type { AgentProposal, AreasValue, DetailChip, FieldValue, ProposalChoice, ProposalField, ProposalItem } from './agentApi'

/** The values the reader has typed into one item's fields, by the field's key. */
export type ItemValues = Record<string, FieldValue>

/** The rows the reader is filling in for one group: each row is the text of its fields by key. */
export type OwnRows = Array<Record<string, string>>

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

/** Whether a row of the reader's own counts: its first field (the name or the address) holds text. */
export function isFilled(row: Record<string, string>, firstKey: string): boolean {
  return (row[firstKey] ?? '').trim() !== ''
}

/** A group's rows with exactly one empty row at the end, so there is always a place to type. */
export function withEmptyRow(rows: OwnRows, firstKey: string): OwnRows {
  const filled = rows.filter((row) => isFilled(row, firstKey))
  return [...filled, {}]
}

/** How many rows of the reader's own are filled in, over all groups. */
export function countOwnRows(proposal: AgentProposal, rows: Record<number, OwnRows>): number {
  return proposal.groups.reduce((total, group, position) => {
    const firstKey = group.add?.fields[0]?.key
    return firstKey ? total + (rows[position] ?? []).filter((row) => isFilled(row, firstKey)).length : total
  }, 0)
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
  const added: ProposalChoice['added'] = []
  proposal.groups.forEach((group, position) => {
    for (const item of group.items) {
      if (!chosen.has(item.index)) continue
      const changed = itemEdits(item, values[item.index])
      if (Object.keys(changed).length > 0) edits[String(item.index)] = changed
    }
    const firstKey = group.add?.fields[0]?.key
    if (!firstKey) return
    for (const row of rows[position] ?? []) {
      if (!isFilled(row, firstKey)) continue
      const typed = Object.fromEntries(Object.entries(row).filter(([, text]) => text.trim() !== ''))
      added.push({ group: position, values: typed })
    }
  })
  return { selected: [...chosen].sort((a, b) => a - b), edits, added }
}
