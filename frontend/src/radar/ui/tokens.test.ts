// The colours of the page come from the shared look: every role leads to one of its colours, and text stays readable.
/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const read = (path: string) => readFileSync(new URL(path, import.meta.url), 'utf8')
const tokens = read('./tokens.css')
const look = JSON.parse(read('../../../../src/spyglass_service/look/look.json')) as Record<'light' | 'dark', { colours: Record<string, string> }>

/** The relative luminance of a "#rrggbb" colour (WCAG 2). */
function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** The contrast ratio of two colours. */
function contrast(a: string, b: string): number {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (high + 0.05) / (low + 0.05)
}

describe('the shared look in the page', () => {
  it('sets no colour of its own beside the see-through washes', () => {
    expect(tokens.replace(/\/\*[\s\S]*?\*\//g, '')).not.toMatch(/#[0-9a-f]{3,8}\b/i)
  })

  it('names only colours that the look has', () => {
    const own = new Set([...tokens.matchAll(/(--[\w-]+)\s*:/g)].map((match) => match[1]))
    const css = read('../../../../src/spyglass_service/look/look.css')
    for (const [, name] of tokens.matchAll(/var\((--[\w-]+)/g)) expect(own.has(name) || name === '--type-scale' || css.includes(`${name}:`), name).toBe(true)
  })

  it.each(['light', 'dark'] as const)('keeps text readable on the page and on the side panel in %s', (theme) => {
    const colours = look[theme].colours
    for (const ground of ['paper', 'panel']) {
      for (const text of ['strong', 'ink', 'quiet', 'accent', 'failed', 'pos']) {
        expect(contrast(colours[text], colours[ground]), `${text} on ${ground}`).toBeGreaterThanOrEqual(4.5)
      }
    }
  })

  it('works the roles out again for a side panel that is dark on a light page', () => {
    expect(tokens).toMatch(/:root,\s*\.look-side\s*\{/)
    expect(tokens).toMatch(/:root\[data-side="dark"\] \.look-side\s*\{/)
  })
})
