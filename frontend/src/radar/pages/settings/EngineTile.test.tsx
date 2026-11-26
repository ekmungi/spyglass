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

  it.each([
    ['openai', 'OA'],
    ['antigravity', 'AG'],
    ['codex_cli', 'CX'],
  ])('keeps the two letters for "%s", whose mark the icon set does not hold, and borrows no other mark', (id, letters) => {
    const tile = tileOf(id)
    expect(tile.querySelector('svg')).toBeNull()
    expect(tile).toHaveTextContent(letters)
    expect(tile).not.toHaveClass('rst-tile--mark')
  })

  it('gives a custom server the first letters of its name on the neutral colour', () => {
    const tile = tileOf('custom-lab', 'Lab server')
    expect(tile).toHaveTextContent('LS')
    expect(tile.getAttribute('style')).toContain('--rst-engine-other')
  })

  it('holds marks only for the six services the icon set has', () => {
    expect(Object.keys(BRAND_MARKS).sort()).toEqual(['anthropic', 'claude_code', 'gemini', 'lmstudio', 'ollama', 'openrouter'])
  })
})
