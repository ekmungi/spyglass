// The key of a section made by hand: derived from its name, so the reader never types or sees it.
// A key is lower case, holds letters, digits, hyphens and underscores, starts with a letter, has at
// most 32 characters and differs from the key of every other section.

/** The longest key the service accepts. */
const MAX_KEY_LENGTH = 32
/** The key used when the name holds no letter to build one from. */
const FALLBACK_KEY = 'section'

/**
 * Make the key for a section called `name`, different from every key in `taken`. A clash gets a
 * number ("health-2"); the name part is shortened so the whole key still fits the limit.
 */
export function makeSectionKey(name: string, taken: readonly string[]): string {
  const base =
    name
      .toLowerCase()
      .replace(/[^a-z0-9_-]+/g, '-') // anything not allowed becomes a hyphen
      .replace(/-{2,}/g, '-')
      .replace(/^[^a-z]+/, '') // a key starts with a letter
      .slice(0, MAX_KEY_LENGTH)
      .replace(/-+$/, '') || FALLBACK_KEY
  let candidate = base
  for (let number = 2; taken.includes(candidate); number += 1) {
    const suffix = `-${number}`
    candidate = base.slice(0, MAX_KEY_LENGTH - suffix.length).replace(/-+$/, '') + suffix
  }
  return candidate
}
