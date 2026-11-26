// brandMarks: the marks drawn on the engine tiles of the AI engines tab.
// Eight engines show the owner's own picture file, unchanged in shape and colour, saved under ./marks with
// the name the owner gives it. Each is taken from the owner's own page or repository:
//   Google Antigravity  antigravity-icon__full-color.svg and antigravity-icon__white.svg, from
//                       https://antigravity.google/press
//   OpenRouter          glyph-grape.svg (light backgrounds) and glyph-volt.svg (dark backgrounds), from
//                       https://openrouter.ai/brand
//   Claude, Claude Code "Claude Spark - Clay.svg", from Anthropic's press kit at
//                       https://www.anthropic.com/press-kit. The kit holds no mark of Claude Code on its
//                       own (only a wordmark), so Claude Code shows the Claude mark as well.
//   LM Studio           lm-studio-icon-color.svg and lm-studio-icon-outline-white.svg, from
//                       https://lmstudio.ai/brand
//   Ollama              favicon-dark.svg (the black llama, for light backgrounds) and favicon.svg (the
//                       white llama, for dark backgrounds), from the docs folder of the owner's
//                       repository at https://github.com/ollama/ollama
//   OpenAI, Codex CLI   OAI_OpenAI-Blossom_Black.svg and OAI_OpenAI-Blossom_White.svg, from the logo
//                       archive on https://openai.com/brand/, which OpenAI gives out once its Marks
//                       usage terms are accepted there. Codex CLI is an OpenAI product and shows the
//                       same mark. The terms ask that the mark is shown as provided and is never more
//                       prominent than the application's own name.
// Where an owner gives a variant for dark backgrounds, the dark theme shows it; Claude has one file only.
// Google Gemini is the one mark still taken from an icon set: its path data is copied from the npm package
// simple-icons, version 16.38.1, licence CC0-1.0 (https://simpleicons.org), because Google gives out its
// Gemini brand files only after a log-in to its Partner Marketing Hub. The names and marks of the AI
// services belong to their owners and are shown only to identify each service.
import antigravityColor from './marks/antigravity/antigravity-icon__full-color.svg?no-inline'
import antigravityWhite from './marks/antigravity/antigravity-icon__white.svg?no-inline'
import claudeSpark from './marks/anthropic/Claude Spark - Clay.svg?no-inline'
import lmStudioColor from './marks/lmstudio/lm-studio-icon-color.svg?no-inline'
import lmStudioWhite from './marks/lmstudio/lm-studio-icon-outline-white.svg?no-inline'
import ollamaBlack from './marks/ollama/favicon-dark.svg?no-inline'
import ollamaWhite from './marks/ollama/favicon.svg?no-inline'
import openAiBlack from './marks/openai/OAI_OpenAI-Blossom_Black.svg?no-inline'
import openAiWhite from './marks/openai/OAI_OpenAI-Blossom_White.svg?no-inline'
import openRouterGrape from './marks/openrouter/glyph-grape.svg?no-inline'
import openRouterVolt from './marks/openrouter/glyph-volt.svg?no-inline'

/** One mark drawn from an icon set: the service it belongs to and its path on a 24 by 24 grid, in one colour. */
export interface BrandMark {
  /** The name of the service, as the icon set titles it. */
  title: string
  /** The icon set's slug, so the mark can be checked against a later version. */
  slug: string
  path: string
}

/** One owner's picture file: the address the bundled file is served from, per theme. */
export interface ImageMark {
  /** The file for light backgrounds, and for both themes when `dark` is left out. */
  light: string
  /** The owner's file for dark backgrounds, where the owner gives one. */
  dark?: string
  /**
   * How much the file is enlarged on the tile, 1 when left out. Some owners' files leave an empty margin
   * around the drawing (OpenAI's leaves half of the width and height empty), so the same picture size
   * would show their marks much smaller than the others. The value is one divided by the share of the
   * file that the drawing fills, measured in a browser; the file itself stays as the owner gives it.
   */
  zoom?: number
}

/** The path marks by engine id; only Google Gemini is still drawn from the icon set. */
export const BRAND_MARKS: Readonly<Record<string, BrandMark>> = {
  gemini: { title: 'Google Gemini', slug: 'googlegemini', path: 'M11.04 19.32Q12 21.51 12 24q0-2.49.93-4.68.96-2.19 2.58-3.81t3.81-2.55Q21.51 12 24 12q-2.49 0-4.68-.93a12.3 12.3 0 0 1-3.81-2.58 12.3 12.3 0 0 1-2.58-3.81Q12 2.49 12 0q0 2.49-.96 4.68-.93 2.19-2.55 3.81a12.3 12.3 0 0 1-3.81 2.58Q2.49 12 0 12q2.49 0 4.68.96 2.19.93 3.81 2.55t2.55 3.81' },
}

/** The owner's own files by engine id; Claude Code shows the Claude mark and Codex CLI the OpenAI mark. */
export const IMAGE_MARKS: Readonly<Record<string, ImageMark>> = {
  openrouter: { light: openRouterGrape, dark: openRouterVolt },
  anthropic: { light: claudeSpark },
  claude_code: { light: claudeSpark },
  lmstudio: { light: lmStudioColor, dark: lmStudioWhite },
  ollama: { light: ollamaBlack, dark: ollamaWhite, zoom: 1.1 },
  antigravity: { light: antigravityColor, dark: antigravityWhite, zoom: 1.3 },
  openai: { light: openAiBlack, dark: openAiWhite, zoom: 2 },
  codex_cli: { light: openAiBlack, dark: openAiWhite, zoom: 2 },
}
