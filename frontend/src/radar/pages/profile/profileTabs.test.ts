// Tests for finding the Profile tab that holds a validation problem. The areas of interest and their
// details are not edited on this page, so no problem in them can keep a profile from being saved here.
import { describe, expect, it } from 'vitest'
import type { Profile } from '../../api/types'
import { PROFILE_TABS, firstTabWithProblem } from './profileTabs'
import { validateProfile } from './validate'

const good: Profile = {
  version: 1,
  statement: 'Someone who follows AI.',
  sections: [{ key: 'models', label: 'Models', description: '' }],
  topics: [{ name: 'Open-weight models', section: 'models' }],
  avoid: ['Sports'],
}

const check = (profile: Profile) => firstTabWithProblem(validateProfile(profile))

describe('PROFILE_TABS', () => {
  it('lists the four parts that remain, in order', () => {
    expect(PROFILE_TABS.map((entry) => entry.label)).toEqual(['About you', 'Your projects', 'Leave out', 'Learned'])
  })
})

describe('firstTabWithProblem', () => {
  it('finds nothing in a profile that can be saved', () => {
    expect(check(good)).toBeNull()
  })

  it('names the tab of the first problem in strip order', () => {
    expect(check({ ...good, statement: 'x'.repeat(2001), avoid: [''] })).toBe('about')
    expect(check({ ...good, avoid: [''] })).toBe('avoid')
  })

  it('does not count an empty statement, an empty area list or an area it cannot edit as a problem', () => {
    expect(check({ ...good, statement: ' ' })).toBeNull()
    expect(check({ ...good, sections: [], topics: [] })).toBeNull()
    expect(check({ ...good, sections: [{ key: 'models', label: '', description: '' }], topics: [{ name: '', section: 'nope' }] })).toBeNull()
  })

  it('sends a too-long list to its own tab', () => {
    expect(check({ ...good, avoid: Array.from({ length: 51 }, (_, index) => `Subject ${index}`) })).toBe('avoid')
  })
})
