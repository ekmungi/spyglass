// Tests for what the AI engines tab works out about each engine: its control, its group and place in
// the group, its name, its two letters, the explanation of its info icon, and its one extra line.
import { describe, expect, it } from 'vitest'
import type { EngineRow } from './api'
import { aboutText, badgeOf, controlOf, ENGINE_GROUPS, enginesInGroup, groupOf, hintOf, monogramOf, splitLabel } from './engineFacts'

function engine(over: Partial<EngineRow> & { id: string; label: string }): EngineRow {
  return { kind: 'api', available: true, reason: null, models: [], default_model: null, enabled: true, needs_key: true, has_key: false, key_source: null, base_url: null, custom: false, ...over }
}

const NOT_USED = { assistant: false, judgingFirst: false, judgingLater: false }

describe('the groups of the AI engines tab', () => {
  it('has exactly the three groups the owner named, in order', () => {
    expect(ENGINE_GROUPS.map((group) => group.title)).toEqual(['API Keys (Pay as you go)', 'Cloud AI Subscriptions', 'Local Servers'])
  })

  it('puts an engine with a key in the first group, a program with a switch in the second and a server in the third', () => {
    expect(groupOf(engine({ id: 'openrouter', label: 'OpenRouter' }))).toBe('keys')
    expect(groupOf(engine({ id: 'claude_code', label: 'Claude Code (your subscription)', kind: 'cli', needs_key: false }))).toBe('subscriptions')
    expect(groupOf(engine({ id: 'ollama', label: 'Ollama (this computer)', kind: 'local', needs_key: false }))).toBe('local')
    expect(groupOf(engine({ id: 'custom-lab', label: 'Lab', kind: 'custom', custom: true, needs_key: false }))).toBe('local')
  })

  it('reads the control from the service fields, as the list always has', () => {
    expect(controlOf(engine({ id: 'x', label: 'X' }))).toBe('key')
    // A hosted engine that does not say whether it needs a key is taken to need one.
    expect(controlOf(engine({ id: 'x', label: 'X', needs_key: undefined }))).toBe('key')
    expect(controlOf(engine({ id: 'x', label: 'X', kind: 'cli', needs_key: false }))).toBe('switch')
    expect(controlOf(engine({ id: 'x', label: 'X', kind: 'plugin', needs_key: false, enabled: true }))).toBe('switch')
    expect(controlOf(engine({ id: 'x', label: 'X', kind: 'local', needs_key: false }))).toBe('address')
  })

  it('lists the engines that are set up first, keeping the service order inside each half', () => {
    const list = [
      engine({ id: 'a', label: 'A', available: false }),
      engine({ id: 'b', label: 'B' }),
      engine({ id: 'c', label: 'C', available: false }),
      engine({ id: 'd', label: 'D' }),
      engine({ id: 'e', label: 'E', kind: 'local', needs_key: false }),
    ]
    expect(enginesInGroup(list, 'keys', (entry) => entry.available).map((entry) => entry.id)).toEqual(['b', 'd', 'a', 'c'])
    expect(enginesInGroup(list, 'local', (entry) => entry.available).map((entry) => entry.id)).toEqual(['e'])
  })
})

describe('the name and the tile of an engine', () => {
  it('splits a label into the name and the words in brackets', () => {
    expect(splitLabel('Claude Code (your subscription)')).toEqual({ name: 'Claude Code', sub: 'your subscription' })
    expect(splitLabel('OpenRouter')).toEqual({ name: 'OpenRouter', sub: '' })
  })

  it('gives each of the nine engines its own two letters, and any other engine the first letters of its name', () => {
    const letters = ['openrouter', 'anthropic', 'openai', 'gemini', 'claude_code', 'antigravity', 'codex_cli', 'lmstudio', 'ollama'].map((id) => monogramOf(engine({ id, label: id })))
    expect(letters).toEqual(['OR', 'CL', 'OA', 'GG', 'CC', 'AG', 'CX', 'LM', 'OL'])
    expect(monogramOf(engine({ id: 'custom-lab', label: 'Lab server' }))).toBe('LS')
    expect(monogramOf(engine({ id: 'custom-x', label: 'office' }))).toBe('OF')
  })
})

describe('the explanation behind the info icon', () => {
  it('says what the engine is, how its key is kept and whether it can judge', () => {
    const text = aboutText(engine({ id: 'openrouter', label: 'OpenRouter', can_judge: true }), false)
    expect(text).toContain('One account that reaches the models of many makers')
    expect(text).toContain('kept in this computer’s key store')
    expect(text).toContain('Can also do the daily judging.')
  })

  it('says that a program uses the sign-in on this computer, and that an engine without the judging serves the assistant only', () => {
    const text = aboutText(engine({ id: 'codex_cli', label: 'Codex CLI', kind: 'cli', needs_key: false }), false)
    expect(text).toContain('Uses the program and sign-in already on this computer, for your personal use only.')
    expect(text).toContain('Cannot do the daily judging. It serves the assistant only.')
  })

  it('adds why the engine is not available, unless the card already says it on its second line', () => {
    const off = engine({ id: 'openai', label: 'OpenAI API', available: false, reason: 'No API key set.' })
    expect(aboutText(off, false)).toContain('Not available now: No API key set.')
    expect(aboutText(off, true)).not.toContain('No API key set.')
  })
})

describe('the second line of a card', () => {
  it('stays away for an engine that is not set up and not in use: the badge and the empty field say it', () => {
    expect(hintOf(engine({ id: 'openai', label: 'OpenAI API', available: false, reason: 'No API key set.' }), NOT_USED)).toBeNull()
    expect(hintOf(engine({ id: 'x', label: 'X', kind: 'cli', needs_key: false, enabled: false, available: false, reason: 'Switched off' }), NOT_USED)).toBeNull()
    expect(hintOf(engine({ id: 'openrouter', label: 'OpenRouter', has_key: true }), NOT_USED)).toBeNull()
  })

  it('says in red when the daily judging or the assistant relies on an engine that does not work', () => {
    const off = engine({ id: 'openrouter', label: 'OpenRouter', available: false, reason: 'No API key set.' })
    expect(hintOf(off, { ...NOT_USED, judgingFirst: true })).toEqual({ bad: true, text: 'The daily judging uses it first, but it does not work now: No API key set.' })
    expect(hintOf(off, { ...NOT_USED, judgingLater: true })).toEqual({ bad: true, text: 'The daily judging tries it when the first fails, but it does not work now: No API key set.' })
    expect(hintOf(off, { ...NOT_USED, assistant: true })?.text).toBe('The assistant is set to use it, but it does not work now: No API key set.')
  })

  it('says why an engine the reader set up still does not work', () => {
    expect(hintOf(engine({ id: 'openai', label: 'OpenAI API', has_key: true, available: false, reason: 'The key was refused.' }), NOT_USED)).toEqual({ bad: true, text: 'The key was refused.' })
    expect(hintOf(engine({ id: 'x', label: 'X', kind: 'cli', needs_key: false, enabled: true, available: false, reason: 'The program was not found.' }), NOT_USED)).toEqual({ bad: true, text: 'The program was not found.' })
    // A local server that does not answer is said quietly: most readers simply do not run one.
    expect(hintOf(engine({ id: 'lmstudio', label: 'LM Studio', kind: 'local', needs_key: false, available: false, reason: 'No local server is running.' }), NOT_USED)).toEqual({ bad: false, text: 'No local server is running.' })
  })

  it('says quietly why a program this version holds back has no working switch', () => {
    const held = engine({ id: 'codex_cli', label: 'Codex CLI', kind: 'cli', needs_key: false, enabled: false, available: false, supported: false, reason: 'Not available in this version of Spyglass.' })
    expect(hintOf(held, NOT_USED)).toEqual({ bad: false, text: 'Not available in this version of Spyglass.' })
    // A job that still relies on it is the louder news, so that line wins.
    expect(hintOf(held, { ...NOT_USED, assistant: true })?.bad).toBe(true)
  })

  it('words the badge by whether the engine works, is held back, was not found, or is not set up', () => {
    expect(badgeOf({ available: true })).toBe('Available')
    expect(badgeOf({ available: false })).toBe('Not configured')
    expect(badgeOf({ available: false, supported: false })).toBe('Not available yet')
    expect(badgeOf({ available: false, program: { path: null, given: false, file: 'agy.exe' } })).toBe('Not found')
    expect(badgeOf({ available: false, program: { path: 'C:\\agy.exe', given: true, file: 'agy.exe' } })).toBe('Not configured')
  })

  it('says what to do about a program that was not found: quietly, and in red once it is switched on', () => {
    const missing = engine({ id: 'antigravity', label: 'Antigravity (your Google plan)', kind: 'cli', needs_key: false, enabled: false, available: false, reason: 'Switched off', program: { path: null, given: false, file: 'agy.exe' } })
    const text = 'Antigravity was not found on this computer. Give the path to agy.exe, or install it.'
    expect(hintOf(missing, NOT_USED)).toEqual({ bad: false, text })
    expect(hintOf({ ...missing, enabled: true }, NOT_USED)).toEqual({ bad: true, text })
  })

  it('says that a key set outside Spyglass cannot be changed here', () => {
    expect(hintOf(engine({ id: 'anthropic', label: 'Claude API', has_key: true, key_source: 'env' }), NOT_USED)).toEqual({
      bad: false,
      text: "The key is read from this computer's environment settings and cannot be changed here.",
    })
  })
})
