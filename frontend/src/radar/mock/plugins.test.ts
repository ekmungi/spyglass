// Tests for the sample-mode plug-in answers: the list, a refused save, a good save and Test.
import { beforeEach, describe, expect, it } from 'vitest'
import { pluginsRoute, resetPluginsMock } from './plugins'

async function answer(method: string, parts: string[], body: Record<string, unknown> = {}) {
  const response = pluginsRoute(method, parts, body)
  return { status: response?.status, json: await response?.json() }
}

beforeEach(resetPluginsMock)

describe('sample plug-ins', () => {
  it('lists eight plug-ins, none with a secret value', async () => {
    const { json } = await answer('GET', ['plugins'])
    expect(json).toHaveLength(8)
    expect(JSON.stringify(json)).not.toContain('"value":"x')
  })

  it('refuses a save without the needed field and accepts it with one', async () => {
    const refused = await answer('PUT', ['plugins', 'raindrop'], { fields: { raindrop_token: '' } })
    expect(refused.status).toBe(422)
    const saved = await answer('PUT', ['plugins', 'raindrop'], { fields: { raindrop_token: 'sample-token' } })
    expect(saved.json.state).toBe('ready')
    expect(saved.json.fields[0]).toMatchObject({ set: true, value: null })
    expect(JSON.stringify(saved.json)).not.toContain('sample-token')
    const test = await answer('POST', ['plugins', 'raindrop', 'test'])
    expect(test.json.ok).toBe(true)
  })

  it('answers 404 for a plug-in that does not exist', async () => {
    expect((await answer('GET', ['plugins', 'nothing'])).status).toBe(404)
  })
})
