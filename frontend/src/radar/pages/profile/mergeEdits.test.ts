// Tests for the merge of the reader's unsaved edits with a profile that changed in the meantime.
import { describe, expect, it } from 'vitest'
import type { Profile } from '../../api/types'
import { mergeEdits } from './mergeEdits'

const base: Profile = {
  version: 3,
  statement: 'Original.',
  sections: [{ key: 'a', label: 'A', description: 'Area A.' }],
  topics: [],
  avoid: ['Sports'],
}
const stored: Profile = {
  ...base,
  version: 4,
  statement: 'Elsewhere.',
  sections: [...base.sections, { key: 'b', label: 'B', description: 'Area B.' }],
  topics: [{ name: 'Detail', section: 'b' }],
  avoid: ['Sports', 'Gossip'],
}

describe('mergeEdits', () => {
  it('keeps a changed field and takes every other field, with the version, from the stored profile', () => {
    const merged = mergeEdits(base, { ...base, statement: 'Mine.' }, stored)
    expect(merged.statement).toBe('Mine.')
    expect(merged.avoid).toEqual(['Sports', 'Gossip'])
    expect(merged.version).toBe(4)
    expect(merged.sections).toEqual(stored.sections)
    expect(merged.topics).toEqual(stored.topics)
  })

  it('keeps both fields when the reader changed both', () => {
    const merged = mergeEdits(base, { ...base, statement: 'Mine.', avoid: ['Mine'] }, stored)
    expect([merged.statement, merged.avoid]).toEqual(['Mine.', ['Mine']])
  })

  it('gives the stored profile back when the reader changed nothing, and does not change its arguments', () => {
    const before = JSON.stringify([base, stored])
    expect(mergeEdits(base, base, stored)).toEqual(stored)
    expect(JSON.stringify([base, stored])).toBe(before)
  })
})
