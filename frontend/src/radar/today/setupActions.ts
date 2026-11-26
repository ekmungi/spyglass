// What each set-up button does. Each is one small named function, so a later change can make a button
// also open the assistant without touching the page.
import { navigate } from '../router'

/** Step 1: go to the AI engines tab of Settings, where an engine is chosen and its key pasted. */
export function openAiSettings(): void {
  navigate({ name: 'settings', section: 'engines' })
}

/** Step 2: go to the Profile page. A later change makes this also open the assistant's interview. */
export function startInterview(): void {
  navigate({ name: 'profile' })
}

/** Step 3: go to the Sources page. A later change makes this also open the assistant's proposals. */
export function chooseSources(): void {
  navigate({ name: 'sources' })
}

/** The click handler of each step's button, in step order; the last step has no button. */
export const STEP_ACTIONS: readonly (() => void)[] = [openAiSettings, startInterview, chooseSources]
