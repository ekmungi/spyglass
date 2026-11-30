// Tests for turning a failed answer into the sentence a reader sees: a refusal's own sentence where the
// service gives one, the fast start's "still starting" answer included, and a plain message otherwise.
import { describe, expect, it } from 'vitest'
import { httpError, messageForStatus } from './errors'

describe('httpError', () => {
  it("shows the sentence of a 503 answer, such as the fast start's refusal", () => {
    const error = httpError(503, { detail: 'Spyglass is still starting. Try again in a moment.' }, '/following/sources/4/address')
    expect(error.message).toBe('Spyglass is still starting. Try again in a moment.')
    expect(error.status).toBe(503)
  })

  it('keeps the plain message for a 503 answer without a sentence', () => {
    expect(httpError(503, {}, '/x').message).toBe(messageForStatus(503))
    expect(httpError(503, { detail: 'upstream connect error or disconnect/reset before headers' }, '/x').message).toBe(messageForStatus(503))
  })

  it('still keeps the detail of any other server error aside', () => {
    expect(httpError(500, { detail: 'Traceback (most recent call last).' }, '/x').message).toBe(messageForStatus(500))
  })
})
