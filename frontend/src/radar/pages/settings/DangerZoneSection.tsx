// Settings section "Danger zone": the two resets, "Reset my data" and "Reset everything". Each opens a red box
// on its first click and calls the service only on the second. One reset is open at a time.
import './danger.css'
import { useState } from 'react'
import { SectionHeading } from '../../ui'
import { RESET_KINDS, type ResetScope } from './dangerText'
import { ResetBlock } from './ResetBlock'

interface DangerZoneProps {
  /** Told with the scope after a reset was done, so the page can load its settings and engines again. */
  onDone?: (scope: ResetScope) => void
}

/** The section: a warning sentence and the two reset blocks. */
export function DangerZoneSection({ onDone }: DangerZoneProps) {
  // The scope whose box is open or running; the other block's button waits.
  const [engaged, setEngaged] = useState<ResetScope | null>(null)
  return (
    <section aria-labelledby="settings-danger" className="rst-section">
      <SectionHeading id="settings-danger">Danger zone</SectionHeading>
      <p className="r-meta">
        These two actions delete data and cannot be undone from here. Before either one, Spyglass makes a backup of its database and tells you
        the file. Nothing else is deleted from your computer.
      </p>
      {RESET_KINDS.map((kind) => (
        <ResetBlock
          key={kind.scope}
          kind={kind}
          locked={engaged !== null && engaged !== kind.scope}
          onEngaged={(on) => setEngaged(on ? kind.scope : null)}
          onDone={(scope) => onDone?.(scope)}
        />
      ))}
    </section>
  )
}
