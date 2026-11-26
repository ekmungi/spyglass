// What each set-up button does. Each is one small named function. Steps 2 and 3 open the page's
// assistant and send its first message.
import { openPageAgentWith } from '../assistant/pageAgentStore'
import { navigate } from '../router'

/** Step 1: go to the AI engines tab of Settings, where an engine is chosen and its key pasted. */
export function openAiSettings(): void {
  navigate({ name: 'settings', section: 'engines' })
}

/** The first message the interview starts with, sent for the reader. */
export const INTERVIEW_MESSAGE = 'Help me set up my profile.'

/** The first message the choice of sources starts with, sent for the reader. */
export const SOURCES_MESSAGE = 'Propose sources from my profile.'

/** Step 2: go to the Profile page with its assistant open, and start the interview there. */
export function startInterview(): void {
  openPageAgentWith('profile', INTERVIEW_MESSAGE)
}

/** Step 3: go to the Sources page with its assistant open, and ask it for proposals from the profile. */
export function chooseSources(): void {
  openPageAgentWith('sources', SOURCES_MESSAGE)
}

/** The click handler of each step's button, in step order; the last step has no button. */
export const STEP_ACTIONS: readonly (() => void)[] = [openAiSettings, startInterview, chooseSources]
