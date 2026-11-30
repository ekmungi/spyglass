// RepairBar: the test line of an opened source: "Test now" always, and while the source fails (or its last test
// or read failed) "Try fixes" and "Ask the assistant". A fix that found something shows it with the button that
// uses it. The request to the assistant names the source by its number and its plain reason, never its name,
// because a source's name can be text from outside.
import { openPageAgentWith } from '../../assistant/pageAgentStore'
import { Button } from '../../ui'
import type { FollowingSource } from './types'
import type { TestNote } from './useFollowingChanges'
import { askMessage, offerSentence } from './words'

export interface RepairBarProps {
  source: FollowingSource
  note?: TestNote
  /** True while the source fails, or its last test or "Test and save" read failed. */
  failing: boolean
  /** True while a save of this row is on its way. */
  busy: boolean
  onTest: () => void
  onFix: () => void
  onUseAddress: (address: string) => void
  onFollowAsPage: (address: string) => void
}

/** The test line of the opened row, with the repairs of a failing source. */
export function RepairBar({ source, note, failing, busy, onTest, onFix, onUseAddress, onFollowAsPage }: RepairBarProps) {
  const running = note?.testing === true
  const offer = note?.fix?.offer ?? null
  const reason = note?.fix?.reason_code ?? source.reason ?? 'other'
  return (
    <>
      <span className="rf-editor__label">Test</span>
      <div className="rf-editor__test">
        <div className="rf-editor__buttons">
          <Button variant="secondary" size="sm" disabled={running || busy} onClick={onTest}>
            Test now
          </Button>
          {failing && (
            <Button variant="secondary" size="sm" disabled={running || busy} onClick={onFix}>
              Try fixes
            </Button>
          )}
          {failing && (
            <Button variant="quiet" size="sm" onClick={() => openPageAgentWith('sources', askMessage(source.id, reason), { fresh: true })}>
              Ask the assistant
            </Button>
          )}
        </div>
        <span className={note && !note.ok ? 'rs-problem' : 'rf-testnote'} aria-live="polite">
          {note ? note.text : 'Reads the source once and says here what came back.'}
        </span>
        {offer && (
          <div className="rf-editor__offer">
            <span>{offerSentence(offer)}</span>
            <Button variant="secondary" size="sm" disabled={busy} onClick={() => (offer.kind === 'address' ? onUseAddress(offer.address) : onFollowAsPage(offer.address))}>
              {offer.kind === 'address' ? 'Use this address' : 'Follow as a page source'}
            </Button>
          </div>
        )}
      </div>
    </>
  )
}
