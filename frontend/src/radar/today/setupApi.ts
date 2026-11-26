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

/**
 * Where one step stands: finished, the one to do now, open (it can be started but is not the one to
 * do now), or waiting for the AI step, which switches it off.
 */
export type StepState = 'done' | 'current' | 'open' | 'waiting'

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
  return part === 'profile' ? state.profile : state.sources
}

/**
 * The state of the four steps (the AI, the profile, the sources, the first brief), in page order.
 * Step 1 is the current one until the engine is done (both flags). Steps 2 and 3 need only the
 * assistant: they are waiting (switched off) while the assistant has no engine, unless their own
 * part is already done, and open for work once it has one. They carry the current mark only after
 * step 1 is done; the first one still to do is then the current one. Step 3 does not depend on the
 * profile, so it is open even before the profile exists. The last step has no part of its own: it
 * is the current one once the other three are done, and never done while the page shows.
 */
export function setupStepStates(state: SetupState): [StepState, StepState, StepState, StepState] {
  const engineDone = isPartDone(state, 'engine')
  const profileDone = isPartDone(state, 'profile')
  const sourcesDone = isPartDone(state, 'sources')
  const assistant = state.assistant_engine
  const first: StepState = engineDone ? 'done' : 'current'
  const second: StepState = profileDone ? 'done' : !assistant ? 'waiting' : engineDone ? 'current' : 'open'
  const third: StepState = sourcesDone ? 'done' : !assistant ? 'waiting' : engineDone && profileDone ? 'current' : 'open'
  const last: StepState = engineDone && profileDone && sourcesDone ? 'current' : 'waiting'
  return [first, second, third, last]
}

/** Whether a step's button is switched off: steps 2 and 3 are off until the assistant has an engine. */
export function isStepDisabled(index: number, state: SetupState): boolean {
  return (index === 1 || index === 2) && !state.assistant_engine
}
