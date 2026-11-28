// ProjectsSection: "Your projects" on the Profile page. The reader lets Spyglass read one folder, adds projects
// by hand, or both. The assistant may tell the reader that an item could help a project, and it only ever
// sees the name and the description of the projects kept here. The page holds the list (useProjectsDraft)
// and its one Save bar saves edits to it; the review screen of a folder stores its own result at once.
import { useState } from 'react'
import type { ProjectRow, ProjectsReview as Review } from '../../api/types'
import { Button, IconAdd, SectionRow, Skeleton, toast } from '../../ui'
import { ProjectsFolder } from './ProjectsFolder'
import { ProjectsReview } from './ProjectsReview'
import { MAX_DESCRIPTION, MAX_NAME } from './projectsDraft'
import type { ProjectsDraft } from './useProjectsDraft'

export interface ProjectsSectionProps {
  /** The projects as the page holds them: loaded rows, unsaved edits and the edit function. */
  projects: ProjectsDraft
}

/** "1 project" or "3 projects". */
const countLabel = (count: number) => (count === 1 ? '1 project' : `${count} projects`)

/** The Your projects section: the folder, the kept projects and their descriptions; saving is the page's job. */
export function ProjectsSection({ projects }: ProjectsSectionProps) {
  const { load, saved, current, edit } = projects
  const [review, setReview] = useState<Review | null>(null)

  const change = (index: number, patch: Partial<ProjectRow>) => edit((rows) => rows.map((row, i) => (i === index ? { ...row, ...patch } : row)))

  let body
  if (load.error && !load.data) {
    body = (
      <div className="rpr-error" role="alert">
        <p className="r-error-text">{load.error}</p>
        <Button onClick={load.reload}>Try again</Button>
      </div>
    )
  } else if (load.loading && saved === null) {
    body = (
      <div aria-busy="true" aria-label="Loading your projects">
        <Skeleton lines={3} />
      </div>
    )
  } else if (saved === null) {
    body = <p className="r-meta rpr-empty">Projects are not available in this copy of Spyglass yet.</p>
  } else {
    body = (
      <>
        <ProjectsFolder projects={projects} onReview={setReview} />
        {current.length === 0 ? (
          <p className="r-meta rpr-empty">
            No projects yet. Choose a folder, and Spyglass shows the folders inside it for you to tick. Or add your projects by hand, without sharing any
            folder.
          </p>
        ) : (
          <ul className="r-rows">
            {current.map((row, index) => (
              <li key={index} className="rpr-row">
                <div className="rpr-project">
                  {row.from_folder ? (
                    <span className="rpr-project__name">{row.name}</span>
                  ) : (
                    <input
                      className="r-input"
                      value={row.name}
                      maxLength={MAX_NAME}
                      placeholder="Name of the project"
                      aria-label="Name of the project"
                      onChange={(event) => change(index, { name: event.target.value })}
                    />
                  )}
                  <div className="rpr-project__line">
                    <textarea
                      className="r-textarea"
                      rows={2}
                      value={row.description}
                      maxLength={MAX_DESCRIPTION}
                      placeholder="What is this project about? The AI sees this text."
                      aria-label={`About ${row.name || 'this project'}`}
                      onChange={(event) => change(index, { description: event.target.value })}
                    />
                    {!row.description.trim() && <span className="r-meta">No description yet, so Spyglass can match stories to this project by its name only.</span>}
                    {row.missing && <span className="r-meta">Its folder was not found in your projects folder.</span>}
                  </div>
                  <Button variant="quiet" size="sm" aria-label={`Take ${row.name || 'this project'} off your projects`} onClick={() => edit((rows) => rows.filter((_, i) => i !== index))}>
                    Remove
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
        <Button
          variant="quiet"
          size="sm"
          className="rpr-more"
          icon={<IconAdd size={14} />}
          onClick={() => edit((rows) => [...rows, { name: '', description: '', in_vault: true, from_folder: false }])}
        >
          Add a project
        </Button>
      </>
    )
  }

  // The count says what the assistant sees now, so it is read from the saved rows, not from the edits.
  return (
    <SectionRow id="profile-projects" title="Your projects" note={saved !== null && saved.length > 0 ? countLabel(saved.length) : 'Optional'} defaultOpen keepOpen={projects.dirty}>
      <p className="rpr-lede r-meta">
        The assistant can tell you when an item could help one of your projects. Let Spyglass read a folder, add projects by hand, or do both. The AI
        sees the name and the description of the projects listed here, and nothing else.
      </p>
      {body}
      {review && (
        <ProjectsReview
          key={review.folder}
          review={review}
          onClose={() => setReview(null)}
          onKept={(overview) => {
            projects.replace(overview)
            setReview(null)
            toast(`Kept. ${countLabel(overview.projects.length)} on your list.`)
          }}
        />
      )}
    </SectionRow>
  )
}
