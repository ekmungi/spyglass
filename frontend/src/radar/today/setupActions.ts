// What each set-up button does. Each is one small named function. Step 2 opens the Profile page's
// assistant and step 3 the Following page's, each with its first message sent for the reader.
import { openPageAgentWith } from '../assistant/pageAgentStore'
import { navigate } from '../router'
import type { SetupState } from './setupApi'

/** Step 1: go to the AI engines tab of Settings, where an engine is chosen and its key pasted. */
export function openAiSettings(): void {
  navigate({ name: 'settings', section: 'engines' })
}

/** The first message the interview starts with, sent for the reader. */
export const INTERVIEW_MESSAGE = 'Help me introduce myself.'

/** The first message the choice of areas starts with, sent for the reader on a new conversation. */
export const AREAS_MESSAGE = 'Suggest my areas of interest.'

/** The first message the search for sources starts with, sent for the reader on a new conversation. */
export const SOURCES_MESSAGE = 'Propose sources for every area of mine that has none.'

/** Step 2: go to the Profile page with its assistant open, and start the interview there. */
export function startInterview(): void {
  openPageAgentWith('profile', INTERVIEW_MESSAGE)
}

/**
 * Step 3 while no area exists: go to the Following page with its assistant open on a new conversation, and
 * ask it to suggest areas of interest. The conversation is new each time, so a reader who comes back to
 * this step does not meet the old talk.
 */
export function chooseAreas(): void {
  openPageAgentWith('sources', AREAS_MESSAGE, { fresh: true })
}

/**
 * Step 3 once an area exists: go to the Following page with its assistant open on a new conversation, and
 * ask it to propose sources for every area that has none. The assistant looks sites up only in the first
 * reply of a conversation.
 */
export function findSources(): void {
  openPageAgentWith('sources', SOURCES_MESSAGE, { fresh: true })
}

/** Step 3: choose areas while none exists, find sources for them once one does. */
export function chooseWhatToFollow(state: SetupState): void {
  if (state.areas) findSources()
  else chooseAreas()
}

/** The click handler of each step's button, in step order; it gets the set-up state at the time of the click. */
export const STEP_ACTIONS: readonly ((state: SetupState) => void)[] = [openAiSettings, startInterview, chooseWhatToFollow]
