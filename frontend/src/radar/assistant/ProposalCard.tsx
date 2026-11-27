// ProposalCard: the agent's proposal as groups of chips. A chip is a button that switches one item on
// or off (aria-pressed); the button below names how many are chosen and writes only those. Once
// applied, the chips are locked and the steps that were carried out are shown, with no button.
import { useRef, useState } from 'react'
import { errorMessage } from '../api/errors'
import { Button } from '../ui'
import type { AgentProposal, ApplyResult } from './agentApi'
import { StepList } from './StepList'

/** The indexes of the items the agent suggested, in order. */
function suggested(proposal: AgentProposal): Set<number> {
  return new Set(proposal.groups.flatMap((group) => group.items.filter((item) => item.selected).map((item) => item.index)))
}

/** One proposal. `onApply` writes the chosen indexes and resolves with the service's answer. */
export function ProposalCard({
  proposal,
  note,
  onApply,
}: {
  proposal: AgentProposal
  /** The sentence the service returned when this proposal was applied just now, if it was. */
  note?: string
  onApply: (selected: number[]) => Promise<ApplyResult>
}) {
  const [chosen, setChosen] = useState<Set<number>>(() => suggested(proposal))
  const [busy, setBusy] = useState(false)
  // Set at once, so a second press in the same tick finds the first request already on its way.
  const sending = useRef(false)
  const [error, setError] = useState<string | null>(null)
  const locked = proposal.applied

  const toggle = (index: number) => {
    setChosen((current) => {
      const next = new Set(current)
      if (next.has(index)) next.delete(index)
      else next.add(index)
      return next
    })
  }

  const apply = async () => {
    if (sending.current) return
    sending.current = true
    setBusy(true)
    setError(null)
    try {
      await onApply([...chosen].sort((a, b) => a - b))
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      sending.current = false
      setBusy(false)
    }
  }

  return (
    <div className="r-prop">
      {proposal.intro && <p className="r-prop__intro">{proposal.intro}</p>}
      {proposal.groups.map((group, position) => (
        <div key={`${group.label}-${position}`}>
          <p className="r-prop__kind">{group.label}</p>
          <div className="r-prop__chips" role="group" aria-label={group.label}>
            {group.items.map((item) => (
              <button
                key={item.index}
                type="button"
                className="r-chip"
                aria-pressed={chosen.has(item.index)}
                disabled={locked || busy}
                title={item.detail ?? undefined}
                onClick={() => toggle(item.index)}
              >
                {item.label}
                {item.tag && <span className="r-prop__tag">{item.tag}</span>}
                {item.checks && item.checks.length > 0 && <span className="r-prop__checks">{item.checks.join(', ')}</span>}
              </button>
            ))}
          </div>
        </div>
      ))}
      {locked ? (
        <>
          <StepList steps={proposal.applied_steps} label="What was put in" />
          {note && <p className="r-prop__note">{note}</p>}
        </>
      ) : (
        <>
          <Button size="sm" variant="primary" disabled={busy || chosen.size === 0} onClick={() => void apply()}>
            {`${proposal.button} (${chosen.size})`}
          </Button>
          {error && (
            <p className="r-msg__error" role="alert">
              {error}
            </p>
          )}
        </>
      )}
    </div>
  )
}
