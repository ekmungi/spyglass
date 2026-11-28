// Typed client: one function per /api/radar endpoint. Every failure is thrown as an ApiError.
import { ApiError, httpError, transportError } from './errors'
import { API_BASE, apiFetch, rootFetch } from './transport'
import type {
  Autostart,
  BriefDoc,
  Capabilities,
  DesktopBrowser,
  ExtensionFolder,
  FirstStart,
  FirstStartChoice,
  FirstStartSaved,
  ClaudeOpened,
  ClaudePreview,
  ClaudeRequest,
  FilingAnswer,
  FilingChoice,
  FilingOverview,
  FilingQueue,
  FilingResult,
  ImportButtonKey,
  ImportTextBody,
  StagedImport,
  StageImportBody,
  CaptureBody,
  CollectResult,
  CreateThreadBody,
  Engine,
  EngineUpdate,
  FeedPage,
  FeedQuery,
  FolderAnswer,
  ItemDetail,
  NotePreview,
  NotesFolder,
  PapersResponse,
  PrivacyOutbound,
  Profile,
  ProfileResponse,
  ProjectRow,
  ProjectsBody,
  ProjectsResponse,
  ProjectsReview,
  ReviewBody,
  RadarItem,
  RadarStatus,
  RelatedResponse,
  SavedNote,
  SignalBody,
  SourcesResponse,
  ThreadWithMessages,
  TodayResponse,
  Track,
  TrackCreateBody,
  TrackCreated,
  TrackPatchBody,
  TracksResponse,
  TrackSuggestResponse,
  Vote,
  WatchCreateBody,
  WatchDiscoverResponse,
  WatchEntity,
  WatchApplyBody,
  WatchApplyResponse,
  WatchGroupBody,
  WatchGroupResponse,
  WatchPatchBody,
  WatchResponse,
  WatchRestoreResponse,
  WatchReview,
  WatchSuggestionStatusResponse,
  SuggestionStatus,
  RemovedWatchEntity,
} from './types'

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

/** Send one JSON request and parse the JSON reply; 204 and empty bodies resolve to null. */
export async function request<T>(method: Method, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await apiFetch(path, {
      method,
      signal,
      headers: body === undefined ? { Accept: 'application/json' } : { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (cause) {
    throw transportError(cause, path)
  }
  return readReply<T>(response, path)
}

/** POST a multipart form (a file upload); the browser sets the content type and its boundary. */
export async function requestForm<T>(path: string, form: FormData, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await apiFetch(path, { method: 'POST', signal, headers: { Accept: 'application/json' }, body: form })
  } catch (cause) {
    throw transportError(cause, path)
  }
  return readReply<T>(response, path)
}

/** Parse a reply as JSON (empty is null) and throw an ApiError for any failure status. */
async function readReply<T>(response: Response, path: string): Promise<T> {
  const text = await response.text().catch(() => '')
  let parsed: unknown = null
  if (text) {
    try {
      parsed = JSON.parse(text)
    } catch {
      if (response.ok) {
        throw new ApiError('Spyglass sent a reply this page could not read.', { status: response.status, kind: 'parse', path })
      }
      parsed = text
    }
  }
  if (!response.ok) throw httpError(response.status, parsed, path)
  return parsed as T
}

/** Build a query string from defined, non-empty values; booleans become 'true'. */
export function queryString(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '' || value === false) continue
    search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

/** Accept a brief either bare or wrapped as {brief: doc}. */
function unwrapBrief(raw: unknown): BriefDoc | null {
  if (!raw || typeof raw !== 'object') return null
  if ('sections' in raw) return raw as BriefDoc
  if ('brief' in raw) return (raw as { brief: BriefDoc | null }).brief
  return null
}

/** Accept a thread reply either as {thread, messages} or as a bare thread object. */
function unwrapThread(raw: unknown): ThreadWithMessages {
  if (raw && typeof raw === 'object' && 'thread' in raw) {
    const value = raw as Partial<ThreadWithMessages>
    return { thread: value.thread as ThreadWithMessages['thread'], messages: value.messages ?? [], ...(value.retrieved ? { retrieved: value.retrieved } : {}) }
  }
  return { thread: raw as ThreadWithMessages['thread'], messages: [] }
}

/** Keep only the non-empty strings of a list (learned example titles). */
const titles = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((entry): entry is string => typeof entry === 'string' && entry.trim().length > 0) : []

/**
 * Read a GET or PUT /profile reply. The service answers {profile, examples}; a bare profile
 * document is accepted too, and any missing part becomes empty rather than undefined.
 */
export function parseProfileReply(raw: unknown): ProfileResponse {
  const wrapped = raw && typeof raw === 'object' && 'profile' in raw
  const body = (wrapped ? raw : { profile: raw }) as { profile: Partial<Profile> | null; examples?: { liked?: unknown; disliked?: unknown } }
  const doc = body.profile ?? {}
  return {
    profile: {
      ...doc,
      version: typeof doc.version === 'number' ? doc.version : 0,
      statement: typeof doc.statement === 'string' ? doc.statement : '',
      sections: Array.isArray(doc.sections) ? doc.sections : [],
      topics: Array.isArray(doc.topics) ? doc.topics : [],
      avoid: Array.isArray(doc.avoid) ? doc.avoid : [],
    },
    examples: { liked: titles(body.examples?.liked), disliked: titles(body.examples?.disliked) },
  }
}

/* ---------- items ---------- */

export const getFeed = (query: FeedQuery, signal?: AbortSignal) =>
  request<FeedPage>('GET', `/feed${queryString({ ...query })}`, undefined, signal)
/** Feed items close to a text or to an item (exactly one of the two), closest first. */
export const getRelated = (query: { text?: string; item_id?: number }, signal?: AbortSignal) =>
  request<RelatedResponse>('GET', `/feed/related${queryString({ ...query, limit: 40 })}`, undefined, signal)
/** The feed items with these ids, in the order given (unknown ids are left out). */
export const getFeedItems = (ids: number[], signal?: AbortSignal) =>
  request<{ items: RadarItem[] }>('GET', `/feed/items${queryString({ ids: ids.join(',') })}`, undefined, signal)
export const getItem = (id: number, signal?: AbortSignal) => request<ItemDetail>('GET', `/items/${id}`, undefined, signal)
export const refreshReader = (id: number) => request<unknown>('POST', `/items/${id}/reader/refresh`, {})
/** Same-origin URL of an item's PDF, for the built-in viewer. */
export const itemPdfUrl = (id: number) => `${API_BASE}/items/${id}/pdf`
export const sendSignal = (id: number, body: SignalBody) => request<unknown>('POST', `/items/${id}/signal`, body)
export const saveItem = (id: number) => request<unknown>('POST', `/items/${id}/save`, {})
export const unsaveItem = (id: number) => request<unknown>('DELETE', `/items/${id}/save`)
export const voteItem = (id: number, vote: Vote) => request<unknown>('POST', `/items/${id}/vote`, { vote })

/* ---------- briefs ---------- */

export const getToday = (signal?: AbortSignal) => request<TodayResponse>('GET', '/today', undefined, signal)
export const getBrief = async (day: string, signal?: AbortSignal) =>
  unwrapBrief(await request<unknown>('GET', `/briefs/${encodeURIComponent(day)}`, undefined, signal))
export const generateBrief = async (day: string | null = null) =>
  unwrapBrief(await request<unknown>('POST', '/briefs/generate', { day }))

/* ---------- assistant ---------- */

export const getEngines = async (signal?: AbortSignal): Promise<Engine[]> => {
  const raw = await request<unknown>('GET', '/engines', undefined, signal)
  if (Array.isArray(raw)) return raw as Engine[]
  return ((raw as { engines?: Engine[] } | null)?.engines ?? []) as Engine[]
}
export const updateEngine = (id: string, body: EngineUpdate) => request<Engine>('PUT', `/engines/${encodeURIComponent(id)}`, body)
export const createThread = async (body: CreateThreadBody) => unwrapThread(await request<unknown>('POST', '/threads', body))
export const getThread = async (id: number, signal?: AbortSignal) =>
  unwrapThread(await request<unknown>('GET', `/threads/${id}`, undefined, signal))

/* ---------- To file queue ---------- */

/** Put an item in the To file queue (or change its choices); nothing is opened or written. */
export const queueForFiling = (id: number, choice: FilingChoice = {}) => request<FilingResult>('POST', `/items/${id}/file`, choice)
/** Take an item out of the To file queue. */
export const unqueueFiling = (id: number) => request<FilingResult>('DELETE', `/items/${id}/file`)
/** Every waiting item with the reader's choices, oldest first. */
export const getFilingQueue = (signal?: AbortSignal) => request<FilingQueue>('GET', '/filing', undefined, signal)
/** The request that would be sent to Claude Code for the whole queue; nothing is opened. */
export const previewFiling = (signal?: AbortSignal) => request<ClaudePreview>('POST', '/filing/preview', {}, signal)
/** Open ONE Claude Code session in the vault to file the whole queue. */
export const openFiling = () => request<ClaudeOpened>('POST', '/filing/open', {})
/** The queue plus the background run's status, open questions, plan and recent filings. */
export const getFilingOverview = (signal?: AbortSignal) => request<FilingOverview>('GET', '/filing', undefined, signal)
/** Every answered question of one Submit; the next background run applies them. */
export const submitFilingAnswers = (answers: FilingAnswer[]) => request<{ answered: number }>('POST', '/filing/answers', { answers })
/** One Approve for the plan: approved rows are filed by the next run, struck rows leave the queue. */
export const approveFilingPlan = (approved: number[], struck: number[]) =>
  request<{ approved: number; struck: number }>('POST', '/filing/plan/approve', { approved, struck })
/** Open the note an item was filed as, in Obsidian. */
export const openFiledNote = (id: number) => request<{ opened: boolean }>('POST', `/filing/recent/${id}/open`, {})

/* ---------- profile ---------- */

export const getProfile = async (signal?: AbortSignal) => parseProfileReply(await request<unknown>('GET', '/profile', undefined, signal))
export const putProfile = async (profile: Profile) => parseProfileReply(await request<unknown>('PUT', '/profile', profile))

/* ---------- sources ---------- */

export const getSources = (signal?: AbortSignal) => request<SourcesResponse>('GET', '/sources', undefined, signal)
export const captureLink = (body: CaptureBody) => request<RadarItem>('POST', '/capture', body)
export const collectNow = () => request<CollectResult>('POST', '/collect', {})
export const getStatus = (signal?: AbortSignal) => request<RadarStatus>('GET', '/status', undefined, signal)

/* ---------- watch ---------- */

export const getWatch = (signal?: AbortSignal) => request<WatchResponse>('GET', '/watch', undefined, signal)
export const discoverWatch = (topic: string) => request<WatchDiscoverResponse>('POST', '/watch/discover', { topic })
export const createWatch = (body: WatchCreateBody) => request<WatchEntity>('POST', '/watch', body)
export const patchWatch = (id: number, body: WatchPatchBody) => request<WatchEntity>('PATCH', `/watch/${id}`, body)
export const deleteWatch = (id: number) => request<unknown>('DELETE', `/watch/${id}`)
export const patchWatchGroup = (body: WatchGroupBody) => request<WatchGroupResponse>('PATCH', '/watch/groups', body)
export const restoreWatchGroup = (entries: RemovedWatchEntity[]) => request<WatchRestoreResponse>('POST', '/watch/groups/restore', { entries })
/** Send suggestions to "not of interest" (rejected) or take them back (suggested); the reply is the fresh register plus the ids that changed. */
export const setSuggestionStatus = (ids: number[], status: SuggestionStatus) =>
  request<WatchSuggestionStatusResponse>('POST', '/watch/suggestions/status', { ids, status })
export const reviewWatch =(signal?: AbortSignal) => request<WatchReview>('POST', '/watch/review', {}, signal)
export const applyWatchReview = (body: WatchApplyBody) => request<WatchApplyResponse>('POST', '/watch/review/apply', body)

/* ---------- papers ---------- */

export const searchPapers = (topic: string, limit = 8) => request<PapersResponse>('POST', '/papers/search', { topic, limit })

/* ---------- tracks (follow more like this) ---------- */

/** Ask for follow suggestions read from one item; the service takes 10 to 30 seconds. */
export const suggestTracksForItem = (id: number, signal?: AbortSignal) =>
  request<TrackSuggestResponse>('POST', `/items/${id}/track/suggest`, {}, signal)
/** The same for a web address; the reply also carries the item the address became. */
export const suggestTracksForUrl = (url: string, signal?: AbortSignal) =>
  request<TrackSuggestResponse>('POST', '/track/suggest', { url }, signal)
export const getTracks = async (signal?: AbortSignal): Promise<Track[]> =>
  (await request<TracksResponse>('GET', '/tracks', undefined, signal)).tracks ?? []
export const createTrack = (body: TrackCreateBody) => request<TrackCreated>('POST', '/tracks', body)
export const patchTrack = (id: number, body: TrackPatchBody) => request<Track>('PATCH', `/tracks/${id}`, body)
export const deleteTrack = (id: number) => request<unknown>('DELETE', `/tracks/${id}`)

/* ---------- Open in Claude Code ---------- */

/** What would be sent to Claude Code for this item and choice; nothing is opened. */
export const previewClaude = (id: number, body: ClaudeRequest, signal?: AbortSignal) =>
  request<ClaudePreview>('POST', `/items/${id}/claude/preview`, body, signal)
/** Open the reader's own Claude Code in their vault with this item; the body is what previewClaude showed. */
export const openInClaude = (id: number, body: ClaudeRequest) => request<ClaudeOpened>('POST', `/items/${id}/claude/open`, body)

/* ---------- projects the assistant may mention ---------- */

/** The reader's kept projects with the folder they may come from. */
export const getProjectsOverview = async (signal?: AbortSignal): Promise<ProjectsResponse> =>
  (await request<ProjectsResponse | null>('GET', '/projects', undefined, signal)) ?? { projects: [] }
/** The kept projects alone, for the project pickers. */
export const getProjects = async (signal?: AbortSignal): Promise<ProjectRow[]> => (await getProjectsOverview(signal)).projects ?? []
/** Save the kept projects as the reader edited them. */
export const putProjects = async (body: ProjectsBody): Promise<ProjectsResponse> =>
  (await request<ProjectsResponse | null>('PUT', '/projects', body)) ?? { projects: [] }
/** Read a folder by fixed rules and get the review screen for it; nothing is stored. */
export const readProjectsFolder = (folder: string) => request<ProjectsReview>('POST', '/projects/read', { folder })
/** Store what the reader kept on the review screen. */
export const putProjectsReview = (body: ReviewBody) => request<ProjectsResponse>('PUT', '/projects/review', body)
/** Ask the reader's AI engine what an unclear folder holds; only names are sent. */
export const askAboutFolder = (folder: string) => request<FolderAnswer>('POST', '/projects/ask', { folder })
/** Ask the service to show the window for choosing a folder; `path` is null when the reader closed it. */
export const pickFolder = (purpose: 'projects' | 'notes' | 'claude') => request<{ path: string | null }>('POST', '/desktop/pick-folder', { purpose })

/* ---------- saved notes ---------- */

/** The folder Spyglass writes saved notes into, and whether it exists now. */
export const getNotesFolder = (signal?: AbortSignal) => request<NotesFolder>('GET', '/notes/folder', undefined, signal)
/** Choose the folder for saved notes; an empty folder forgets it. */
export const putNotesFolder = (folder: string) => request<NotesFolder>('PUT', '/notes/folder', { folder })
/** What "Save note" would do for a story; nothing is written. */
export const getNotePreview = (id: number, signal?: AbortSignal) => request<NotePreview>('GET', `/items/${id}/note`, undefined, signal)
/** Write one new note file for a story; `project` names a kept project or is left out. */
export const saveNote = (id: number, project?: string) => request<SavedNote>('POST', `/items/${id}/note`, project ? { project } : {})

/* ---------- privacy ---------- */

/** What Spyglass sends out right now, to whom, and the four privacy switches. */
export const getPrivacyOutbound = (signal?: AbortSignal) => request<PrivacyOutbound>('GET', '/privacy/outbound', undefined, signal)

/* ---------- import (bring in a page the reader has open in the browser) ---------- */

const stagedPath = (token: string) => `/import/staged/${encodeURIComponent(token)}`
/** Park a page received from the Send to Spyglass button; nothing is added until it is accepted. */
export const stageImport = (body: StageImportBody) => request<{ token: string }>('POST', '/import/stage', body)
export const getStagedImport = (token: string, signal?: AbortSignal) => request<StagedImport>('GET', stagedPath(token), undefined, signal)
export const acceptStagedImport = (token: string) => request<RadarItem>('POST', `${stagedPath(token)}/accept`, {})
export const discardStagedImport = (token: string) => request<unknown>('DELETE', stagedPath(token))
/** The secret the bookmark button carries (this site only). */
export const getImportButtonKey = (signal?: AbortSignal) => request<ImportButtonKey>('GET', '/import/button-key', undefined, signal)
/** Make a new secret; buttons built with the old one stop working. */
export const rotateImportButtonKey = () => request<ImportButtonKey>('POST', '/import/button-key/rotate', {})
export const importText = (body: ImportTextBody) => request<RadarItem>('POST', '/import/text', body)
/** Add a saved .pdf, .html or .mhtml file as the readable copy of an address. */
export const importFile = (url: string, file: File) => {
  const form = new FormData()
  form.set('url', url)
  form.set('file', file, file.name)
  return requestForm<RadarItem>('/import/file', form)
}

/** Whether "Start with Windows" is offered here, and whether it is on. */
export const getAutostart = (signal?: AbortSignal) => request<Autostart>('GET', '/desktop/autostart', undefined, signal)
/** Turn "Start with Windows" on or off; answers 409 when it is not offered and 503 when Windows refuses. */
export const setAutostart = (enabled: boolean) => request<Autostart>('PUT', '/desktop/autostart', { enabled })
/** The installed browsers whose extensions page Spyglass can open (the list may be empty). */
export const getBrowsers = (signal?: AbortSignal) => request<DesktopBrowser[]>('GET', '/desktop/browsers', undefined, signal)
/** Open one browser's extensions page; answers 404 for an unknown or uninstalled browser. */
export const openExtensionsPage = (browser: string) => request<null>('POST', '/desktop/open-extensions', { browser })
/** The folder with this install's copy of the extension (it may not exist yet). */
export const getExtensionFolder = (signal?: AbortSignal) => request<ExtensionFolder>('GET', '/desktop/extension', undefined, signal)
/** Which optional parts (PDF reading, local AI model) setup installed, and how to add the rest. */
export const getCapabilities = (signal?: AbortSignal) => request<Capabilities>('GET', '/desktop/capabilities', undefined, signal)
/** Whether this is a first start (to choose the data folder and vault) and which browser guides are waiting. */
export const getFirstStart = (signal?: AbortSignal) => request<FirstStart>('GET', '/desktop/first-start', undefined, signal)
/** Save the first-start choices; answers 400 with a sentence for a refused folder or vault, and 409 when already chosen. */
export const saveFirstStart = (body: FirstStartChoice) => request<FirstStartSaved>('POST', '/desktop/first-start', body)
/** Forget the browser guide, so the first-start page no longer shows it. */
export const dismissSetupGuide = () => request<null>('POST', '/desktop/setup-guide/dismiss', {})

/** Stop Spyglass. POST /api/shutdown is outside /api/radar, so it goes through the root transport. */
export async function quitSpyglass(): Promise<null> {
  const path = '/api/shutdown'
  let response: Response
  try {
    response = await rootFetch(path, { method: 'POST', headers: { Accept: 'application/json' } })
  } catch (cause) {
    throw transportError(cause, path)
  }
  return readReply<null>(response, path)
}
