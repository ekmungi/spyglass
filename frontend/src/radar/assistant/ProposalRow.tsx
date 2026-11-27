// ProposalRow: one item of a proposal whose values the reader can change before the press. A box
// switches the row on or off; beside it are the values in fields, and for a source the result of the
// service's own test and the site its address belongs to. ProposalOwnRow is the empty row of a group,
// which the reader fills in to add something of their own.
import type { FieldValue, ProposalAddRow, ProposalField, ProposalItem } from './agentApi'
import { ProposalFieldInput } from './ProposalFieldInput'
import type { ItemValues } from './proposalValues'

/** The kinds of field that carry a small label above them; the others say what they are by their place. */
const LABELLED = new Set<ProposalField['kind']>(['chips', 'choice', 'areas', 'switch', 'number'])

export interface ProposalRowProps {
  item: ProposalItem
  /** Whether the reader has this row switched on. */
  on: boolean
  /** The values the reader changed, by field key; a field without one shows the service's draft. */
  values: ItemValues | undefined
  /** True while the row cannot be changed: the proposal is applied or is being written. */
  disabled: boolean
  onToggle: () => void
  onChange: (key: string, value: FieldValue) => void
}

/** What a setting is now, as words beside its new value; nothing when the service did not say. */
function wasText(field: ProposalField): string | null {
  if (field.was === null || field.was === undefined) return null
  return `Now: ${typeof field.was === 'boolean' ? (field.was ? 'on' : 'off') : field.was}`
}

/** A row with its switch and its fields. */
export function ProposalRow({ item, on, values, disabled, onToggle, onChange }: ProposalRowProps) {
  const fields = item.fields ?? []
  // A row whose first field is a line leads with that line as its name (an area, a source).
  const named = fields[0]?.kind === 'line'
  return (
    <div className={on ? 'r-prop__row' : 'r-prop__row r-prop__row--off'}>
      <input type="checkbox" className="r-prop__check" aria-label={item.label} checked={on} disabled={disabled} onChange={onToggle} />
      <div className="r-prop__fields">
        {item.caption && <span className="r-prop__caption">{item.label}</span>}
        {fields.map((field, position) => {
          const was = wasText(field)
          return (
            <div key={field.key} className={named && position === 0 ? 'r-prop__field r-prop__field--name' : 'r-prop__field'}>
              {(LABELLED.has(field.kind) || was) && <span className="r-prop__sub">{field.label}</span>}
              <ProposalFieldInput field={field} value={values?.[field.key] ?? field.value} disabled={disabled} name={`${field.label} of ${item.label}`} onChange={(value) => onChange(field.key, value)} />
              {was && <span className="r-prop__was">{was}</span>}
            </div>
          )
        })}
        {(item.site || (item.checks && item.checks.length > 0)) && (
          <p className="r-prop__facts">
            {item.checks && item.checks.length > 0 && <span className="r-prop__checks">{item.checks.join(', ')}</span>}
            {item.site && <span className="r-prop__site">{item.site}</span>}
          </p>
        )}
      </div>
    </div>
  )
}

export interface ProposalOwnRowProps {
  add: ProposalAddRow
  /** The text the reader typed into each field of this row, by field key. */
  row: Record<string, string>
  disabled: boolean
  onChange: (key: string, text: string) => void
}

/** The empty row of a group: its first field says what it adds, and typing into it makes it count. */
export function ProposalOwnRow({ add, row, disabled, onChange }: ProposalOwnRowProps) {
  return (
    <div className="r-prop__row r-prop__row--own">
      <span className="r-prop__plus" aria-hidden="true">
        +
      </span>
      <div className="r-prop__fields">
        {add.fields.map((field, position) => {
          const label = position === 0 ? add.label : `${add.label}: ${field.label}`
          const shared = {
            className: position === 0 ? 'r-input r-prop__in r-prop__in--own' : 'r-input r-prop__in',
            'aria-label': label,
            placeholder: position === 0 ? add.label : field.label,
            value: row[field.key] ?? '',
            disabled,
            maxLength: field.limit,
          }
          return (
            <div key={field.key} className={position === 0 ? 'r-prop__field r-prop__field--name' : 'r-prop__field'}>
              {field.kind === 'note' ? <textarea {...shared} rows={1} onChange={(event) => onChange(field.key, event.target.value)} /> : <input {...shared} onChange={(event) => onChange(field.key, event.target.value)} />}
            </div>
          )
        })}
      </div>
    </div>
  )
}
