// ProposalDetails: the details of an area in a proposal row. A click switches a detail on or off, a
// double click (or F2) turns its chip into a small box where the reader changes its words, and a box at
// the end adds one. Nothing is written until the reader presses the proposal's button.
import { useRef, useState } from 'react'
import type { DetailChip } from './agentApi'

/** The tooltip of a chip, because the double click is not visible otherwise. */
export const EDIT_HINT = 'Click to switch on or off. Double-click to edit.'

/** The shortest box a chip turns into, in characters, so that a short word stays easy to click. */
const MIN_BOX_CHARS = 4

export interface ProposalDetailsProps {
  chips: DetailChip[]
  /** The longest a detail may be, when the service gave a limit. */
  limit: number | undefined
  /** True while the row cannot be changed: the proposal is applied or is being written. */
  disabled: boolean
  /** What the group is called for a screen reader, with the row it belongs to. */
  name: string
  onChange: (chips: DetailChip[]) => void
}

/** Typed words without outer spaces and with single spaces inside. */
function tidy(text: string): string {
  return text.trim().replace(/\s+/g, ' ')
}

/** The details as chips: switch one, change its words, or add one. */
export function ProposalDetails({ chips, limit, disabled, name, onChange }: ProposalDetailsProps) {
  const [text, setText] = useState('')
  const [editing, setEditing] = useState<{ index: number; text: string } | null>(null)
  // Set by Escape just before the box loses focus, so that leaving the box keeps the old words.
  const cancelled = useRef(false)

  /** The place of the chip with these words (whatever the capitals), leaving one place out; -1 when there is none. */
  const placeOf = (wanted: string, except = -1) => chips.findIndex((chip, at) => at !== except && chip.name.toLowerCase() === wanted.toLowerCase())

  const add = () => {
    const typed = tidy(text)
    if (!typed) return
    const known = placeOf(typed)
    onChange(known >= 0 ? chips.map((chip, at) => (at === known ? { ...chip, on: true } : chip)) : [...chips, { name: typed, on: true }])
    setText('')
  }

  /** Leave the box: keep the new words, drop a chip that was emptied, and keep the old words when another chip has them already. */
  const finish = () => {
    if (!editing) return
    const { index } = editing
    const typed = tidy(editing.text)
    const keepOld = cancelled.current || typed === chips[index]?.name || (typed !== '' && placeOf(typed, index) >= 0)
    cancelled.current = false
    setEditing(null)
    if (keepOld) return
    onChange(typed ? chips.map((chip, at) => (at === index ? { name: typed, on: true } : chip)) : chips.filter((_, at) => at !== index))
  }

  return (
    <div className="r-prop__minis" role="group" aria-label={name}>
      {chips.map((chip, index) =>
        editing?.index === index && !disabled ? (
          <input
            key={`edit-${index}`}
            className="r-input r-prop__in r-prop__in--chip"
            aria-label={`Edit the detail ${chip.name}`}
            value={editing.text}
            size={Math.max(editing.text.length, MIN_BOX_CHARS) + 1}
            maxLength={limit}
            autoFocus
            onFocus={(event) => event.target.select()}
            onChange={(event) => setEditing({ index, text: event.target.value })}
            onBlur={finish}
            onKeyDown={(event) => {
              if (event.key !== 'Enter' && event.key !== 'Escape') return
              event.preventDefault()
              cancelled.current = event.key === 'Escape'
              event.currentTarget.blur()
            }}
          />
        ) : (
          <button
            key={chip.name}
            type="button"
            className="r-chip r-prop__mini"
            aria-pressed={chip.on}
            disabled={disabled}
            title={disabled ? undefined : EDIT_HINT}
            onClick={() => onChange(chips.map((entry, at) => (at === index ? { ...entry, on: !entry.on } : entry)))}
            onDoubleClick={() => setEditing({ index, text: chip.name })}
            onKeyDown={(event) => {
              if (event.key !== 'F2') return
              event.preventDefault()
              setEditing({ index, text: chip.name })
            }}
          >
            {chip.name}
          </button>
        ),
      )}
      {!disabled && (
        <input
          className="r-input r-prop__in r-prop__in--detail"
          aria-label={`Add a detail to ${name}`}
          placeholder="Add a detail"
          value={text}
          maxLength={limit}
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
