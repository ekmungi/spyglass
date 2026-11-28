// ProposalCard: the agent's proposal as groups of items. An item without fields is a chip that
// switches on or off, with an arrow that unfolds what it would write. An item with fields is a row
// whose values the reader changes in place, and a group can end with an empty row for something of
// the reader's own. The button counts what is chosen, and one press writes it as it stands. When the
// service cannot take a value the reader changed or typed, nothing is written: the card says which
// value and why, and stays open for a second press. Once applied, everything is locked and the steps
// that were carried out are shown, with no button.
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { errorMessage } from '../api/errors'
import { Button } from '../ui'
import type { AgentProposal, ApplyResult, FieldValue, ProposalChoice, ProposalGroup, ProposalItem } from './agentApi'
import { ProposalChip } from './ProposalChip'
import { ProposalOwnRow, ProposalRow } from './ProposalRow'
import { buildChoice, countOwnRows, overLimit, standingChoice, withEmptyRow, type ItemValues, type OwnRows } from './proposalValues'
import { StepList } from './StepList'

/** The words on a source that Spyglass has not tested in this conversation. */
const UNTESTED = 'not tested yet'

/** The indexes of the items the agent suggested, in order. */
function suggested(proposal: AgentProposal): Set<number> {
  return new Set(proposal.groups.flatMap((group) => group.items.filter((item) => item.selected).map((item) => item.index)))
}

/** Whether an item is shown as a row with fields (otherwise it is a chip). */
const isRow = (item: ProposalItem) => (item.fields?.length ?? 0) > 0

/**
 * The source rows of a group that the agent found but did not recommend. They are kept under a folded
 * line, so a long list of working sources does not bury the recommended ones.
 */
/** Said under an earlier proposal that was not applied, once a newer one stands below it. */
export const REPLACED_NOTE = 'Replaced by the newer proposal below. Nothing from this one was written.'

function foldedRows(group: ProposalGroup, locked: boolean): ProposalItem[] {
  return locked ? [] : group.items.filter((item) => isRow(item) && item.site && !item.selected)
}

/** One proposal. `onApply` writes the reader's choice and resolves with the service's answer. */
export function ProposalCard({
  proposal,
  note,
  after,
  replaced = false,
  onApply,
  onChoice,
}: {
  proposal: AgentProposal
  /** True when the conversation holds a newer proposal: this one is closed and can only be read. */
  replaced?: boolean
  /** The sentence the service returned when this proposal was applied just now, if it was. */
  note?: string
  /** What follows an applied proposal, such as the button that leads on to the next thing to do. */
  after?: ReactNode
  onApply: (choice: ProposalChoice) => Promise<ApplyResult>
  /** Told after each change how the proposal stands: the reader's choice when it differs from what was offered, otherwise null. */
  onChoice?: (proposalId: number, choice: ProposalChoice | null) => void
}) {
  const [chosen, setChosen] = useState<Set<number>>(() => suggested(proposal))
  const [values, setValues] = useState<Record<number, ItemValues>>({})
  const [rows, setRows] = useState<Record<number, OwnRows>>({})
  const [busy, setBusy] = useState(false)
  // Set at once, so a second press in the same tick finds the first request already on its way.
  const sending = useRef(false)
  const [error, setError] = useState<string | null>(null)
  // The service's answer to a press that wrote nothing because it could not take one of the reader's values.
  const [refusal, setRefusal] = useState<ApplyResult | null>(null)
  const locked = proposal.applied || replaced
  const count = chosen.size + countOwnRows(proposal, rows)
  const tooLong = overLimit(proposal, chosen, values)

  // Tell the conversation how this proposal stands, so the next message the reader sends carries it.
  useEffect(() => {
    onChoice?.(proposal.id, locked ? null : standingChoice(proposal, chosen, values, rows))
  }, [onChoice, proposal, locked, chosen, values, rows])

  const toggle = (index: number) => {
    setChosen((current) => {
      const next = new Set(current)
      if (next.has(index)) next.delete(index)
      else next.add(index)
      return next
    })
  }

  /** Keep a changed value; changing a row that is switched off switches it on, because the reader wants it. */
  const change = (index: number, key: string, value: FieldValue) => {
    setValues((current) => ({ ...current, [index]: { ...current[index], [key]: value } }))
    setChosen((current) => (current.has(index) ? current : new Set(current).add(index)))
  }

  /** Keep what the reader typed into one row of their own, with one empty row left at the end. */
  const typeInto = (group: number, id: number, key: string, text: string) => {
    setRows((current) => {
      const now = withEmptyRow(current[group] ?? [])
      return { ...current, [group]: withEmptyRow(now.map((row) => (row.id === id ? { ...row, text: { ...row.text, [key]: text } } : row))) }
    })
  }

  const apply = async () => {
    if (sending.current) return
    sending.current = true
    setBusy(true)
    setError(null)
    try {
      const result = await onApply(buildChoice(proposal, chosen, values, rows))
      setRefusal(result.applied ? null : result)
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      sending.current = false
      setBusy(false)
    }
  }

  const row = (item: ProposalItem) => (
    <ProposalRow key={item.index} item={item} on={chosen.has(item.index)} values={values[item.index]} disabled={locked || busy} onToggle={() => toggle(item.index)} onChange={(key, value) => change(item.index, key, value)} />
  )

  return (
    <div className="r-prop">
      {proposal.intro && <p className="r-prop__intro">{proposal.intro}</p>}
      {proposal.groups.map((group, position) => {
        const folded = foldedRows(group, locked)
        const shown = group.items.filter((item) => !folded.includes(item))
        const chips = shown.filter((item) => !isRow(item))
        const add = group.add
        return (
          <div key={`${group.label}-${position}`}>
            <p className="r-prop__kind">{group.label}</p>
            {shown.filter(isRow).map(row)}
            {folded.length > 0 && (
              <details className="r-prop__fold">
                <summary>
                  {folded.every((item) => !item.checks?.includes(UNTESTED)) ? 'More tested sources' : 'More sources'} ({folded.length})
                </summary>
                {folded.map(row)}
              </details>
            )}
            {chips.length > 0 && (
              <div className="r-prop__chips" role="group" aria-label={group.label}>
                {chips.map((item) => (
                  <ProposalChip key={item.index} item={item} pressed={chosen.has(item.index)} disabled={locked || busy} startOpen={group.items.length === 1} onToggle={() => toggle(item.index)} />
                ))}
              </div>
            )}
            {(group.unread?.length ?? 0) > 0 && (
              <ul className="r-prop__unread">
                {group.unread?.map((entry) => (
                  <li key={entry.site}>
                    <strong>{entry.site}</strong> <span>{entry.reason}</span>
                  </li>
                ))}
              </ul>
            )}
            {add &&
              !locked &&
              withEmptyRow(rows[position] ?? []).map((own) => (
                <ProposalOwnRow key={own.id} add={add} row={own.text} disabled={busy} onChange={(key, text) => typeInto(position, own.id, key, text)} />
              ))}
          </div>
        )
      })}
      {!proposal.applied && replaced ? (
        <p className="r-prop__note">{REPLACED_NOTE}</p>
      ) : locked ? (
        <>
          <StepList steps={proposal.applied_steps} label="Changes made" />
          {note && <p className="r-prop__note">{note}</p>}
          {after}
        </>
      ) : (
        <>
          <Button size="sm" variant="primary" disabled={busy || count === 0 || tooLong} onClick={() => void apply()}>
            {`${proposal.button} (${count})`}
          </Button>
          {refusal && (
            <div role="alert">
              <p className="r-msg__error">{refusal.message}</p>
              <StepList steps={refusal.steps} label="Not written" />
            </div>
          )}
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
