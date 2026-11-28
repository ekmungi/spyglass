// Sample-mode answers for the reader's projects: the kept list, an invented projects folder with its
// review screen, and the check by the assistant, so the Profile tab can be clicked through with ?mock=1.
import type { ProjectRow, ProjectsResponse, ProjectsReview, ReviewRow } from '../api/types'

/** The invented folder a sample review reads. */
const SAMPLE_FOLDER = 'C:/Notes/Projects'

const SEED_PROJECTS: ProjectRow[] = [
  { name: 'Imaging AI', description: 'Notes on AI methods for medical imaging.', in_vault: true, from_folder: false, has_note: false, missing: false },
  { name: 'Agent harness', description: '', in_vault: true, from_folder: false, has_note: false, missing: false },
  { name: 'Regulation notes', description: 'Reading on how AI systems are validated and regulated.', in_vault: true, from_folder: false, has_note: false, missing: false },
]

/** The folders of the invented projects folder: name, first paragraph of its own note (or none), files. */
const SAMPLE_FOLDERS: [string, string, number][] = [
  ['Garden redesign', 'A new plan for the vegetable beds and the watering.', 26],
  ['Kitchen plans', 'Measurements and quotes for the new kitchen.', 31],
  ['Statistics course', '', 44],
  ['Templates', '', 9],
]

const EMPTY: ProjectsResponse = { projects: SEED_PROJECTS, folder: null, holds: null, folder_found: false, inside: null, ignored: 0, new: [] }

let state: ProjectsResponse = EMPTY

/** Forget the edits made to the sample projects (tests, and a fresh visit to sample mode). */
export function resetProjectsMock(): void {
  state = EMPTY
}

/** The kept sample projects, for the sample Claude Code hints. */
export function sampleProjects(): ProjectRow[] {
  return state.projects
}

/** A JSON Response with the given status. */
function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
}

/** The review screen of the invented folder, or of a folder with unclear signs when its path says "unclear". */
function sampleReview(folder: string): ProjectsReview {
  const unclear = folder.toLowerCase().includes('unclear')
  const kept = new Map(state.projects.map((row) => [row.name.toLowerCase(), row]))
  const several: ReviewRow[] = SAMPLE_FOLDERS.map(([name, note, files]) => {
    const stored = kept.get(name.toLowerCase())
    const text = unclear ? '' : note
    return { name, description: stored?.description || text, files, has_note: Boolean(text), note: text ? `${name}.md` : null, from_note: Boolean(text) && !stored?.description, ticked: true, new: false }
  })
  const name = folder.split(/[\\/]/).filter(Boolean).pop() ?? 'Projects'
  return {
    folder,
    name,
    holds: unclear ? 'unclear' : 'several',
    signs: unclear ? 'unclear' : 'several',
    reason: unclear ? 'None of the 4 folders inside holds its own project note.' : '2 of the 4 folders inside hold their own project note.',
    first_time: state.folder !== folder,
    several,
    one: { name, description: '', files: 3, has_note: false, from_note: false, ticked: true, new: false },
    truncated: false,
    can_ask: unclear,
  }
}

/** PUT /projects: keep exactly the projects that were sent. */
function putList(body: Record<string, unknown>): Response {
  const sent = (body.projects as { name: string; description: string }[] | undefined) ?? []
  const before = new Map(state.projects.map((row) => [row.name.toLowerCase(), row]))
  const clear = body.clear_folder === true
  const projects = sent.map((entry) => {
    const stored = before.get(entry.name.toLowerCase())
    return { name: entry.name, description: entry.description ?? '', in_vault: true, from_folder: !clear && Boolean(stored?.from_folder), has_note: !clear && Boolean(stored?.has_note), missing: false }
  })
  state = clear ? { ...EMPTY, projects } : { ...state, projects }
  return json(state)
}

/** PUT /projects/review: store the folder and the ticked rows; projects typed by hand stay. */
function putReview(body: Record<string, unknown>): Response {
  const kept = (body.kept as { name: string; description: string }[] | undefined) ?? []
  const names = new Set(kept.map((row) => row.name.toLowerCase()))
  const byHand = state.projects.filter((row) => !row.from_folder && !names.has(row.name.toLowerCase()))
  const fromFolder = kept.map((row) => ({ name: row.name, description: row.description ?? '', in_vault: true, from_folder: true, has_note: false, missing: false }))
  state = {
    projects: [...byHand, ...fromFolder],
    folder: String(body.folder ?? SAMPLE_FOLDER),
    holds: body.holds === 'one' ? 'one' : 'several',
    folder_found: true,
    inside: SAMPLE_FOLDERS.length,
    ignored: ((body.ignored as string[] | undefined) ?? []).length,
    new: [],
  }
  return json(state)
}

/** GET and PUT /projects, POST /projects/read, PUT /projects/review and POST /projects/ask. */
export function projectsRoute(method: string, parts: string[], body: Record<string, unknown>): Response | null {
  const sub = parts[1] ?? ''
  if (method === 'GET' && !sub) return json(state)
  if (method === 'PUT' && !sub) return putList(body)
  if (method === 'POST' && sub === 'read') return json(sampleReview(String(body.folder ?? SAMPLE_FOLDER)))
  if (method === 'PUT' && sub === 'review') return putReview(body)
  if (method === 'POST' && sub === 'ask') return json({ holds: 'several', reason: 'Each folder reads like a piece of work of its own.' })
  return null
}
