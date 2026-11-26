// Tests for the door to the reset address: what it sends, and the sentence it picks from an error.
import { afterEach, describe, expect, it } from 'vitest'
import { ApiError } from '../../api/errors'
import { setFetchForTesting } from '../../api/transport'
import { refusalSentence, resetSpyglass } from './resetApi'

afterEach(() => setFetchForTesting(null))

describe('resetSpyglass', () => {
  it('posts the scope and the same word as the confirmation, as JSON', async () => {
    const seen: Array<{ url: string; init: RequestInit | undefined }> = []
    setFetchForTesting(async (url, init) => {
      seen.push({ url: String(url), init })
      return new Response(JSON.stringify({ done: true, scope: 'everything', backup: 'b.db', kept: [], removed: [], problems: [] }), { status: 200 })
    })
    const result = await resetSpyglass('everything')
    expect(result.backup).toBe('b.db')
    expect(seen).toHaveLength(1)
    expect(seen[0].url).toMatch(/\/api\/radar\/reset$/)
    expect(seen[0].init?.method).toBe('POST')
    expect(JSON.parse(String(seen[0].init?.body))).toEqual({ scope: 'everything', confirm: 'everything' })
    expect(new Headers(seen[0].init?.headers).get('Content-Type')).toBe('application/json')
  })
})

describe('refusalSentence', () => {
  it('prefers the sentence the service wrote, also for a server error whose message is general', () => {
    const error = new ApiError('Spyglass hit an error while doing this.', { status: 500, kind: 'http', path: '/reset', detail: 'Nothing was deleted. The backup could not be made.' })
    expect(refusalSentence(error)).toBe('Nothing was deleted. The backup could not be made.')
  })

  it('falls back to the error message when there is no sentence from the service', () => {
    const error = new ApiError('Spyglass is not reachable. Check that the service is running, then try again.', { status: 0, kind: 'network', path: '/reset' })
    expect(refusalSentence(error)).toBe('Spyglass is not reachable. Check that the service is running, then try again.')
    expect(refusalSentence('odd')).toBe('Something went wrong.')
  })

  it('does not take the detail of a refused request, which is not a sentence about the reset', () => {
    const error = new ApiError('Spyglass refused this request.', { status: 403, kind: 'http', path: '/reset', detail: 'cross-site request refused' })
    expect(refusalSentence(error)).toBe('Spyglass refused this request.')
  })
})
