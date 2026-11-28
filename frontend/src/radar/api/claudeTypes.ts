// Shapes for "Open in Claude Code", the projects the assistant may mention, and the privacy
// overview. The service for these is finished in parallel; a 404 means "not in this copy yet".

/* ---------- Open in Claude Code ---------- */

/** What Claude Code is asked to do with an item. */
export type ClaudeIntent = 'file' | 'discuss' | 'custom'

/** How an item is filed when the reader wants to say. */
export type ClaudeKind = 'resource' | 'to explore' | 'learning' | 'feature idea'

/** Body of POST /items/{id}/claude/preview and /claude/open (the same for both). */
export interface ClaudeRequest {
  intent: ClaudeIntent
  /** The project to file into; absent lets Claude propose one. */
  project?: string
  as_kind?: ClaudeKind
  /** The reader's own request, for `intent: "custom"`. */
  custom?: string
}

/** Reply of POST /items/{id}/claude/preview: exactly what would be sent, and whether it can be. */
export interface ClaudePreview {
  text: string
  vault: string | null
  available: boolean
  reason: string | null
  /** A project the reader named in their own note on the item. */
  project_hint?: { name: string; source: 'note' } | null
}

/** Reply of POST /items/{id}/claude/open. */
export interface ClaudeOpened {
  opened: boolean
  /** "link" when the request travelled in the link itself, "handoff" when the session fetches it. */
  delivery?: 'link' | 'handoff'
}

/** Where an item was filed, as reported back by the reader's own Claude Code session. */
export interface FiledInfo {
  path: string
  project: string | null
  at: string
}

/* ---------- Saved notes ---------- */

/** The folder Spyglass writes saved notes into (GET and PUT /notes/folder). */
export interface NotesFolder {
  folder: string | null
  /** False when no folder is chosen or the chosen one cannot be found now. */
  found: boolean
}

/** The last note Spyglass saved for a story. */
export interface SavedNoteInfo {
  name: string
  project: string | null
  at: string
}

/** GET /items/{id}/note: what "Save note" would do for a story. Nothing is written by asking. */
export interface NotePreview extends NotesFolder {
  /** The name the file would get; null without a usable folder. */
  name: string | null
  /** The kept project the reader's own note on the story names, or null. */
  project_hint: string | null
  saved: SavedNoteInfo | null
}

/** POST /items/{id}/note: the file that was written. */
export interface SavedNote {
  name: string
  path: string
  project: string | null
}

/* ---------- Projects the assistant may mention ---------- */

/** One project the reader keeps; the AI sees its name and its description, and nothing else about it. */
export interface ProjectRow {
  name: string
  description: string
  /** True for every kept project; the project pickers list these. */
  in_vault: boolean
  /** True when the project is a folder of the projects folder; false when the reader typed it. */
  from_folder?: boolean
  /** True when that folder held a note named like itself when the project was kept. */
  has_note?: boolean
  /** True when the project came from the folder and its folder is gone. */
  missing?: boolean
}

/** What a projects folder holds: several projects, or it is one project itself. */
export type FolderHolds = 'several' | 'one'

/** GET /projects, and the answer to PUT /projects and PUT /projects/review. */
export interface ProjectsResponse {
  projects: ProjectRow[]
  /** The projects folder the reader chose, or null. */
  folder?: string | null
  holds?: FolderHolds | null
  /** False when the folder cannot be read now; the projects are kept all the same. */
  folder_found?: boolean
  /** How many folders the projects folder holds; null when it cannot be read. */
  inside?: number | null
  /** How many folders the reader left unticked. */
  ignored?: number
  /** Folders that appeared since the last review; not projects until the reader ticks them. */
  new?: string[]
}

/** PUT /projects body: the kept projects as the reader edited them. */
export interface ProjectsBody {
  projects: { name: string; description: string }[]
  /** True forgets the projects folder; the projects stay. */
  clear_folder?: boolean
}

/** One row of the review screen: a folder as a possible project. */
export interface ReviewRow {
  name: string
  description: string
  /** The number of files directly inside the folder. */
  files: number
  /** True when the folder holds a note named like itself. */
  has_note: boolean
  /** The file name of the folder's project note (named like the folder, or README, index and the like); null without one. */
  note?: string | null
  /** True when the description shown was taken from the folder's project note. */
  from_note: boolean
  ticked: boolean
  /** True for a folder that appeared since the last review. */
  new: boolean
}

/** POST /projects/read: the review screen for one folder. Nothing is stored by reading. */
export interface ProjectsReview {
  folder: string
  /** The folder's own name. */
  name: string
  /** What the screen opens on: the fixed signs, or the reader's earlier answer for this folder. */
  holds: FolderHolds | 'unclear'
  /** What the fixed signs alone say. */
  signs: FolderHolds | 'unclear'
  /** One sentence saying which sign decided. */
  reason: string
  first_time: boolean
  several: ReviewRow[]
  one: ReviewRow
  /** True when the folder holds more folders than are listed. */
  truncated: boolean
  /** True when the signs are unclear and an AI engine could look at the names. */
  can_ask: boolean
}

/** PUT /projects/review body: what the reader kept on the review screen. */
export interface ReviewBody {
  folder: string
  holds: FolderHolds
  kept: { name: string; description: string }[]
  ignored: string[]
}

/** POST /projects/ask: what the reader's AI engine thinks an unclear folder holds. */
export interface FolderAnswer {
  holds: FolderHolds
  reason: string
}

/* ---------- Privacy overview ---------- */

/** One outside place Spyglass connects to. */
export interface PrivacyDestination {
  name: string
  host: string
  purpose: string
  what_is_sent: string
  carries_secret: boolean
  enabled: boolean
}

/** The four switches of the Privacy section; saved through PATCH /api/settings under these names. */
export interface PrivacySwitches {
  privacy_send_examples: boolean
  privacy_proxy_images: boolean
  jina_enabled: boolean
  privacy_allow_bot_checks: boolean
}

export type PrivacySwitchKey = keyof PrivacySwitches

/** GET /privacy/outbound. */
export interface PrivacyOutbound {
  model_provider: { name: string; host: string }
  /** The profile text exactly as it goes to the AI. */
  profile_block: string
  example_titles: { liked: string[]; disliked: string[] }
  destinations: PrivacyDestination[]
  switches: PrivacySwitches
}
