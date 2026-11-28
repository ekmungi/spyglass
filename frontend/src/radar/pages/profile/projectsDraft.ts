// projectsDraft: the limits of a project's texts and the comparison that decides whether the projects
// list has unsaved edits.
import type { ProjectRow } from '../../api/types'

/** The longest description of a project. */
export const MAX_DESCRIPTION = 600
/** The longest name of a project. */
export const MAX_NAME = 80

/** True when two lists name the same projects with the same descriptions (what "unsaved" means here). */
export function sameProjects(a: readonly ProjectRow[], b: readonly ProjectRow[]): boolean {
  return a.length === b.length && a.every((row, index) => row.name === b[index].name && row.description === b[index].description)
}

/** The first problem that stops the list from being saved, as a sentence, or null when there is none. */
export function projectsProblem(rows: readonly ProjectRow[]): string | null {
  const seen = new Set<string>()
  for (const row of rows) {
    const name = row.name.trim()
    if (!name) return 'Give every project a name, or take the empty row off the list.'
    if (seen.has(name.toLowerCase())) return `The project ${name} is listed twice.`
    seen.add(name.toLowerCase())
  }
  return null
}
