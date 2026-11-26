// Tests for the alert mark of the From you tab: a failing channel marks its tab, a channel that is only
// not set up does not.
import { describe, expect, it } from 'vitest'
import type { CollectorRow } from './api'
import { fromYouAlert } from './collectorHealth'

const row = (key: string, over: Partial<CollectorRow> = {}): CollectorRow => ({
  key,
  label: key,
  status: 'ok',
  detail: null,
  lastRun: null,
  newItems: null,
  enabled: null,
  ...over,
})

describe('fromYouAlert', () => {
  it('counts the channels that are set up but failing, and not one that is only not set up', () => {
    expect(fromYouAlert([row('slack', { status: 'error' }), row('raindrop')])).toBe('1 channel is failing')
    expect(fromYouAlert([row('slack', { status: 'error' }), row('newsletter', { status: 'error' })])).toBe('2 channels are failing')
    expect(fromYouAlert([row('slack', { status: 'error', enabled: false }), row('raindrop', { status: 'skipped' })])).toBeUndefined()
    expect(fromYouAlert([row('news', { status: 'error' })])).toBeUndefined()
  })
})
