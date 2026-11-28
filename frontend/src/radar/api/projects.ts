// projects: reading and saving the reader's kept projects. A 404 from the service (an older copy
// without this address) is an answer, not a failure: it reads as null.
import { getProjectsOverview, putProjects } from './client'
import { isMissing } from './errors'
import type { ProjectRow, ProjectsResponse } from './types'

/** The kept projects with their folder, or null when this copy of the service has no projects yet. */
export async function loadProjectsOverview(signal?: AbortSignal): Promise<ProjectsResponse | null> {
  try {
    return await getProjectsOverview(signal)
  } catch (cause) {
    if (isMissing(cause)) return null
    throw cause
  }
}

/** The kept projects alone, or null when this copy of the service has no projects yet. */
export async function loadProjects(signal?: AbortSignal): Promise<ProjectRow[] | null> {
  return (await loadProjectsOverview(signal))?.projects ?? null
}

/** Save the kept projects; a row without a name is left out. `clearFolder` forgets the projects folder. */
export async function saveProjects(rows: readonly ProjectRow[], clearFolder = false): Promise<ProjectsResponse> {
  const projects = rows.filter((row) => row.name.trim()).map((row) => ({ name: row.name.trim(), description: row.description.trim() }))
  return putProjects({ projects, ...(clearFolder && { clear_folder: true }) })
}
