// Tests for turning a service reply into a complete plug-in row: fallback wording, no secret values.
import { describe, expect, it } from 'vitest'
import { normalRow, storedNote, type PluginField } from './pluginsRow'

describe('normalRow', () => {
  it('uses the service wording and falls back to the fixed wording for what is missing', () => {
    const row = normalRow({ id: 'slack', state: 'needs_key', summary: 'From the service.' })
    expect(row.summary).toBe('From the service.')
    expect(row.name).toBe('Slack connector')
    expect(row.used_by).toBe('Following, From you')
  })

  it('joins a list of users and keeps an unknown id as its own name', () => {
    expect(normalRow({ id: 'odd', used_by: ['Sources', 'Watch'] as unknown as string }).used_by).toBe('Sources, Watch')
    expect(normalRow({ id: 'odd' }).name).toBe('odd')
  })

  it('never keeps a secret value and reads an unknown state as needing a key', () => {
    const row = normalRow({
      id: 'raindrop',
      state: 'strange' as never,
      fields: [{ name: 't', label: 'Token', secret: true, value: 'abc', set: true, source: 'keyring', help: null, required: true }],
    })
    expect(row.state).toBe('needs_key')
    expect(row.fields[0].value).toBeNull()
    expect(row.fields[0].set).toBe(true)
  })
})

describe('storedNote', () => {
  const base: PluginField = { name: 'k', label: 'Key', secret: true, value: null, set: false, source: null, help: null, required: true }

  it('says what the reader may know about a stored value and nothing more', () => {
    expect(storedNote({ ...base, set: true, source: 'keyring' })).toBe('Set')
    expect(storedNote({ ...base, set: true, source: 'env' })).toBe('Set outside Spyglass')
    expect(storedNote(base)).toBe('Not set')
    expect(storedNote({ ...base, secret: false })).toBeNull()
  })
})
