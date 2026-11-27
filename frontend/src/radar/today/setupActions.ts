// What each set-up button does. Each is one small named function. Step 2 and step 4 open the page's
// assistant and send its first message; step 3 opens the assistant and lets it invite the reader.
import { openPageAgentFresh, openPageAgentWith } from '../assistant/pageAgentStore'
import { navigate } from '../router'

/** Step 1: go to the AI engines tab of Settings, where an engine is chosen and its key pasted. */
export function openAiSettings(): void {
  navigate({ name: 'settings', section: 'engines' })
}

/** The first message the interview starts with, sent for the reader. */
export const INTERVIEW_MESSAGE = 'Help me introduce myself.'

/** The first message the search for sources starts with, sent for the reader on a new conversation. */
export const SOURCES_MESSAGE = 'Propose sources for every area of mine that has none.'

/** Step 2: go to the Profile page with its assistant open, and start the interview there. */
export function startInterview(): void {
  openPageAgentWith('profile', INTERVIEW_MESSAGE)
}

/**
 * Step 3: go to the Following page with its assistant open on a new conversation. Nothing is sent: the
 * empty panel invites the reader to name areas or to ask for some. The conversation is new each time, so
 * a reader who comes back to this step does not meet the old talk.
 */
export function chooseAreas(): void {
  openPageAgentFresh('sources')
}

/**
 * Step 4: go to the Following page with its assistant open on a new conversation, and ask it to propose
 * sources for every area that has none. The assistant looks sites up only in the first reply of a conversation.
 */
export function findSources(): void {
  openPageAgentWith('sources', SOURCES_MESSAGE, { fresh: true })
}

/** The click handler of each step's button, in step order; the last step has no button. */
export const STEP_ACTIONS: readonly (() => void)[] = [openAiSettings, startInterview, chooseAreas, findSources]
