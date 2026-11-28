// Sample-mode answers for saved notes: the folder for saved notes and "Save note" on a story, so both
// can be clicked through with ?mock=1 and no backend. Nothing is written anywhere.
import type { NotesFolder, SavedNoteInfo } from '../api/types'
import { sampleProjects } from './projects'
import { mockState } from './store'

let folder: NotesFolder = { folder: null, found: false }
const saved = new Map<number, SavedNoteInfo>()

/** Forget the sample folder and the sample notes (tests, and a fresh visit to sample mode). */
export function resetNotesMock(): void {
  folder = { folder: null, found: false }
  saved.clear()
}

/** A JSON Response with the given status. */
function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
}

/** The file name a sample note gets: today's date and the story's title without forbidden characters. */
function sampleName(id: number): string {
  const title = mockState().items.find((item) => item.id === id)?.title ?? 'Untitled'
  return `${new Date().toISOString().slice(0, 10)} ${title.replace(/[<>:"/\\|?*]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 80)}.md`
}

/** GET and PUT /notes/folder. */
export function notesFolderRoute(method: string, body: Record<string, unknown>): Response | null {
  if (method === 'GET') return json(folder)
  if (method !== 'PUT') return null
  const value = String(body.folder ?? '').trim()
  folder = { folder: value || null, found: Boolean(value) }
  return json(folder)
}

/** GET and POST /items/{id}/note. */
export function itemNoteRoute(method: string, id: number, body: Record<string, unknown>): Response | null {
  if (method === 'GET') return json({ ...folder, name: folder.found ? sampleName(id) : null, project_hint: null, saved: saved.get(id) ?? null })
  if (method !== 'POST') return null
  if (!folder.found) return json({ detail: 'Choose a folder for saved notes in Settings first.' }, 409)
  const project = typeof body.project === 'string' && body.project ? body.project : null
  if (project && !sampleProjects().some((row) => row.name === project)) return json({ detail: `"${project}" is not one of your projects.` }, 422)
  const name = sampleName(id)
  saved.set(id, { name, project, at: new Date().toISOString() })
  return json({ name, path: `${folder.folder}/${name}`, project })
}
