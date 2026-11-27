// Checks of the fields the service sends with a proposal item, before a row uses them. A field that
// does not have the shape of its kind is dropped, so a malformed answer never shows a broken input;
// an item left without fields is shown as a chip.
import type { AreasValue, DetailChip, FieldKind, FieldOption, FieldValue, ProposalAddRow, ProposalField } from './agentApi'

const KINDS: readonly FieldKind[] = ['text', 'line', 'note', 'chips', 'choice', 'areas', 'switch', 'number']
const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value)
const isText = (value: unknown): value is string => typeof value === 'string'

/** The choices of a field as value and word; anything else in the list is dropped. */
function cleanOptions(value: unknown): FieldOption[] {
  if (!Array.isArray(value)) return []
  return value.flatMap((entry) => (isObject(entry) && isText(entry.value) && isText(entry.label) ? [{ value: entry.value, label: entry.label }] : []))
}

/** The value of a field in the form its kind needs, or undefined when it does not fit. */
function cleanValue(kind: FieldKind, value: unknown): FieldValue | undefined {
  if (kind === 'chips') {
    if (!Array.isArray(value)) return undefined
    return value.flatMap((entry): DetailChip[] => (isObject(entry) && isText(entry.name) ? [{ name: entry.name, on: entry.on === true }] : []))
  }
  if (kind === 'areas') {
    if (!isObject(value) || !Array.isArray(value.areas)) return undefined
    const areas: AreasValue = { areas: value.areas.filter(isText), general: value.general === true }
    return areas
  }
  if (kind === 'switch') return typeof value === 'boolean' ? value : undefined
  if (kind === 'number') return typeof value === 'number' && Number.isFinite(value) ? value : undefined
  return isText(value) ? value : undefined
}

/** One field, or null when it has no key, an unknown kind or a value of the wrong form. */
export function cleanField(value: unknown): ProposalField | null {
  if (!isObject(value) || !isText(value.key) || !isText(value.label)) return null
  const kind = KINDS.find((known) => known === value.kind)
  if (!kind) return null
  const clean = cleanValue(kind, value.value)
  if (clean === undefined) return null
  const was = value.was
  return {
    key: value.key,
    label: value.label,
    kind,
    value: clean,
    limit: typeof value.limit === 'number' && value.limit > 0 ? value.limit : undefined,
    options: cleanOptions(value.options),
    was: isText(was) || typeof was === 'number' || typeof was === 'boolean' ? was : null,
  }
}

/** The valid fields of a list; anything else in it is dropped. */
export function cleanFields(value: unknown): ProposalField[] {
  return Array.isArray(value) ? value.flatMap((entry) => cleanField(entry) ?? []) : []
}

/** The empty row of a group, or null when the group takes none or its row has no field. */
export function cleanAddRow(value: unknown): ProposalAddRow | null {
  if (!isObject(value) || !isText(value.kind) || !isText(value.label)) return null
  const fields = cleanFields(value.fields)
  return fields.length > 0 ? { kind: value.kind, label: value.label, fields } : null
}
