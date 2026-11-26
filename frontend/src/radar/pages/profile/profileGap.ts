// What a profile still lacks before Spyglass can judge with it: a profile is complete when it has a
// statement and at least one section, but it may be saved with only one of the two.
import type { Profile } from '../../api/types'

/** One sentence naming what is missing, or null when the profile is complete. */
export function profileGap(profile: Profile): string | null {
  const noStatement = profile.statement.trim() === ''
  const noSection = profile.sections.length === 0
  if (noStatement && noSection) {
    return 'Your profile is empty. Spyglass cannot judge anything until it has a description of you and at least one section.'
  }
  if (noStatement) return 'Still missing: a description of you.'
  if (noSection) return 'Still missing: at least one section for your brief.'
  return null
}
