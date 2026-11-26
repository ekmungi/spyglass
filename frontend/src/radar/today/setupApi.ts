// The set-up state of Spyglass: what the service says is done (the AI engine, the profile, the
// sources), and the state of each of the four steps of the set-up page that follows from it.
import { request } from '../api/client'
import { isMissing } from '../api/errors'

/** The three things a new Spyglass needs before it can collect and judge, in the order they are done. */
export type SetupPart = 'engine' | 'profile' | 'sources'

/** What `GET /api/radar/setup` answers. The engine counts as done only when both engine flags are true. */
export interface SetupState {
  assistant_engine: boolean
  judging_engine: boolean
  profile: boolean
  sources: boolean
  ready: boolean
  missing: SetupPart[]
}

/** Where one step stands: finished, the one to do now, or still waiting for an earlier step. */
export type StepState = 'done' | 'current' | 'waiting'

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

/** Whether the service lists a part as still missing. The flags decide for the engine, so both are read. */
function isDone(state: SetupState, part: SetupPart): boolean {
  if (part === 'engine') return state.assistant_engine && state.judging_engine
  return part === 'profile' ? state.profile : state.sources
}

/**
 * The state of the four steps (the AI, the profile, the sources, the first brief), in page order. A
 * step is done when its part is done, the first part that is not done is the current one, and every
 * step after it waits. The last step has no part of its own: it is the current one once the other three are done, and never done while the page shows.
 */
export function setupStepStates(state: SetupState): [StepState, StepState, StepState, StepState] {
  const parts: SetupPart[] = ['engine', 'profile', 'sources']
  let currentTaken = false
  const states = parts.map((part): StepState => {
    if (isDone(state, part)) return 'done'
    if (currentTaken) return 'waiting'
    currentTaken = true
    return 'current'
  })
  return [states[0], states[1], states[2], states.every((step) => step === 'done') ? 'current' : 'waiting']
}
