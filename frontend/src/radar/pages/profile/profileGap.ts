// What a profile still lacks before Spyglass can judge with it: a profile is complete when it has a
// statement and at least one area of interest, but it may be saved with only one of the two. Areas are
// added on the Following page.
import type { Profile } from '../../api/types'

/** One sentence naming what is missing, or null when the profile is complete. */
export function profileGap(profile: Profile): string | null {
  const noStatement = profile.statement.trim() === ''
  const noArea = profile.sections.length === 0
  if (noStatement && noArea) {
    return 'Your profile is empty. Spyglass cannot judge anything until it has a description of you and at least one area of interest.'
  }
  if (noStatement) return 'Still missing: a description of you.'
  if (noArea) return 'Still missing: at least one area of interest. Add one on the Following page.'
  return null
}
