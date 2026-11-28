// SaveNoteButton: "Save note" in the bar above an open story. It writes the story as one new note file
// into the folder for saved notes, after a small window that names the file and asks which project the
// story relates to, if any. Without a folder the button is switched off and its tip says where to choose
// one. Saving again writes a second file and never replaces the first.
import { useEffect, useState } from 'react'
import { getNotePreview, saveNote } from '../api/client'
import { errorMessage } from '../api/errors'
import type { NotePreview, SavedNoteInfo } from '../api/types'
import { useProjectNames } from '../filing/useProjectNames'
import { useNotesFolder } from '../state/notesFolder'
import { Button, Dialog, Select, toast } from '../ui'

export interface SaveNoteButtonProps {
  itemId: number
  /** The last note saved for this story, as the service reported it with the story. */
  saved: SavedNoteInfo | null | undefined
}

const NO_FOLDER_TIP = 'Choose a folder for saved notes first: Settings, then Saved notes.'

/** The button and its small window. */
export function SaveNoteButton({ itemId, saved }: SaveNoteButtonProps) {
  const folder = useNotesFolder()
  const [open, setOpen] = useState(false)
  // The name of a note saved during this visit; the story itself is not loaded again for it.
  const [savedNow, setSavedNow] = useState<string | null>(null)
  const ready = folder !== null && folder.found
  const done = savedNow !== null || Boolean(saved)

  return (
    // The tip sits on the wrapper, because a switched-off button shows none of its own.
    <span title={ready ? (done ? 'A note was saved for this story. Save another one.' : 'Write this story as a note into your folder for saved notes') : NO_FOLDER_TIP}>
      <Button variant="quiet" size="sm" disabled={!ready} onClick={() => setOpen(true)}>
        {done ? 'Note saved' : 'Save note'}
      </Button>
      {open && <SaveNoteDialog itemId={itemId} onClose={() => setOpen(false)} onSaved={setSavedNow} />}
    </span>
  )
}

interface SaveNoteDialogProps {
  itemId: number
  onClose: () => void
  onSaved: (name: string) => void
}

/** The small window: the file's name, the related project, and Save note. */
function SaveNoteDialog({ itemId, onClose, onSaved }: SaveNoteDialogProps) {
  const projectNames = useProjectNames()
  const [preview, setPreview] = useState<NotePreview | null>(null)
  const [project, setProject] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    getNotePreview(itemId, controller.signal).then(
      (answer) => {
        if (controller.signal.aborted) return
        setPreview(answer)
        // The reader's own note on the story names a project: start from it.
        if (answer.project_hint) setProject(answer.project_hint)
      },
      (cause) => {
        if (!controller.signal.aborted) setError(errorMessage(cause))
      },
    )
    return () => controller.abort()
  }, [itemId])

  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      const written = await saveNote(itemId, project || undefined)
      onSaved(written.name)
      toast(`Saved as ${written.name}`)
      onClose()
    } catch (cause) {
      setError(errorMessage(cause))
      setBusy(false)
    }
  }

  const options = [{ value: '', label: 'None' }, ...projectNames.map((name) => ({ value: name, label: name }))]

  return (
    <Dialog
      open
      onClose={onClose}
      title="Save note"
      footer={
        <>
          <Button variant="quiet" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="primary" onClick={() => void save()} disabled={busy || preview === null}>
            {busy ? 'Saving…' : 'Save note'}
          </Button>
        </>
      }
    >
      <div className="r-savenote">
        <p className="r-meta">Spyglass writes one new file into your folder for saved notes. It never changes or deletes a file of yours.</p>
        {preview?.name && (
          <p className="r-savenote__file">
            <span className="r-meta">File</span> {preview.name}
          </p>
        )}
        {preview?.saved && <p className="r-meta">A note was already saved for this story: {preview.saved.name}. This writes a second file.</p>}
        <Select label="Related project" value={project} options={options} onChange={setProject} />
        {projectNames.length === 0 && <p className="r-meta">You have no projects yet. You can add them on the Profile page, under Your projects.</p>}
        {error && (
          <p className="r-error-text" role="alert">
            {error}
          </p>
        )}
      </div>
    </Dialog>
  )
}
