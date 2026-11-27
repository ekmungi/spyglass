// The set-up state of Spyglass: what the service says is done (the AI engine, the introduction, the
// areas of interest, the sources), and the state of each of the three steps of the set-up page that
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
 * Where one step stands: finished, the one to do now, open (it can be started but is not the one to do
 * now), or waiting because the assistant has no engine or a step before it is not done.
 */
export type StepState = 'done' | 'current' | 'open' | 'waiting'

/** How many steps the page shows: the AI, the introduction, and what the reader follows (areas, then sources). */
export const STEP_COUNT = 3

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
 * The state of the three steps (the AI, the introduction, what the reader follows), in page order. Step 1
 * is done only when both engines are there. Steps 2 and 3 need only the assistant's engine: step 2 is done
 * when the reader is introduced, step 3 when both the areas and the sources exist. A step that is not done
 * is open once the assistant works and the steps from step 2 up to it are done; it is the current one only
 * when step 1 is done too. Everything else waits.
 */
export function setupStepStates(state: SetupState): StepState[] {
  const engineDone = isPartDone(state, 'engine')
  const states: StepState[] = [engineDone ? 'done' : 'current']
  let reached = state.assistant_engine
  for (const done of [state.introduced, state.areas && state.sources]) {
    if (done) {
      states.push('done')
      continue
    }
    states.push(reached ? (engineDone ? 'current' : 'open') : 'waiting')
    reached = false
  }
  return states
}

/**
 * Whether a step's button is switched off. The first step is always open. Step 2 is open when the
 * assistant has an engine, and step 3 also needs the introduction: the judging engine never blocks them.
 */
export function isStepDisabled(index: number, state: SetupState): boolean {
  if (index === 0) return false
  if (!state.assistant_engine) return true
  return index === 2 && !state.introduced
}
