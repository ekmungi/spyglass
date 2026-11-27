// What an empty assistant panel says first, and the requests it offers with one press. Both depend on
// what the page already holds: a page with content is never offered the first visit again, it is
// offered a review or the next thing to do.
import type { SetupState } from '../today/setupApi'
import type { AgentName } from './agentApi'

/** The opening of an empty panel: one sentence and the requests the reader can send with one press. */
export interface PanelOpening {
  text: string
  starters: string[]
}

export const INTRODUCE_STARTER = 'Help me introduce myself.'
export const REVIEW_PROFILE_STARTER = 'How would you improve my profile?'
export const SUGGEST_AREAS_STARTER = 'Suggest my areas of interest.'
export const FIND_SOURCES_STARTER = 'Find sources for my areas.'
export const REVIEW_AREAS_STARTER = 'How would you improve my areas?'
export const REVIEW_SOURCES_STARTER = 'How would you improve my sources?'
export const REVIEW_SETTINGS_STARTER = 'How would you improve my settings?'
export const WHAT_CAN_YOU_CHANGE_STARTER = 'What can you change on this page?'

/** The opening of the Profile panel: an introduction for an empty profile, a review for one with a text. */
function profileOpening(setup: SetupState | null): PanelOpening {
  if (setup?.introduced) return { text: 'Your profile has a text about you. Ask for a change, or let me review it.', starters: [REVIEW_PROFILE_STARTER] }
  return { text: 'I can write the text about you from what you tell me.', starters: [INTRODUCE_STARTER] }
}

/** The opening of the Following panel: areas first, then their sources, then a review of both. */
function followingOpening(setup: SetupState | null): PanelOpening {
  if (!setup?.areas) return { text: 'Name the areas you want to follow, or ask me to suggest some.', starters: [SUGGEST_AREAS_STARTER] }
  if (!setup.sources) return { text: 'Your areas are set. The sources for them come next.', starters: [FIND_SOURCES_STARTER, REVIEW_AREAS_STARTER] }
  return { text: 'Ask for a change to your areas or your sources, or let me review them.', starters: [REVIEW_AREAS_STARTER, REVIEW_SOURCES_STARTER, FIND_SOURCES_STARTER] }
}

/**
 * The opening of an agent's empty panel for the given set-up state. `setup` is null while the state is
 * unknown or when this copy of the service does not offer it; the panel then opens as on a first visit.
 */
export function panelOpening(agent: AgentName, setup: SetupState | null): PanelOpening {
  if (agent === 'profile') return profileOpening(setup)
  if (agent === 'sources') return followingOpening(setup)
  return { text: 'Ask for a change to a setting, or let me review them.', starters: [REVIEW_SETTINGS_STARTER, WHAT_CAN_YOU_CHANGE_STARTER] }
}
