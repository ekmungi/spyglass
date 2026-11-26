// WhoRow: one row of the block "Which AI does what": the job, the engine that does it, a Change button
// that opens the row's editor under it, a question mark that opens the help item about the two jobs,
// and a warning line when the engine shown does not work now.
import { useId, type ReactNode } from 'react'
import { AI_HELP_TASK } from '../../help/tasksSetup'
import { navigate } from '../../router'
import { Button, IconButton, IconHelp, IconWarning } from '../../ui'

export interface WhoRowProps {
  /** The icon of the job, drawn before its name. */
  icon: ReactNode
  /** The job, for example "The assistant". */
  what: string
  /** What does the job now: the engine (and model), or a sentence when none is set up. */
  value: ReactNode
  /** Why the engine shown does not work now; nothing when it works. */
  warning?: string | null
  /** The accessible name of Change, which starts with the word on the button. */
  changeLabel: string
  /** Whether Change is offered (not while no engine is set up for the assistant). */
  canChange: boolean
  open: boolean
  onToggle: () => void
  /** The editor shown under the row while it is open. */
  children: ReactNode
}

/** The row; its editor stays mounted only while open. */
export function WhoRow({ icon, what, value, warning, changeLabel, canChange, open, onToggle, children }: WhoRowProps) {
  const editorId = useId()
  return (
    <div className="rst-who__row">
      <span className="rst-who__icon">{icon}</span>
      <span className="rst-who__what">{what}</span>
      <div className="rst-who__value">{value}</div>
      <div className="rst-who__actions">
        {canChange && (
          <Button size="sm" aria-label={changeLabel} aria-expanded={open} aria-controls={open ? editorId : undefined} onClick={onToggle}>
            Change
          </Button>
        )}
        <IconButton size="sm" label="What is this?" icon={<IconHelp size={16} />} onClick={() => navigate({ name: 'help', task: AI_HELP_TASK })} />
      </div>
      {warning && (
        <p className="rst-who__warn">
          <IconWarning size={14} />
          {warning}
        </p>
      )}
      {open && canChange && (
        <div className="rst-who__edit" id={editorId}>
          {children}
        </div>
      )}
    </div>
  )
}
