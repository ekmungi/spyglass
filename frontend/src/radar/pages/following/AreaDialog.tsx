// AreaDialog: one dialog to add an area and to edit one. An area has a name and "What you want to know
// about it"; when editing, its details are a list of chips that can be added and removed. A new area can
// be added with or without asking the assistant to find sources for it at once.
import { useId, useState } from 'react'
import { errorMessage } from '../../api/errors'
import { Button, Dialog } from '../../ui'
import { LIMITS } from '../profile/validate'
import { addArea, setAreaDetails, updateArea } from './api'
import { AreaDetails } from './AreaDetails'
import type { FollowingArea } from './types'

export interface AreaDialogProps {
  open: boolean
  /** The area being edited, or null to add a new one. */
  area: FollowingArea | null
  onClose: () => void
  /** Called after a save, with the area as the service has it and whether the reader asked to find sources for it. */
  onDone: (area: FollowingArea, find: boolean) => void
}

/** The problem with a name and description, in one sentence, or null when they can be saved. */
function problemWith(name: string, description: string): string | null {
  if (!name.trim()) return 'Give the area a name.'
  if (name.trim().length > LIMITS.label) return `Keep the name under ${LIMITS.label} characters.`
  if (description.trim().length > LIMITS.description) return `Keep the description under ${LIMITS.description} characters.`
  return null
}

/** The dialog. Mount it again for each opening (a new `key`), so the fields start from the area. */
export function AreaDialog({ open, area, onClose, onDone }: AreaDialogProps) {
  const base = useId()
  const [name, setName] = useState(area?.label ?? '')
  const [description, setDescription] = useState(area?.description ?? '')
  const [details, setDetails] = useState<string[]>(area?.details ?? [])
  const [problem, setProblem] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  /** Save, and report the area; with `find` the reader also wants sources found for a new area. */
  const save = async (find: boolean) => {
    const invalid = problemWith(name, description)
    if (invalid) return setProblem(invalid)
    setBusy(true)
    setProblem(null)
    try {
      let saved: FollowingArea
      if (area === null) {
        saved = await addArea(name.trim(), description.trim())
      } else {
        saved = area
        if (name.trim() !== area.label || description.trim() !== area.description) {
          saved = await updateArea(area.key, { label: name.trim(), description: description.trim() })
        }
        if (JSON.stringify(details) !== JSON.stringify(area.details)) saved = await setAreaDetails(area.key, details)
      }
      onDone(saved, find)
    } catch (cause) {
      setProblem(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  const footer =
    area === null ? (
      <>
        <Button variant="quiet" onClick={onClose}>
          Cancel
        </Button>
        <Button variant="secondary" disabled={busy} onClick={() => void save(false)}>
          Add
        </Button>
        <Button variant="primary" disabled={busy} onClick={() => void save(true)}>
          Add and find sources
        </Button>
      </>
    ) : (
      <>
        <Button variant="quiet" onClick={onClose}>
          Cancel
        </Button>
        <Button variant="primary" disabled={busy} onClick={() => void save(false)}>
          Save
        </Button>
      </>
    )

  return (
    <Dialog open={open} onClose={onClose} title={area === null ? 'Add an area' : `Edit ${area.label}`} footer={footer}>
      <div className="rf-dialog">
        <div className="r-field">
          <label htmlFor={`${base}-name`}>Name</label>
          <input id={`${base}-name`} className="r-input" value={name} placeholder="For example: AI in healthcare" onChange={(event) => setName(event.target.value)} />
        </div>
        <div className="r-field">
          <label htmlFor={`${base}-description`}>What you want to know about it</label>
          <textarea
            id={`${base}-description`}
            className="r-textarea"
            rows={3}
            value={description}
            placeholder="One or two sentences. Spyglass reads this when it judges the stories."
            onChange={(event) => setDescription(event.target.value)}
          />
        </div>
        {area !== null && <AreaDetails details={details} onChange={setDetails} />}
        {problem && (
          <p className="r-error-text" role="alert">
            {problem}
          </p>
        )}
      </div>
    </Dialog>
  )
}
