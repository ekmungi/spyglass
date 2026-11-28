// ProjectsReview: the small screen "Which of these are projects?". It says what Spyglass concluded about the
// chosen folder and why, lets the reader switch between several projects and one project, tick the folders
// that are projects and say what each is about. Nothing is stored before "Keep". In the unclear case it asks
// the reader, and offers to ask the assistant, which is sent the names only.
import { useState } from 'react'
import { askAboutFolder, putProjectsReview } from '../../api/client'
import { errorMessage } from '../../api/errors'
import type { FolderAnswer, FolderHolds, ProjectsResponse, ProjectsReview as Review } from '../../api/types'
import { Button, Dialog } from '../../ui'
import { MAX_DESCRIPTION } from './projectsDraft'

export interface ProjectsReviewProps {
  /** What Spyglass read in the folder. */
  review: Review
  onClose: () => void
  /** The projects as the service stored them after "Keep". */
  onKept: (overview: ProjectsResponse) => void
}

interface Row {
  name: string
  description: string
  ticked: boolean
}

const PLACEHOLDER = 'What is this project about? The AI sees this text.'

/** The sentence that says what Spyglass concluded, before its reason. */
function conclusion(signs: Review['signs']): string {
  if (signs === 'several') return 'Spyglass thinks this folder holds several projects.'
  if (signs === 'one') return 'Spyglass thinks this folder is one project.'
  return 'Spyglass could not tell whether this folder is one project or holds several.'
}

/** "Keep 1 project" or "Keep 3 projects". */
const keepLabel = (count: number) => (count === 1 ? 'Keep 1 project' : `Keep ${count} projects`)

/** The review screen for one folder. */
export function ProjectsReview({ review, onClose, onKept }: ProjectsReviewProps) {
  const [holds, setHolds] = useState<FolderHolds | null>(review.holds === 'unclear' ? null : review.holds)
  const [rows, setRows] = useState<Row[]>(() => review.several.map(({ name, description, ticked }) => ({ name, description, ticked })))
  const [oneText, setOneText] = useState(review.one.description)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [asking, setAsking] = useState(false)
  const [answer, setAnswer] = useState<FolderAnswer | null>(null)

  const ticked = rows.filter((row) => row.ticked)
  const keeping = holds === 'one' ? 1 : ticked.length
  const hasNew = review.several.some((row) => row.new)

  const editRow = (index: number, patch: Partial<Row>) => setRows((all) => all.map((row, i) => (i === index ? { ...row, ...patch } : row)))
  const tickAll = (on: boolean) => setRows((all) => all.map((row) => ({ ...row, ticked: on })))

  const ask = async () => {
    setAsking(true)
    setError(null)
    try {
      const reply = await askAboutFolder(review.folder)
      setAnswer(reply)
      setHolds(reply.holds)
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setAsking(false)
    }
  }

  const keep = async () => {
    if (holds === null) return
    setBusy(true)
    setError(null)
    try {
      const kept = holds === 'one' ? [{ name: review.one.name, description: oneText.trim() }] : ticked.map((row) => ({ name: row.name, description: row.description.trim() }))
      const ignored = holds === 'one' ? [] : rows.filter((row) => !row.ticked).map((row) => row.name)
      onKept(await putProjectsReview({ folder: review.folder, holds, kept, ignored }))
    } catch (cause) {
      setError(errorMessage(cause))
      setBusy(false)
    }
  }

  const footer = (
    <>
      {holds === 'several' && (
        <span className="r-meta rpr-review__count">
          {ticked.length} of {rows.length} ticked. The others are ignored.
        </span>
      )}
      <Button variant="quiet" onClick={onClose} disabled={busy}>
        Cancel
      </Button>
      <Button variant="primary" onClick={() => void keep()} disabled={busy || holds === null}>
        {busy ? 'Keeping…' : keepLabel(keeping)}
      </Button>
    </>
  )

  return (
    <Dialog open onClose={onClose} title="Which of these are projects?" footer={footer}>
      <div className="rpr-review">
        <p className="r-meta rpr-review__lead">
          {conclusion(review.signs)} {review.reason} Spyglass read the names in <b>{review.name}</b> and, where a folder has one, its project note: a
          note named like the folder, or named README, index, about, overview or project. It opened none of your other documents.
        </p>
        {!review.first_time && hasNew && (
          <p className="r-meta rpr-review__lead">Your earlier choices are kept. A new folder is not a project until you tick it.</p>
        )}

        <div className="rpr-review__tools">
          <span className="rpr-choice" role="group" aria-label="What this folder holds">
            <span className="r-meta">{holds === null ? 'Is this folder one project, or does it hold several?' : 'This folder holds'}</span>
            <button type="button" aria-pressed={holds === 'several'} onClick={() => setHolds('several')}>
              Several projects
            </button>
            <button type="button" aria-pressed={holds === 'one'} onClick={() => setHolds('one')}>
              One project
            </button>
          </span>
          {holds === 'several' && rows.length > 0 && (
            <span className="rpr-review__select">
              <Button variant="quiet" size="sm" onClick={() => tickAll(true)}>
                Select all
              </Button>
              <Button variant="quiet" size="sm" onClick={() => tickAll(false)}>
                Select none
              </Button>
            </span>
          )}
        </div>

        {review.can_ask && review.signs === 'unclear' && (
          <div className="rpr-review__ask">
            <Button size="sm" onClick={() => void ask()} disabled={asking || busy}>
              {asking ? 'Asking…' : 'Ask the assistant'}
            </Button>
            <span className="r-meta">This sends the names of the files and folders in this folder to your AI engine. No file is opened.</span>
          </div>
        )}
        {answer && (
          <p className="r-meta rpr-review__answer" role="status">
            The assistant thinks this folder {answer.holds === 'one' ? 'is one project' : 'holds several projects'}
            {answer.reason ? `: ${answer.reason}` : '.'} You can still change it above.
          </p>
        )}
        {error && (
          <p className="r-error-text" role="alert">
            {error}
          </p>
        )}

        {holds === 'several' && (
          <ul className="rpr-review__list">
            {rows.length === 0 && <li className="r-meta">This folder holds no folders, so there is nothing to tick.</li>}
            {rows.map((row, index) => {
              const found = review.several[index]
              return (
                <li key={row.name} className={row.ticked ? 'rpr-rrow' : 'rpr-rrow rpr-rrow--off'}>
                  <input type="checkbox" checked={row.ticked} aria-label={`${row.name} is a project`} onChange={(event) => editRow(index, { ticked: event.target.checked })} />
                  <span className="rpr-rrow__name">
                    <span>
                      {row.name} {found.new && <span className="rpr-new">New</span>}
                    </span>
                    <small>{found.files === 1 ? '1 file' : `${found.files} files`}</small>
                  </span>
                  <span className="rpr-project__line">
                    <textarea
                      className="r-textarea"
                      rows={2}
                      maxLength={MAX_DESCRIPTION}
                      value={row.description}
                      placeholder={PLACEHOLDER}
                      aria-label={`About ${row.name}`}
                      onChange={(event) => editRow(index, { description: event.target.value })}
                    />
                    {found.from_note && row.description === found.description && <span className="r-meta">From the note {found.note ?? `${row.name}.md`} in this folder</span>}
                  </span>
                </li>
              )
            })}
          </ul>
        )}
        {holds === 'several' && review.truncated && <p className="r-meta">This folder holds more folders than Spyglass lists. Only the first {rows.length} are shown.</p>}

        {holds === 'one' && (
          <>
            <p className="r-meta rpr-review__lead">
              The folder <b>{review.one.name}</b> counts as one project. Spyglass does not search the folders inside it.
            </p>
            <ul className="rpr-review__list">
              <li className="rpr-rrow rpr-rrow--one">
                <span className="rpr-rrow__name">
                  <span>{review.one.name}</span>
                  <small>{review.one.files === 1 ? '1 file' : `${review.one.files} files`}</small>
                </span>
                <span className="rpr-project__line">
                  <textarea
                    className="r-textarea"
                    rows={2}
                    maxLength={MAX_DESCRIPTION}
                    value={oneText}
                    placeholder={PLACEHOLDER}
                    aria-label={`About ${review.one.name}`}
                    onChange={(event) => setOneText(event.target.value)}
                  />
                  {review.one.from_note && oneText === review.one.description && <span className="r-meta">From the note {review.one.note ?? `${review.one.name}.md`} in this folder</span>}
                </span>
              </li>
            </ul>
          </>
        )}
      </div>
    </Dialog>
  )
}
