// Tests for the engine tile: each engine shows the owner's own picture file, the one path mark that is
// still taken from the icon set, or its two letters, hidden from screen readers.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { cleanup, render } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { BRAND_MARKS, IMAGE_MARKS } from './brandMarks'
import { EngineTile } from './EngineTile'

afterEach(cleanup)

const tileOf = (id: string, label = id) => render(<EngineTile engine={{ id, label }} />).container.querySelector('.rst-tile') as HTMLElement

/** The engines that show an owner's file, with the file names they must show (light, then dark). */
const OWNER_FILES: Record<string, [string, string | null]> = {
  openrouter: ['glyph-grape.svg', 'glyph-volt.svg'],
  anthropic: ['Claude%20Spark%20-%20Clay.svg', null],
  claude_code: ['Claude%20Spark%20-%20Clay.svg', null],
  lmstudio: ['lm-studio-icon-color.svg', 'lm-studio-icon-outline-white.svg'],
  ollama: ['favicon-dark.svg', 'favicon.svg'],
  antigravity: ['antigravity-icon__full-color.svg', 'antigravity-icon__white.svg'],
  openai: ['OAI_OpenAI-Blossom_Black.svg', 'OAI_OpenAI-Blossom_White.svg'],
  codex_cli: ['OAI_OpenAI-Blossom_Black.svg', 'OAI_OpenAI-Blossom_White.svg'],
}

describe('EngineTile', () => {
  it.each(Object.keys(OWNER_FILES))('shows the owner\'s own file for "%s" as an image, with no letters and no path', (id) => {
    const [light, dark] = OWNER_FILES[id]
    const tile = tileOf(id)
    // A single file serves both themes and is never hidden; two files are told apart by theme.
    const lightImg = tile.querySelector(dark ? 'img.rst-tile__img--light' : 'img.rst-tile__img--any')
    expect(lightImg?.getAttribute('src')).toBe(IMAGE_MARKS[id].light)
    expect(IMAGE_MARKS[id].light).toContain(light)
    expect(lightImg).toHaveAttribute('alt', '')
    const darkImg = tile.querySelector('img.rst-tile__img--dark')
    if (dark) {
      expect(darkImg?.getAttribute('src')).toBe(IMAGE_MARKS[id].dark)
      expect(IMAGE_MARKS[id].dark).toContain(dark)
    } else {
      // One file for both themes: the owner gives no second variant.
      expect(darkImg).toBeNull()
      expect(IMAGE_MARKS[id].dark).toBeUndefined()
    }
    expect(tile.querySelector('svg')).toBeNull()
    expect(tile.textContent).toBe('')
    expect(tile).toHaveClass('rst-tile--image')
    expect(tile).toHaveAttribute('aria-hidden', 'true')
    expect(tile.getAttribute('style')).toContain(`--rst-engine-${id}`)
  })

  it('draws Google Gemini from the icon set in one colour, because Google gives out its brand files only after a log-in', () => {
    const tile = tileOf('gemini')
    expect(tile.querySelector('svg path')?.getAttribute('d')).toBe(BRAND_MARKS.gemini.path)
    expect(tile.querySelector('svg')).toHaveAttribute('fill', 'currentColor')
    expect(tile.querySelector('img')).toBeNull()
    expect(tile.textContent).toBe('')
    expect(tile).toHaveClass('rst-tile--mark')
    expect(tile).toHaveAttribute('aria-hidden', 'true')
    expect(tile.getAttribute('style')).toContain('--rst-engine-gemini')
  })

  it('shows each of the nine engines with an owner\'s file or, for Gemini, its icon-set mark', () => {
    const ids = ['openrouter', 'anthropic', 'gemini', 'claude_code', 'lmstudio', 'ollama', 'antigravity', 'openai', 'codex_cli']
    for (const id of ids) {
      const tile = tileOf(id)
      const hasImage = tile.querySelector('img') !== null
      const hasPath = tile.querySelector('svg path') !== null
      expect(hasImage || hasPath).toBe(true)
      cleanup()
    }
  })

  it('gives a custom server the first letters of its name on the neutral colour', () => {
    const tile = tileOf('custom-lab', 'Lab server')
    expect(tile).toHaveTextContent('LS')
    expect(tile.getAttribute('style')).toContain('--rst-engine-other')
  })

  it('holds one path mark (Gemini) and an image mark for each of the other eight engines', () => {
    expect(Object.keys(BRAND_MARKS)).toEqual(['gemini'])
    expect(Object.keys(IMAGE_MARKS).sort()).toEqual(Object.keys(OWNER_FILES).sort())
  })

  it('keeps the owner files in the marks folder unchanged in shape, with no script and no outside reference', () => {
    const dir = resolve(__dirname, 'marks')
    const files = [
      'antigravity/antigravity-icon__full-color.svg',
      'antigravity/antigravity-icon__white.svg',
      'openrouter/glyph-grape.svg',
      'openrouter/glyph-volt.svg',
      'anthropic/Claude Spark - Clay.svg',
      'lmstudio/lm-studio-icon-color.svg',
      'lmstudio/lm-studio-icon-outline-white.svg',
      'ollama/favicon.svg',
      'ollama/favicon-dark.svg',
      'openai/OAI_OpenAI-Blossom_Black.svg',
      'openai/OAI_OpenAI-Blossom_White.svg',
    ]
    for (const name of files) {
      const svg = readFileSync(resolve(dir, name), 'utf8')
      expect(svg.startsWith('<svg '), name).toBe(true)
      expect(svg, name).not.toMatch(/<script|<image|<foreignObject|xlink:href|\shref=|\son[a-z]+=|url\(\s*['"]?https?:/i)
    }
  })

  it('enlarges a file that carries an empty margin, so that every drawing fills its tile to the same degree', () => {
    // OpenAI's file leaves half of its width and height empty around the mark, so it is shown at twice the size.
    expect(tileOf('openai').getAttribute('style')).toContain('--rst-mark-zoom: 2')
    cleanup()
    expect(tileOf('codex_cli').getAttribute('style')).toContain('--rst-mark-zoom: 2')
    cleanup()
    // A file whose drawing reaches its edges is shown as it is.
    expect(tileOf('lmstudio').getAttribute('style')).toContain('--rst-mark-zoom: 1')
    const css = readFileSync(resolve(__dirname, 'engines.css'), 'utf8')
    expect(css).toMatch(/\.rst-tile__img\s*\{[^}]*width:\s*22px[^}]*transform:\s*scale\(var\(--rst-mark-zoom, 1\)\)/)
    expect(css).toMatch(/\.rst-tile--image\s*\{[^}]*overflow:\s*hidden/)
  })

  it('shows the light file in the light theme and the dark file in the dark theme, on a neutral tile', () => {
    const css = readFileSync(resolve(__dirname, 'engines.css'), 'utf8')
    expect(css).toMatch(/\.rst-tile--image\s*\{[^}]*background:\s*var\(--paper-raised\)/)
    expect(css).toMatch(/\.rst-tile__img--dark\s*\{[^}]*display:\s*none/)
    expect(css).toMatch(/:root\[data-theme='dark'\][^{]*\.rst-tile__img--dark\s*\{[^}]*display:\s*block/)
    expect(css).toMatch(/:root\[data-theme='dark'\][^{]*\.rst-tile__img--light\s*\{[^}]*display:\s*none/)
  })
})
