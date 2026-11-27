// Tests for the one-line hint that says what a profile still lacks before Spyglass can judge with it.
import { describe, expect, it } from 'vitest'
import type { Profile } from '../../api/types'
import { profileGap } from './profileGap'

const base: Profile = { version: 1, statement: 'I follow batteries.', sections: [{ key: 'a', label: 'Recycling', description: '' }], topics: [], avoid: [] }

describe('profileGap', () => {
  it('says nothing for a complete profile', () => {
    expect(profileGap(base)).toBeNull()
  })

  it('says the profile is empty when it has neither a statement nor an area of interest', () => {
    expect(profileGap({ ...base, statement: '', sections: [] })).toBe(
      'Your profile is empty. Spyglass cannot judge anything until it has a description of you and at least one area of interest.',
    )
  })

  it('names the missing statement', () => {
    expect(profileGap({ ...base, statement: '   ' })).toBe('Still missing: a description of you.')
  })

  it('names the missing area and says where to add one', () => {
    expect(profileGap({ ...base, sections: [] })).toBe('Still missing: at least one area of interest. Add one on the Following page.')
  })
})
