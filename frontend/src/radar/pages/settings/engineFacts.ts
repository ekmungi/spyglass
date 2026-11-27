// engineFacts: what the AI engines tab works out about an engine beyond what the service reports: the
// control on its card, its group and place in the group, its name, its two letters, the explanation
// behind its info icon, and the one extra line its card shows when something matters.
import type { EngineRow } from './api'

/** The one control an engine's card offers: a key field, an on and off switch, a server address, or none (a hosted engine that needs nothing). */
export type EngineControlKind = 'key' | 'switch' | 'address' | 'none'

export type EngineGroupKey = 'keys' | 'subscriptions' | 'local'

export interface EngineGroup {
  key: EngineGroupKey
  title: string
}

/** The three groups of the tab, in the order the page shows them, with the names the owner chose. */
export const ENGINE_GROUPS: readonly EngineGroup[] = [
  { key: 'keys', title: 'API Keys (Pay as you go)' },
  { key: 'subscriptions', title: 'Cloud AI Subscriptions' },
  { key: 'local', title: 'Local Servers' },
]

/** Which jobs rely on an engine: the assistant's saved choice, the judging's first choice, or a later place in the judging. */
export interface EngineUse {
  assistant: boolean
  judgingFirst: boolean
  judgingLater: boolean
}

/** The nine engines the service knows: the two letters of the tile and one sentence on what the engine is. */
const FACTS: Readonly<Record<string, { monogram: string; about: string }>> = {
  openrouter: { monogram: 'OR', about: 'One account that reaches the models of many makers, paid for each use.' },
  anthropic: { monogram: 'CL', about: 'Anthropic’s Claude models through your own API account, paid for each use. It is separate from a Claude subscription.' },
  openai: { monogram: 'OA', about: 'OpenAI’s GPT models through your own API account, paid for each use. It is separate from a ChatGPT plan.' },
  gemini: { monogram: 'GG', about: 'Google’s Gemini models through your own API key from Google AI Studio.' },
  claude_code: { monogram: 'CC', about: 'The Claude Code program on this computer, with your Claude subscription.' },
  antigravity: { monogram: 'AG', about: 'Google’s Antigravity program on this computer, with your Google plan.' },
  codex_cli: { monogram: 'CX', about: 'OpenAI’s Codex program on this computer, with your ChatGPT plan.' },
  lmstudio: { monogram: 'LM', about: 'A model that runs on this computer inside LM Studio. Nothing leaves the computer.' },
  ollama: { monogram: 'OL', about: 'A model that runs on this computer inside Ollama. Nothing leaves the computer.' },
}

/** What an engine is, for an engine the tab has no sentence of its own for. */
const GENERIC_ABOUT: Readonly<Record<EngineControlKind, string>> = {
  key: 'An AI service that you pay for each use with your own key.',
  switch: 'A program on this computer that uses your own plan.',
  address: 'A model server that Spyglass reaches at its address.',
  none: 'An AI service that needs nothing to be set up here.',
}

/**
 * The control of an engine, read from the service fields as the list always has: a server address for
 * a local or custom engine, a switch for a command-line engine (or any engine that reports an enabled
 * flag but needs no key and no address), a key where one is needed, and none otherwise; a hosted engine
 * that does not say whether it needs a key is taken to need one.
 */
export function controlOf(engine: EngineRow): EngineControlKind {
  if (engine.kind === 'local' || engine.kind === 'custom') return 'address'
  const needsKey = engine.needs_key ?? engine.kind === 'api'
  if (engine.kind === 'cli' || (!needsKey && typeof engine.enabled === 'boolean')) return 'switch'
  return needsKey ? 'key' : 'none'
}

/** The group an engine's card sits in: by its control, so a key, a program and a server are never mixed up. */
export function groupOf(engine: EngineRow): EngineGroupKey {
  const control = controlOf(engine)
  return control === 'address' ? 'local' : control === 'switch' ? 'subscriptions' : 'keys'
}

/**
 * The engines of one group, the ones `setUp` counts as set up first, each half in the service's order.
 * `setUp` lets the caller keep an engine the reader changed in the place it had before the change.
 */
export function enginesInGroup(engines: readonly EngineRow[], group: EngineGroupKey, setUp: (engine: EngineRow) => boolean): EngineRow[] {
  const members = engines.filter((engine) => groupOf(engine) === group)
  return [...members.filter(setUp), ...members.filter((engine) => !setUp(engine))]
}

/** A label split into the name and the words in brackets after it: "Claude Code (your subscription)". */
export function splitLabel(label: string): { name: string; sub: string } {
  const match = /^(.*?) \((.*)\)$/.exec(label)
  return match ? { name: match[1], sub: match[2] } : { name: label, sub: '' }
}

/** The two letters of an engine's tile: its own for the nine engines, else the first letters of its name. */
export function monogramOf(engine: Pick<EngineRow, 'id' | 'label'>): string {
  const known = FACTS[engine.id]?.monogram
  if (known) return known
  const words = splitLabel(engine.label).name.split(/[^\p{L}\p{N}]+/u).filter(Boolean)
  const letters = words.length > 1 ? `${words[0][0]}${words[1][0]}` : (words[0] ?? '?').slice(0, 2)
  return letters.toUpperCase()
}

/** The CSS colour of an engine's tile: a variable of its own for the nine engines, a neutral one for the rest. */
export function tileColourOf(engine: Pick<EngineRow, 'id'>): string {
  return FACTS[engine.id] ? `var(--rst-engine-${engine.id})` : 'var(--rst-engine-other)'
}

/**
 * The explanation behind the card's info icon: what the engine is, how it is reached, whether it can
 * judge, and why it does not work now unless the card's second line already says so (`reasonShown`).
 */
export function aboutText(engine: EngineRow, reasonShown: boolean): string {
  const control = controlOf(engine)
  const custom = engine.custom === true || engine.kind === 'custom'
  const parts = [FACTS[engine.id]?.about ?? (custom ? 'A server of your own that speaks the same protocol as OpenAI’s API.' : GENERIC_ABOUT[control])]
  if (control === 'switch') parts.push('Uses the program and sign-in already on this computer, for your personal use only.')
  if (control === 'key' && engine.key_source !== 'env') parts.push('A key you paste is sent once, kept in this computer’s key store and never shown again.')
  parts.push(engine.can_judge === true ? 'Can also do the daily judging.' : 'Cannot do the daily judging. It serves the assistant only.')
  if (!engine.available && engine.reason && !reasonShown) parts.push(`Not available now: ${engine.reason}`)
  return parts.join(' ')
}

/** The word on an engine's badge: it works, its program was not found, or the reader has not set it up. */
export function badgeOf(engine: Pick<EngineRow, 'available' | 'program'>): string {
  if (engine.available) return 'Available'
  return programMissing(engine) ? 'Not found' : 'Not configured'
}

/** Whether the engine runs a program of the reader's that Spyglass could not find and the reader has not pointed to. */
export function programMissing(engine: Pick<EngineRow, 'program'>): boolean {
  return engine.program != null && engine.program.path === null
}

/** Whether the reader has done their part for an engine (stored a key, switched it on, or it has an address) and it still does not work. */
function failsAfterSetUp(engine: EngineRow): boolean {
  const control = controlOf(engine)
  if (control === 'key') return engine.has_key === true || engine.key_source === 'env'
  if (control === 'switch') return engine.enabled === true
  return true
}

/**
 * The one extra line a card shows, or null when nothing matters: in red when a job relies on an
 * engine that does not work, or when an engine the reader set up still fails; quietly for a local
 * server that does not answer and for a key that is set outside Spyglass.
 */
export function hintOf(engine: EngineRow, use: EngineUse): { text: string; bad: boolean } | null {
  const reason = engine.reason ?? 'it is not set up.'
  if (!engine.available) {
    if (use.judgingFirst) return { bad: true, text: `The daily judging uses it first, but it does not work now: ${reason}` }
    if (use.judgingLater) return { bad: true, text: `The daily judging tries it when the first fails, but it does not work now: ${reason}` }
    if (use.assistant) return { bad: true, text: `The assistant is set to use it, but it does not work now: ${reason}` }
    // A program that was not found: most readers simply do not have it, so it is said quietly until they switch it on.
    if (programMissing(engine)) {
      // A path the reader gave whose file is gone: say so, and how to get the automatic search back.
      if (engine.program?.given) {
        return { bad: engine.enabled === true, text: `No file was found at the path you entered for ${engine.program.file}. Choose it again with Browse, or empty the box and press Save so that Spyglass searches by itself.` }
      }
      return { bad: engine.enabled === true, text: `${splitLabel(engine.label).name} was not found on this computer. Enter the path to ${engine.program?.file}, then switch it on.` }
    }
    if (failsAfterSetUp(engine)) return { bad: controlOf(engine) !== 'address', text: engine.reason ?? 'It does not work now.' }
  }
  if (controlOf(engine) === 'key' && engine.key_source === 'env') {
    return { bad: false, text: "The key is read from this computer's environment settings and cannot be changed here." }
  }
  return null
}
