// The limits the service enforces on a few lists and texts, and the plain sentence for each. The
// interface checks them before sending, and shows the same sentence when the service refuses.

/** Most sections a profile can hold. */
export const MAX_SECTIONS = 20
/** Most files that can be attached to one message to a page assistant. */
export const MAX_AGENT_FILES = 10
/** Most characters in one message to a page assistant. */
export const MAX_AGENT_CHARS = 20000

export const TOO_MANY_SECTIONS = `You can have at most ${MAX_SECTIONS} sections.`
export const TOO_MANY_FILES = `You can attach at most ${MAX_AGENT_FILES} files to one message.`
export const MESSAGE_TOO_LONG = `A message can hold at most ${MAX_AGENT_CHARS.toLocaleString('en-US')} characters. Shorten it, or send it in parts.`

/** The plain sentence for a refused `field` that is over its limit, or null when the field has none. */
export function limitSentence(field: unknown): string | null {
  if (field === 'sections') return TOO_MANY_SECTIONS
  if (field === 'attachment_ids') return TOO_MANY_FILES
  if (field === 'content') return MESSAGE_TOO_LONG
  return null
}
