// The tabs of the Profile page: their keys, their short labels, and which tab holds a given problem.
// The areas of interest and their details are edited on the Following page, so they have no tab here.
import type { ProfileErrors } from './validate'

export type ProfileTabKey = 'about' | 'projects' | 'avoid' | 'learned'

/** The tabs in the order the strip shows them. "Learned" is the short label of "What Spyglass has learned". */
export const PROFILE_TABS: ReadonlyArray<{ key: ProfileTabKey; label: string }> = [
  { key: 'about', label: 'About you' },
  { key: 'projects', label: 'Your projects' },
  { key: 'avoid', label: 'Leave out' },
  { key: 'learned', label: 'Learned' },
]

/**
 * The first tab (in strip order) that holds a validation problem, or null when there is none.
 * The page opens it after a refused save, because the problem would otherwise sit in a hidden tab.
 * A problem about a list as a whole belongs to the leave-out list, the only list this page edits.
 */
export function firstTabWithProblem(errors: ProfileErrors): ProfileTabKey | null {
  if (errors.statement) return 'about'
  if (Object.keys(errors.avoid).length > 0 || errors.lists.length > 0) return 'avoid'
  return null
}
