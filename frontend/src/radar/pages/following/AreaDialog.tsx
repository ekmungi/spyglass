// AreaDialog: one dialog to add an area and to edit one. An area has a name and "What you want to know
// about it"; when editing, its details are a list of chips that can be added and removed. A new area can
// be added with or without asking the assistant to find sources for it at once. For the reader, editing is
// one Save. If it needs two calls and the second fails, the dialog says what was saved and the page loads
// again, so what it shows is what the service holds.
import { useId, useState } from 'react'
import { errorMessage } from '../../api/errors'
import { Button, Dialog } from '../../ui'
import { LIMITS } from '../profile/validate'
import { addArea, loadFollowing, setAreaDetails, updateArea } from './api'
import { AreaDetails } from './AreaDetails'
import type { FollowingArea } from './types'

export interface AreaDialogProps {
  open: boolean
  /** The area being edited, or null to add a new one. */
  area: FollowingArea | null
  onClose: () => void
  /** The control focus goes back to when the dialog closes. */
  returnFocus?: () => HTMLElement | null
  /** Called after a save, with the area as the service has it and whether the reader asked to find sources for it. */
  onDone: (area: FollowingArea, find: boolean) => void
  /** Called when part of an edit was saved and the rest was not, so the page can load what the service holds. */
  onPartial?: () => void
}

/** The problem with a name and description, in one sentence, or null when they can be saved. */
function problemWith(name: string, description: string): string | null {
  if (!name.trim()) return 'Give the area a name.'
  if (name.trim().length > LIMITS.label) return `Keep the name under ${LIMITS.label} characters.`
  if (description.trim().length > LIMITS.description) return `Keep the description under ${LIMITS.description} characters.`
  return null
}

const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase()

/**
 * The details to store: what the service holds now, without the ones the reader removed and with the ones the
 * reader added. Replacing the whole list from the dialog's own copy would undo a detail added elsewhere
 * (by the assistant) while the dialog was open.
 */
function mergeDetails(held: readonly string[], opened: readonly string[], wanted: readonly string[]): string[] {
  const removed = opened.filter((name) => !wanted.some((entry) => same(entry, name)))
  const added = wanted.filter((name) => !opened.some((entry) => same(entry, name)))
  const kept = held.filter((name) => !removed.some((entry) => same(entry, name)))
  return [...kept, ...added.filter((name) => !kept.some((entry) => same(entry, name)))]
}

/** The dialog. Mount it again for each opening (a new `key`), so the fields start from the area. */
export function AreaDialog({ open, area, onClose, returnFocus, onDone, onPartial }: AreaDialogProps) {
  const base = useId()
  // What the service held when the dialog opened, moved forward by whatever a try has already saved.
  const [opened, setOpened] = useState(area)
  const [name, setName] = useState(area?.label ?? '')
  const [description, setDescription] = useState(area?.description ?? '')
  const [details, setDetails] = useState<string[]>(area?.details ?? [])
  const [problem, setProblem] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  /** Save the details (merged with what the service holds) and return the area as it is then. */
  const saveDetails = async (current: FollowingArea): Promise<FollowingArea> => {
    const held = (await loadFollowing()).areas.find((entry) => entry.key === current.key)?.details ?? current.details
    return setAreaDetails(current.key, mergeDetails(held, current.details, details))
  }

  /** Save, and report the area; with `find` the reader also wants sources found for a new area. */
  const save = async (find: boolean) => {
    const invalid = problemWith(name, description)
    if (invalid) return setProblem(invalid)
    setBusy(true)
    setProblem(null)
    let current = opened
    let renamed = false
    try {
      if (current === null) {
        onDone(await addArea(name.trim(), description.trim()), find)
        return
      }
      if (name.trim() !== current.label || description.trim() !== current.description) {
        current = await updateArea(current.key, { label: name.trim(), description: description.trim() })
        // Remember it, so a second try does not send the same name again.
        setOpened({ ...current, details: opened?.details ?? [] })
        current = { ...current, details: opened?.details ?? [] }
        renamed = true
      }
      const changed = JSON.stringify(details) !== JSON.stringify(current.details)
      onDone(changed ? await saveDetails(current) : current, false)
    } catch (cause) {
      const reason = errorMessage(cause)
      if (renamed) {
        setProblem(`The name and description were saved, but the details were not: ${reason}`)
        onPartial?.()
      } else {
        setProblem(reason)
      }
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
    <Dialog open={open} onClose={onClose} returnFocus={returnFocus} title={area === null ? 'Add an area' : `Edit ${area.label}`} footer={footer}>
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
