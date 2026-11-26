// SectionsEditor: the brief's sections. The name and description are editable, a section can be removed,
// and a new one is added from a name and a description; its key is made from the name and never shown.
import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import type { ProfileSection } from '../../api/types'
import { Button } from '../../ui'
import type { ProfileErrors } from './validate'

export interface SectionsEditorProps {
  sections: readonly ProfileSection[]
  errors: ProfileErrors['sections']
  onChange: (index: number, patch: Partial<ProfileSection>) => void
  onRemove: (index: number) => void
  /** Add a section with this name and description (both already trimmed). */
  onAdd: (label: string, description: string) => void
}

/** A form to add a section, shown first so it is found at once; then one box per section with its name, description and Remove. */
export function SectionsEditor({ sections, errors, onChange, onRemove, onAdd }: SectionsEditorProps) {
  const base = useId()
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [problem, setProblem] = useState<string | null>(null)
  const list = useRef<HTMLUListElement>(null)
  const added = useRef(false)

  // A new section is appended below the present ones, which can be off screen, so bring it into view.
  useEffect(() => {
    if (!added.current) return
    added.current = false
    const last = list.current?.lastElementChild
    if (last instanceof HTMLElement && typeof last.scrollIntoView === 'function') last.scrollIntoView({ block: 'nearest' })
  }, [sections.length])

  const add = (event: FormEvent) => {
    event.preventDefault()
    const label = name.trim()
    if (!label) {
      setProblem('Write a name for the section first.')
      return
    }
    if (sections.some((section) => section.label.trim().toLowerCase() === label.toLowerCase())) {
      setProblem('There is already a section with this name.')
      return
    }
    added.current = true
    onAdd(label, description.trim())
    setName('')
    setDescription('')
    setProblem(null)
  }

  return (
    <div>
      <form className="rpr-add" onSubmit={add} noValidate aria-labelledby={`${base}-add-title`}>
        <p id={`${base}-add-title`} className="rpr-add__title">
          Add a section
        </p>
        <div className="rpr-grid">
          <div className="r-field">
            <label htmlFor={`${base}-new-name`}>
              New section name
            </label>
            <input id={`${base}-new-name`} className="r-input" value={name} placeholder="For example: Healthcare AI" onChange={(event) => setName(event.target.value)} />
          </div>
          <div className="r-field">
            <label htmlFor={`${base}-new-description`}>
              What belongs in the new section
            </label>
            <textarea
              id={`${base}-new-description`}
              className="r-textarea"
              rows={2}
              value={description}
              placeholder="One line on what this section collects"
              onChange={(event) => setDescription(event.target.value)}
            />
          </div>
          <div className="rpr-grid__act">
            <Button type="submit" variant="secondary" size="sm">
              Add section
            </Button>
          </div>
        </div>
        {problem && <span className="r-error-text">{problem}</span>}
      </form>
      {sections.length === 0 && <p className="r-meta rpr-empty">No sections yet. Add the sections your brief is organised into.</p>}
      <ul className="r-rows" ref={list}>
      {sections.map((section, index) => {
        const problem = errors[index] ?? {}
        const labelId = `${base}-label-${index}`
        const descId = `${base}-desc-${index}`
        return (
          <li key={section.key} className="rpr-section">
            <div className="rpr-grid">
              <div className="r-field">
                <label htmlFor={labelId}>
                  Section name
                </label>
                <input
                  id={labelId}
                  className="r-input"
                  value={section.label}
                  aria-invalid={problem.label ? true : undefined}
                  aria-describedby={problem.label ? `${labelId}-error` : undefined}
                  onChange={(event) => onChange(index, { label: event.target.value })}
                />
                {problem.label && (
                  <span id={`${labelId}-error`} className="r-error-text">
                    {problem.label}
                  </span>
                )}
              </div>
              <div className="r-field">
                <label htmlFor={descId}>What belongs here</label>
                <textarea
                  id={descId}
                  className="r-textarea"
                  rows={2}
                  value={section.description}
                  aria-invalid={problem.description ? true : undefined}
                  aria-describedby={problem.description ? `${descId}-error` : undefined}
                  onChange={(event) => onChange(index, { description: event.target.value })}
                />
                {problem.description && (
                  <span id={`${descId}-error`} className="r-error-text">
                    {problem.description}
                  </span>
                )}
              </div>
              <div className="rpr-grid__act">
                <Button variant="quiet" size="sm" aria-label={`Remove section ${section.label || index + 1}`} onClick={() => onRemove(index)}>
                  Remove
                </Button>
              </div>
            </div>
          </li>
        )
      })}
      </ul>
    </div>
  )
}
