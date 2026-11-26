// FollowPane: the Add dialog's "Follow a subject" step: a name, the phrase to search for, and the section it belongs to.
import { useId, useState, type FormEvent } from 'react'
import { errorMessage } from '../../api/errors'
import { useProfileSectionChoices } from '../../hooks/useProfileSections'
import { Button, Select } from '../../ui'
import { SectionChoiceNote } from './NoSectionsNote'

export interface FollowFields {
  label: string
  query: string
  section: string
}

export interface FollowPaneProps {
  /** Follow the subject; rejects with a readable message on failure. */
  onFollow: (fields: FollowFields) => Promise<void>
  onBack: () => void
}

/** A small form. The search phrase falls back to the name when left empty. */
export function FollowPane({ onFollow, onBack }: FollowPaneProps) {
  const [label, setLabel] = useState('')
  const [query, setQuery] = useState('')
  // The choices are the sections stored in the profile; until one is picked the first is used.
  const loaded = useProfileSectionChoices()
  const choices = loaded.sections.map((entry) => ({ value: entry.key, label: entry.label || entry.key }))
  const [picked, setSection] = useState('')
  const section = choices.some((choice) => choice.value === picked) ? picked : (choices[0]?.value ?? '')
  const [problem, setProblem] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const labelId = useId()
  const queryId = useId()

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const name = label.trim()
    if (!name) {
      setProblem('Give the subject a name first.')
      return
    }
    setSaving(true)
    setProblem(null)
    try {
      await onFollow({ label: name, query: query.trim() || name, section })
    } catch (cause) {
      setProblem(errorMessage(cause))
      setSaving(false)
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      <p className="r-meta rw-pane-lead">Spyglass searches the news for this subject every day and puts what it finds in your Feed.</p>
      <div className="r-field">
        <label htmlFor={labelId}>Name</label>
        <input
          id={labelId}
          className="r-input"
          value={label}
          autoFocus
          placeholder="For example protein structure prediction"
          onChange={(event) => setLabel(event.target.value)}
        />
      </div>
      <div className="r-field">
        <label htmlFor={queryId}>Search phrase</label>
        <input
          id={queryId}
          className="r-input"
          value={query}
          placeholder="Leave empty to search for the name"
          onChange={(event) => setQuery(event.target.value)}
        />
      </div>
      <div className="r-field">
        {choices.length > 0 ? <Select label="Section" value={section} onChange={setSection} options={choices} /> : <SectionChoiceNote status={loaded.status} error={loaded.error} />}
      </div>
      {problem && (
        <p className="r-error-text" role="alert">
          {problem}
        </p>
      )}
      <div className="r-dialog__footer">
        <Button variant="quiet" onClick={onBack} disabled={saving}>
          Back
        </Button>
        <Button variant="primary" type="submit" disabled={saving || choices.length === 0}>
          Follow
        </Button>
      </div>
    </form>
  )
}
