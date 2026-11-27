// The set-up state of Spyglass: what the service says is done (the AI engine, the introduction, the
// areas of interest, the sources), and the state of each of the five steps of the set-up page that
// follows from it.
import { request } from '../api/client'
import { isMissing } from '../api/errors'

/** The four things a new Spyglass needs before it can collect and judge, in the order they are done. */
export type SetupPart = 'engine' | 'introduction' | 'areas' | 'sources'

/**
 * What `GET /api/radar/setup` answers. The engine counts as done only when both engine flags are true.
 * `introduced` is true when the text about the reader is not empty, `areas` when at least one area of
 * interest exists, and `profile` only when both hold.
 */
export interface SetupState {
  assistant_engine: boolean
  judging_engine: boolean
  introduced: boolean
  areas: boolean
  profile: boolean
  sources: boolean
  ready: boolean
  missing: SetupPart[]
}

/**
 * Where one step stands: finished, the one to do now, or waiting because a step before it is not done.
 */
export type StepState = 'done' | 'current' | 'waiting'

/** How many steps the page shows: four that the reader does, and the first brief, which starts by itself. */
export const STEP_COUNT = 5

/**
 * Read the set-up state. Resolves to null when this copy of the service does not offer it (404), so
 * the interface carries on as it did before set-up existed.
 */
export async function getSetup(signal?: AbortSignal): Promise<SetupState | null> {
  try {
    return await request<SetupState>('GET', '/setup', undefined, signal)
  } catch (cause) {
    if (isMissing(cause)) return null
    throw cause
  }
}

/** Whether the service counts a part as done. The engine needs both flags: the assistant and the judging. */
export function isPartDone(state: SetupState, part: SetupPart): boolean {
  if (part === 'engine') return state.assistant_engine && state.judging_engine
  if (part === 'introduction') return state.introduced
  return part === 'areas' ? state.areas : state.sources
}

/**
 * The state of the five steps (the AI, the introduction, the areas, the sources, the first brief), in
 * page order. A step whose own part is done is done, also when a step before it is not. The first step
 * still to do is the current one; every later one waits. The last step has no part of its own: it is
 * the current one once the other four are done, and never done while the page shows.
 */
export function setupStepStates(state: SetupState): StepState[] {
  const parts: SetupPart[] = ['engine', 'introduction', 'areas', 'sources']
  let reached = true
  const states: StepState[] = parts.map((part) => {
    if (isPartDone(state, part)) return 'done'
    const current = reached
    reached = false
    return current ? 'current' : 'waiting'
  })
  return [...states, reached ? 'current' : 'waiting']
}

/**
 * Whether a step's button is switched off: a step can be opened only when every step before it is done.
 * The first step is always open, and the last has no button.
 */
export function isStepDisabled(index: number, state: SetupState): boolean {
  return setupStepStates(state)
    .slice(0, index)
    .some((step) => step !== 'done')
}
