// AreaDetails: the details of an area as a row of chips that can be removed, with a field to add one.
// A detail is a narrower thing inside the area (for example "Radiology AI" in "Medical imaging"); none
// is ever required.
import { useId, useState } from 'react'
import { Button, IconButton, IconClose, Pill } from '../../ui'
import { LIMITS } from '../profile/validate'

export interface AreaDetailsProps {
  details: readonly string[]
  onChange: (details: string[]) => void
}

/** The chips of the details and the field that adds one; Enter in the field adds it too. */
export function AreaDetails({ details, onChange }: AreaDetailsProps) {
  const inputId = useId()
  const [text, setText] = useState('')
  const [problem, setProblem] = useState<string | null>(null)

  const add = () => {
    const name = text.trim()
    if (!name) return
    if (name.length > LIMITS.topicName) return setProblem(`Keep a detail under ${LIMITS.topicName} characters.`)
    if (details.some((entry) => entry.toLowerCase() === name.toLowerCase())) return setProblem('This detail is already there.')
    onChange([...details, name])
    setText('')
    setProblem(null)
  }

  return (
    <div className="r-field">
      <label htmlFor={inputId}>Add a detail</label>
      <div className="rf-adddetail">
        <input
          id={inputId}
          className="r-input"
          value={text}
          placeholder="For example: Radiology AI"
          aria-invalid={problem ? true : undefined}
          onChange={(event) => {
            setText(event.target.value)
            setProblem(null)
          }}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault()
              add()
            }
          }}
        />
        <Button variant="secondary" disabled={!text.trim()} onClick={add}>
          Add detail
        </Button>
      </div>
      {problem && <span className="r-error-text">{problem}</span>}
      {details.length > 0 ? (
        <ul className="rf-details" aria-label="Details">
          {details.map((detail) => (
            <li key={detail} className="rf-detail">
              <Pill>{detail}</Pill>
              <IconButton label={`Remove detail ${detail}`} icon={<IconClose size={14} />} size="sm" onClick={() => onChange(details.filter((entry) => entry !== detail))} />
            </li>
          ))}
        </ul>
      ) : (
        <span className="r-meta">No details. They are optional: a detail narrows what Spyglass looks for inside the area.</span>
      )}
    </div>
  )
}
