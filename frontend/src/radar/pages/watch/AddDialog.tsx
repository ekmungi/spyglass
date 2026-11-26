// AddDialog: the one door for adding to Watch. It offers three choices (find who matters for a
// subject, follow a subject, add one organisation) and shows the chosen step inside the same dialog.
import { useId, useState } from 'react'
import { Button, Dialog } from '../../ui'
import type { DiscoverResult, EntryFields } from './api'
import { DiscoverPane } from './DiscoverPane'
import { EntityForm } from './EntityForm'
import { FollowPane, type FollowFields } from './FollowPane'

/** The dialog's steps: the three choices, then the chosen way to add. */
export type AddStep = 'choose' | 'discover' | 'follow' | 'organisation'

const CHOICES: { step: Exclude<AddStep, 'choose'>; title: string; body: string }[] = [
  { step: 'discover', title: 'Find who matters for a subject', body: 'Name a subject and Spyglass proposes the organisations to watch for it.' },
  { step: 'follow', title: 'Follow a subject', body: 'Search the news for a subject every day, such as a technique or a product.' },
  { step: 'organisation', title: 'Add one organisation', body: 'A company, lab or regulator you already know.' },
]

const TITLES: Record<AddStep, string> = {
  choose: 'Add to Watch',
  discover: 'Find who matters for a subject',
  follow: 'Follow a subject',
  organisation: 'Add one organisation',
}

export interface AddDialogProps {
  /** The step it opens at; the three choices unless given (Back always returns to them). */
  start?: AddStep
  /** Group names already in use, offered as suggestions for a new organisation. */
  categories: string[]
  onClose: () => void
  discover: (topic: string) => Promise<DiscoverResult>
  /** The register changed (discovery stored new suggestions), so the page should reload it. */
  onDiscovered: () => void
  onFollow: (fields: FollowFields) => Promise<void>
  onAddOrganisation: (fields: EntryFields) => Promise<void>
}

/** Mount it while it should be open (it starts at `start` each time). */
export function AddDialog({ start = 'choose', categories, onClose, discover, onDiscovered, onFollow, onAddOrganisation }: AddDialogProps) {
  const [step, setStep] = useState<AddStep>(start)
  const [saving, setSaving] = useState(false)
  const formId = useId()
  const back = () => setStep('choose')

  return (
    <Dialog open onClose={onClose} title={TITLES[step]} contentKey={step}>
      {step === 'choose' && (
        <ul className="rw-choices">
          {CHOICES.map((choice) => (
            <li key={choice.step}>
              <button type="button" className="rw-choice" onClick={() => setStep(choice.step)}>
                <span className="rw-choice__title">{choice.title}</span>
                <span className="rw-choice__body">{choice.body}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {step === 'discover' && <DiscoverPane discover={discover} onDone={onDiscovered} onBack={back} onLeave={onClose} />}
      {step === 'follow' && <FollowPane onFollow={onFollow} onBack={back} />}
      {step === 'organisation' && (
        <>
          <EntityForm entry={null} categories={categories} formId={formId} onSave={onAddOrganisation} onSavingChange={setSaving} />
          <div className="r-dialog__footer">
            <Button variant="quiet" onClick={back} disabled={saving}>
              Back
            </Button>
            <Button variant="primary" type="submit" form={formId} disabled={saving}>
              Add
            </Button>
          </div>
        </>
      )}
    </Dialog>
  )
}
