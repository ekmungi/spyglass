// Tests for turning the ticked chips of "What is it for?" into the change the service takes.
import { describe, expect, it } from 'vitest'
import { choiceToPatch } from './choiceValue'

const areas = [{ key: 'imaging' }, { key: 'agents' }, { key: 'health' }]

describe('choiceToPatch', () => {
  it('says general when General is ticked, whatever else was ticked before', () => {
    expect(choiceToPatch({ areas: [], general: true }, areas)).toEqual({ general: true })
  })

  it('lists the ticked areas in the order the page lists the areas, not the order of the clicks', () => {
    expect(choiceToPatch({ areas: ['health', 'imaging'], general: false }, areas)).toEqual({ areas: ['imaging', 'health'] })
  })

  it('sends an empty list when nothing is ticked, which makes the source not yet assigned', () => {
    expect(choiceToPatch({ areas: [], general: false }, areas)).toEqual({ areas: [] })
  })

  it('leaves out a key that is not an area of the page any more', () => {
    expect(choiceToPatch({ areas: ['gone', 'agents'], general: false }, areas)).toEqual({ areas: ['agents'] })
  })
})
