// ProposalChip: one item of a proposal. The chip switches the item on or off; when the item would
// write more than its name says, a small arrow beside the chip unfolds those words in the chat, so
// the reader can read what they choose and fold it away again.
import { useId, useState } from 'react'
import { IconExpand } from '../ui/icons'
import type { ProposalItem } from './agentApi'

export interface ProposalChipProps {
  item: ProposalItem
  /** Whether the reader has this item switched on. */
  pressed: boolean
  /** True while the chip cannot be switched: the proposal is applied or is being written. */
  disabled: boolean
  /** Whether the words start unfolded: true for the only item of its group, which is there to be read. */
  startOpen: boolean
  onToggle: () => void
}

/** A chip, and beside it the arrow that unfolds what the item would write when there is more to read. */
export function ProposalChip({ item, pressed, disabled, startOpen, onToggle }: ProposalChipProps) {
  const detailId = useId()
  const [open, setOpen] = useState(startOpen)
  const chip = (
    <button type="button" className="r-chip" aria-pressed={pressed} disabled={disabled} onClick={onToggle}>
      {item.label}
      {item.tag && <span className="r-prop__tag">{item.tag}</span>}
      {item.checks && item.checks.length > 0 && <span className="r-prop__checks">{item.checks.join(', ')}</span>}
    </button>
  )
  if (!item.detail) return chip
  return (
    <span className={open ? 'r-prop__item r-prop__item--open' : 'r-prop__item'}>
      {chip}
      {/* Never disabled: reading what was chosen stays possible after the proposal is applied. */}
      <button
        type="button"
        className="r-prop__more"
        aria-expanded={open}
        aria-controls={detailId}
        aria-label={`What “${item.label}” would write`}
        onClick={() => setOpen((now) => !now)}
      >
        <IconExpand size={14} />
      </button>
      <span id={detailId} className="r-prop__detail" hidden={!open}>
        {item.detail}
      </span>
    </span>
  )
}
