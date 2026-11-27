// Validation for the profile form. The limits mirror the service's, so a refusal from the server
// is rare and every message names the field and what to do.
import type { Profile } from '../../api/types'

export const LIMITS = {
  statement: 2000,
  label: 200,
  description: 600,
  topicName: 200,
  avoid: 50,
} as const

export interface ProfileErrors {
  statement?: string
  avoid: Record<number, string>
  /** Problems about the list as a whole (too many entries). */
  lists: string[]
}

/** How many separate problems the errors hold. */
export function countErrors(errors: ProfileErrors): number {
  return (errors.statement ? 1 : 0) + Object.keys(errors.avoid).length + errors.lists.length
}

/**
 * Check a draft profile; an empty result (countErrors 0) means it can be saved. Only what this page edits is
 * checked: the areas of interest and their details are edited on the Following page, where the service
 * checks them, and they go back with the profile exactly as they were loaded.
 */
export function validateProfile(draft: Profile): ProfileErrors {
  const errors: ProfileErrors = { avoid: {}, lists: [] }
  // A profile may be saved without a statement or without an area; the page says what is still
  // missing for a complete one. Only the limits can refuse a save.
  const statement = draft.statement.trim()
  if (statement.length > LIMITS.statement) errors.statement = `Keep this under ${LIMITS.statement} characters (it is ${statement.length}).`

  const seenAvoid = new Set<string>()
  draft.avoid.forEach((text, index) => {
    const value = text.trim()
    if (!value) errors.avoid[index] = 'Write what to leave out, or remove this line.'
    else if (value.length > LIMITS.topicName) errors.avoid[index] = `Keep this under ${LIMITS.topicName} characters.`
    else if (seenAvoid.has(value.toLowerCase())) errors.avoid[index] = 'This is already in the list.'
    seenAvoid.add(value.toLowerCase())
  })
  if (draft.avoid.length > LIMITS.avoid) errors.lists.push(`You can list at most ${LIMITS.avoid} things to leave out.`)
  return errors
}

/** The draft as it should be sent: text trimmed, nothing else changed. */
export function cleanProfile(draft: Profile): Profile {
  return {
    ...draft,
    statement: draft.statement.trim(),
    sections: draft.sections.map((section) => ({ ...section, label: section.label.trim(), description: section.description.trim() })),
    topics: draft.topics.map((topic) => ({ ...topic, name: topic.name.trim() })),
    avoid: draft.avoid.map((text) => text.trim()),
  }
}

/** True when two profiles hold the same editable content (ignores trailing spaces). */
export function sameProfile(a: Profile, b: Profile): boolean {
  return JSON.stringify(cleanProfile(a)) === JSON.stringify(cleanProfile(b))
}
