// mergeEdits: what the Profile page keeps when the stored profile changed while the reader was typing
// (an assistant's change, or a save the service refused as stale). Every field the reader changed since
// the page loaded keeps the reader's value; every other field takes the stored value.
import type { Profile } from '../../api/types'

/** Whether two values hold the same data (the fields of a profile are plain text and lists). */
const same = (a: unknown, b: unknown): boolean => JSON.stringify(a) === JSON.stringify(b)

/** The fields the Profile page lets the reader edit. The areas and their details are changed on the Following page. */
const EDITABLE = ['statement', 'avoid'] as const

/**
 * The profile to show after the stored one changed: the stored profile (with its new version, its areas
 * and its details) with the reader's changes laid on top of it.
 * `base` is the stored profile the reader started editing, `edits` the draft, `stored` the stored profile now.
 */
export function mergeEdits(base: Profile, edits: Profile, stored: Profile): Profile {
  const merged: Profile = { ...stored }
  for (const field of EDITABLE) {
    if (!same(edits[field], base[field])) Object.assign(merged, { [field]: edits[field] })
  }
  return merged
}
