// NotSetUpFold: the row that folds the engines that are not set up, with an arrow, the words and a count.
import { IconExpand, IconNext } from '../../ui'

export interface NotSetUpFoldProps {
  /** Whether the list under the row is open. */
  open: boolean
  /** How many engines are listed under the row. */
  count: number
  /** The id of the list the row opens, for assistive technology. */
  controls: string
  onToggle: () => void
}

/**
 * A section row in the look of the Watch page's folds: an arrow that points right when folded and down
 * when open, then "Not set up" and the count. It is a real button, so the keyboard reaches it.
 */
export function NotSetUpFold({ open, count, controls, onToggle }: NotSetUpFoldProps) {
  return (
    <button type="button" className="rst-fold" aria-expanded={open} aria-controls={controls} onClick={onToggle}>
      {open ? <IconExpand size={16} className="rst-fold__arrow" /> : <IconNext size={16} className="rst-fold__arrow" />}
      <span>Not set up ({count})</span>
    </button>
  )
}
