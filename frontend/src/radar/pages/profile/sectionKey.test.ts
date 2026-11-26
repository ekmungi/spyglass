// Tests for the key a section gets from its name: lower case, letters, digits, hyphen or underscore,
// starting with a letter, at most 32 characters, and different from every key already in use.
import { describe, expect, it } from 'vitest'
import { makeSectionKey } from './sectionKey'

const VALID = /^[a-z][a-z0-9_-]{0,31}$/

describe('makeSectionKey', () => {
  it('lower-cases the name and joins words with a hyphen', () => {
    expect(makeSectionKey('Battery Recycling', [])).toBe('battery-recycling')
  })

  it('drops characters that are not allowed and trims hyphens from the ends', () => {
    expect(makeSectionKey('  Rules & policy (EU)! ', [])).toBe('rules-policy-eu')
  })

  it('starts with a letter', () => {
    expect(makeSectionKey('2nd wave', [])).toBe('nd-wave')
    expect(makeSectionKey('123', [])).toBe('section')
  })

  it('falls back to "section" when no usable letter is left', () => {
    expect(makeSectionKey('!!!', [])).toBe('section')
    expect(makeSectionKey('', [])).toBe('section')
  })

  it('keeps at most 32 characters', () => {
    const key = makeSectionKey('A very long section name that goes on and on and on', [])
    expect(key.length).toBeLessThanOrEqual(32)
    expect(key).toMatch(VALID)
  })

  it('makes the key unique among the keys in use', () => {
    expect(makeSectionKey('Health', ['health'])).toBe('health-2')
    expect(makeSectionKey('Health', ['health', 'health-2'])).toBe('health-3')
  })

  it('stays within 32 characters when it needs a number to be unique', () => {
    const long = makeSectionKey('A very long section name that goes on and on and on', [])
    const next = makeSectionKey('A very long section name that goes on and on and on', [long])
    expect(next).not.toBe(long)
    expect(next.length).toBeLessThanOrEqual(32)
    expect(next).toMatch(VALID)
  })
})
