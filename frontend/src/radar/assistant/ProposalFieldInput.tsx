// ProposalFieldInput: one value of a proposal row that the reader can change. The service says which
// kind of field it is; this draws the matching control: a long text with its count and a way back to
// the draft, a line, a short note, details as chips, one choice, the areas a source is read for, a
// switch or a number.
import { useState } from 'react'
import type { AreasValue, DetailChip, FieldValue, ProposalField } from './agentApi'
import { sameValue } from './proposalValues'

export interface ProposalFieldInputProps {
  field: ProposalField
  /** The value as the reader has it now. */
  value: FieldValue
  /** True while the row cannot be changed: the proposal is applied or is being written. */
  disabled: boolean
  /** What the field is called for a screen reader, with the row it belongs to. */
  name: string
  onChange: (value: FieldValue) => void
}

/** A small chip that switches on or off. */
function Mini({ pressed, disabled, onClick, children }: { pressed: boolean; disabled: boolean; onClick: () => void; children: string }) {
  return (
    <button type="button" className="r-chip r-prop__mini" aria-pressed={pressed} disabled={disabled} onClick={onClick}>
      {children}
    </button>
  )
}

/** The long text: a box that grows with its words, its length against the limit, and "Put the draft back". */
function LongText({ field, value, disabled, name, onChange }: ProposalFieldInputProps) {
  const text = value as string
  const over = field.limit !== undefined && text.length > field.limit
  return (
    <div className="r-prop__long">
      <textarea className="r-input r-prop__in r-prop__in--long" aria-label={name} value={text} disabled={disabled} rows={5} onChange={(event) => onChange(event.target.value)} />
      <div className="r-prop__under">
        {field.limit !== undefined && (
          <span className={over ? 'r-prop__count r-prop__count--over' : 'r-prop__count'}>
            {text.length.toLocaleString('en')} of {field.limit.toLocaleString('en')} characters
          </span>
        )}
        {!disabled && !sameValue(text, field.value) && (
          <button type="button" className="r-prop__back" onClick={() => onChange(field.value)}>
            Put the draft back
          </button>
        )}
      </div>
    </div>
  )
}

/** The details of an area: each a chip that switches on or off, and a small box that adds one. */
function Details({ field, value, disabled, name, onChange }: ProposalFieldInputProps) {
  const chips = value as DetailChip[]
  const [text, setText] = useState('')
  const add = () => {
    const typed = text.trim().replace(/\s+/g, ' ')
    if (!typed) return
    const known = chips.findIndex((chip) => chip.name.toLowerCase() === typed.toLowerCase())
    onChange(known >= 0 ? chips.map((chip, index) => (index === known ? { ...chip, on: true } : chip)) : [...chips, { name: typed, on: true }])
    setText('')
  }
  return (
    <div className="r-prop__minis" role="group" aria-label={name}>
      {chips.map((chip, index) => (
        <Mini key={chip.name} pressed={chip.on} disabled={disabled} onClick={() => onChange(chips.map((entry, at) => (at === index ? { ...entry, on: !entry.on } : entry)))}>
          {chip.name}
        </Mini>
      ))}
      {!disabled && (
        <input
          className="r-input r-prop__in r-prop__in--detail"
          aria-label={`Add a detail to ${name}`}
          placeholder="Add a detail"
          value={text}
          maxLength={field.limit}
          onChange={(event) => setText(event.target.value)}
          onBlur={add}
          onKeyDown={(event) => {
            if (event.key !== 'Enter') return
            event.preventDefault()
            add()
          }}
        />
      )}
    </div>
  )
}

/** One choice among a few words; pressing the chosen one again takes it away. */
function Choice({ field, value, disabled, name, onChange }: ProposalFieldInputProps) {
  return (
    <div className="r-prop__minis" role="group" aria-label={name}>
      {(field.options ?? []).map((option) => (
        <Mini key={option.value} pressed={value === option.value} disabled={disabled} onClick={() => onChange(value === option.value ? '' : option.value)}>
          {option.label}
        </Mini>
      ))}
    </div>
  )
}

/** What a source is read for: some of the reader's areas, or every area. */
function Areas({ field, value, disabled, name, onChange }: ProposalFieldInputProps) {
  const now = value as AreasValue
  const toggle = (key: string) => {
    const areas = now.areas.includes(key) ? now.areas.filter((entry) => entry !== key) : [...now.areas, key]
    onChange({ areas, general: false })
  }
  return (
    <div className="r-prop__minis" role="group" aria-label={name}>
      {(field.options ?? []).map((option) => (
        <Mini key={option.value} pressed={!now.general && now.areas.includes(option.value)} disabled={disabled} onClick={() => toggle(option.value)}>
          {option.label}
        </Mini>
      ))}
      <Mini pressed={now.general} disabled={disabled} onClick={() => onChange({ areas: [], general: !now.general })}>
        Every area
      </Mini>
    </div>
  )
}

/** The control of one field. */
export function ProposalFieldInput(props: ProposalFieldInputProps) {
  const { field, value, disabled, name, onChange } = props
  if (field.kind === 'text') return <LongText {...props} />
  if (field.kind === 'chips') return <Details {...props} />
  if (field.kind === 'choice') return <Choice {...props} />
  if (field.kind === 'areas') return <Areas {...props} />
  if (field.kind === 'switch') {
    return (
      <label className="r-prop__switch">
        <input type="checkbox" aria-label={name} checked={value === true} disabled={disabled} onChange={(event) => onChange(event.target.checked)} />
        {value === true ? 'On' : 'Off'}
      </label>
    )
  }
  if (field.kind === 'number') {
    return (
      <input
        className="r-input r-prop__in r-prop__in--short"
        type="number"
        aria-label={name}
        value={Number.isFinite(value as number) ? (value as number) : ''}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value === '' ? Number.NaN : Number(event.target.value))}
      />
    )
  }
  if (field.kind === 'note') {
    return <textarea className="r-input r-prop__in r-prop__in--note" aria-label={name} placeholder={field.label} value={value as string} disabled={disabled} rows={1} maxLength={field.limit} onChange={(event) => onChange(event.target.value)} />
  }
  return <input className="r-input r-prop__in" aria-label={name} placeholder={field.label} value={value as string} disabled={disabled} maxLength={field.limit} onChange={(event) => onChange(event.target.value)} />
}
