// Guards for the HelpFlow style sheet, checked in its text because jsdom does not draw: every colour comes from the
// tokens, and the pair of steps stacks in a narrow window.
/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

// The path goes through a variable: written inline, the bundler would turn it into a web address.
const read = (path: string) => readFileSync(new URL(path, import.meta.url), 'utf8')

describe('helpFlow.css', () => {
  const css = read('./helpFlow.css')

  it('takes every colour from the tokens and adds no new colour value', () => {
    expect(css).not.toMatch(/#[0-9a-fA-F]{3,8}\b/)
    expect(css).not.toMatch(/\b(rgb|rgba|hsl|hsla|oklch)\(/)
  })

  it('lets the pair of steps stack in a narrow window', () => {
    expect(css).toMatch(/\.rhf__pair\s*\{[^}]*grid-template-columns:\s*repeat\(auto-fit/)
  })
})
