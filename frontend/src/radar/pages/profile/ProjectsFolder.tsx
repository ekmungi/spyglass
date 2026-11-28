// ProjectsFolder: the optional folder that holds the reader's projects, on the Profile tab "Your projects".
// The one button reads Browse and opens the window to choose a folder; after typing it reads "Read folder",
// and with the box emptied it reads "Forget folder". Reading a folder stores nothing: it opens the review
// screen. Under the box one line says what Spyglass found in the stored folder.
import { useId, useState, type FormEvent } from 'react'
import { pickFolder, readProjectsFolder } from '../../api/client'
import { errorMessage } from '../../api/errors'
import type { ProjectsReview } from '../../api/types'
import { Button } from '../../ui'
import { saveProjects } from './api'
import type { ProjectsDraft } from './useProjectsDraft'

export interface ProjectsFolderProps {
  projects: ProjectsDraft
  /** Open the review screen for what Spyglass read in a folder. */
  onReview: (review: ProjectsReview) => void
}

/** "1 folder" or "3 folders". */
const folders = (count: number) => (count === 1 ? '1 folder' : `${count} folders`)

/** The line about the stored folder: what is inside, and how much of it the reader keeps. */
function foundLine(projects: ProjectsDraft): string | null {
  const overview = projects.overview
  if (!overview?.folder) return null
  if (!overview.folder_found) return 'Spyglass cannot find this folder now. Your projects are kept.'
  const inside = overview.inside ?? 0
  if (overview.holds === 'one') {
    return inside === 0 ? 'This folder counts as one project.' : `This folder counts as one project. The ${folders(inside)} inside it ${inside === 1 ? 'is' : 'are'} not searched.`
  }
  const kept = (projects.saved ?? []).filter((row) => row.from_folder && !row.missing).length
  const fresh = overview.new?.length ?? 0
  return `${folders(inside)} inside. ${kept} ${kept === 1 ? 'is your project' : 'are your projects'}, ${overview.ignored ?? 0} ${(overview.ignored ?? 0) === 1 ? 'is' : 'are'} ignored${fresh ? `, ${fresh} ${fresh === 1 ? 'is' : 'are'} new` : ''}.`
}

/** The folder box, its button, and the lines about what was found. */
export function ProjectsFolder({ projects, onReview }: ProjectsFolderProps) {
  const boxId = useId()
  const stored = projects.overview?.folder ?? ''
  const [text, setText] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const shown = text ?? stored
  const typed = shown.trim()
  const changed = typed !== stored
  const fresh = projects.overview?.new ?? []
  // A review stores the list at once, so it must not run over edits the reader has not saved.
  const blocked = projects.dirty

  /** Run one step that may fail, with the button waiting and the failure shown as a sentence. */
  const run = async (step: () => Promise<void>) => {
    setBusy(true)
    setError(null)
    try {
      await step()
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setBusy(false)
    }
  }

  const read = (folder: string) =>
    run(async () => {
      onReview(await readProjectsFolder(folder))
      setText(null)
    })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (blocked || busy) return
    if (changed && typed) void read(typed)
    else if (changed)
      void run(async () => {
        projects.replace(await saveProjects(projects.current, true))
        setText(null)
      })
    else
      void run(async () => {
        const { path } = await pickFolder('projects')
        // The reader closed the window: nothing changes.
        if (path) onReview(await readProjectsFolder(path))
      })
  }

  const label = changed ? (typed ? 'Read folder' : 'Forget folder') : 'Browse'
  const line = foundLine(projects)

  return (
    <div className="rpr-folder">
      <form className="r-field" onSubmit={submit} noValidate>
        <label htmlFor={boxId}>Folder that holds your projects (optional)</label>
        <div className="rpr-folder__box">
          <input
            id={boxId}
            className="r-input rpr-folder__path"
            value={shown}
            title={shown || undefined}
            placeholder="No folder chosen"
            spellCheck={false}
            autoComplete="off"
            readOnly={busy}
            onChange={(event) => {
              if (busy) return
              setText(event.target.value)
              setError(null)
            }}
          />
          <Button type="submit" size="sm" disabled={busy || blocked}>
            {busy ? 'Working…' : label}
          </Button>
        </div>
        {blocked && <span className="r-meta">Save or discard your changes to the list first. Then you can read a folder.</span>}
        {error && (
          <span className="r-error-text" role="alert">
            {error}
          </span>
        )}
      </form>
      {line && (
        <div className="rpr-found">
          <span className="r-meta">{line}</span>
          {projects.overview?.folder_found && (
            <Button size="sm" disabled={busy || blocked} onClick={() => void read(stored)}>
              Review the list
            </Button>
          )}
        </div>
      )}
      {fresh.length > 0 && (
        <div className="rpr-found rpr-found--new">
          <span>
            {fresh.length === 1 ? '1 new folder' : `${fresh.length} new folders`} since you last looked: <b>{fresh.slice(0, 3).join(', ')}</b>
            {fresh.length > 3 ? ' and more' : ''}. {fresh.length === 1 ? 'It is not a project' : 'They are not projects'} until you tick {fresh.length === 1 ? 'it' : 'them'}.
          </span>
          <Button variant="primary" size="sm" disabled={busy || blocked} onClick={() => void read(stored)}>
            Review
          </Button>
        </div>
      )}
    </div>
  )
}
