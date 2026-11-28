// useProjectsDraft: the "Your projects" list as the Profile page holds it. It loads the kept projects with
// their folder, keeps the reader's unsaved edits over them, and saves them through the projects call, so the
// page's one Save bar can save, discard and count them together with the rest of the profile.
import { useState } from 'react'
import type { ProjectRow, ProjectsResponse } from '../../api/types'
import { useLoad, type LoadState } from '../sources/useLoad'
import { loadProjectsOverview, saveProjects } from './api'
import { projectsProblem, sameProjects } from './projectsDraft'

export interface ProjectsDraft {
  load: LoadState<ProjectsResponse | null>
  /** The folder and what was found in it, as the service last reported it; null until loaded. */
  overview: ProjectsResponse | null
  /** The rows as the service last confirmed them; null until loaded, and when this copy has no projects. */
  saved: ProjectRow[] | null
  /** The rows as the reader sees them: the unsaved edits over the saved rows. */
  current: ProjectRow[]
  /** True when the reader changed, added or removed a row since the last save or discard. */
  dirty: boolean
  /** How many projects are kept, which is what the assistant sees now; null until loaded. */
  count: number | null
  /** Apply one edit to the current rows. */
  edit: (update: (rows: ProjectRow[]) => ProjectRow[]) => void
  /** Go back to the saved rows. */
  discard: () => void
  /** Send the current rows to the service. Throws when the save fails, and the edits then stay. */
  save: () => Promise<void>
  /** Take over what the service answered after a review or after the folder was forgotten. */
  replace: (overview: ProjectsResponse) => void
}

/** The projects of the Profile page: loaded once, edited in memory, saved on the page's Save. */
export function useProjectsDraft(): ProjectsDraft {
  const load = useLoad<ProjectsResponse | null>((signal) => loadProjectsOverview(signal))
  const overview = load.data
  const saved = overview ? overview.projects : null
  const [draft, setDraft] = useState<ProjectRow[] | null>(null)
  const current = draft ?? saved ?? []
  const dirty = saved !== null && draft !== null && !sameProjects(draft, saved)
  const count = saved === null ? null : saved.length

  const edit = (update: (rows: ProjectRow[]) => ProjectRow[]) => setDraft(update(current))
  const discard = () => setDraft(null)
  const replace = (next: ProjectsResponse) => {
    load.replace(next)
    setDraft(null)
  }

  const save = async () => {
    const problem = projectsProblem(current)
    if (problem) throw new Error(problem)
    replace(await saveProjects(current))
  }

  return { load, overview, saved, current, dirty, count, edit, discard, save, replace }
}
