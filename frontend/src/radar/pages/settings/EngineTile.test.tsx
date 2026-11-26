// Tests for the engine tile: the service's official mark where the icon set holds one, its two letters
// otherwise, always on the engine's own colour and hidden from screen readers.
import { cleanup, render } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { BRAND_MARKS } from './brandMarks'
import { EngineTile } from './EngineTile'

afterEach(cleanup)

const tileOf = (id: string, label = id) => render(<EngineTile engine={{ id, label }} />).container.querySelector('.rst-tile') as HTMLElement

describe('EngineTile', () => {
  it.each(['openrouter', 'anthropic', 'gemini', 'claude_code', 'lmstudio', 'ollama'])('draws the official mark of "%s" in one colour, without letters', (id) => {
    const tile = tileOf(id)
    const path = tile.querySelector('svg path')
    expect(path?.getAttribute('d')).toBe(BRAND_MARKS[id].path)
    expect(tile.querySelector('svg')).toHaveAttribute('fill', 'currentColor')
    expect(tile.textContent).toBe('')
    expect(tile).toHaveClass('rst-tile--mark')
    expect(tile).toHaveAttribute('aria-hidden', 'true')
    expect(tile.getAttribute('style')).toContain(`--rst-engine-${id}`)
  })

  it('draws the official Antigravity icon on its own grid, in one colour, without letters', () => {
    const tile = tileOf('antigravity')
    const svg = tile.querySelector('svg')
    expect(svg?.querySelector('path')?.getAttribute('d')).toBe(BRAND_MARKS.antigravity.path)
    expect(svg).toHaveAttribute('viewBox', BRAND_MARKS.antigravity.viewBox)
    expect(svg).toHaveAttribute('fill', 'currentColor')
    expect(tile.textContent).toBe('')
    expect(tile).toHaveClass('rst-tile--mark')
  })

  it.each([
    ['openai', 'OA'],
    ['codex_cli', 'CX'],
  ])('keeps the two letters for "%s", whose official mark the owner only gives out after its terms are accepted, and borrows no other mark', (id, letters) => {
    const tile = tileOf(id)
    expect(tile.querySelector('svg')).toBeNull()
    expect(tile).toHaveTextContent(letters)
    expect(tile).not.toHaveClass('rst-tile--mark')
  })

  it('shows every one of the nine engines with a mark or, where none is held, its letters', () => {
    const ids = ['openrouter', 'anthropic', 'gemini', 'claude_code', 'lmstudio', 'ollama', 'antigravity', 'openai', 'codex_cli']
    for (const id of ids) {
      const tile = tileOf(id)
      const hasMark = tile.querySelector('svg path') !== null
      expect(hasMark || (tile.textContent ?? '').length === 2).toBe(true)
      cleanup()
    }
  })

  it('gives a custom server the first letters of its name on the neutral colour', () => {
    const tile = tileOf('custom-lab', 'Lab server')
    expect(tile).toHaveTextContent('LS')
    expect(tile.getAttribute('style')).toContain('--rst-engine-other')
  })

  it('holds marks only for the seven services whose official mark is bundled', () => {
    expect(Object.keys(BRAND_MARKS).sort()).toEqual(['anthropic', 'antigravity', 'claude_code', 'gemini', 'lmstudio', 'ollama', 'openrouter'])
  })
})
