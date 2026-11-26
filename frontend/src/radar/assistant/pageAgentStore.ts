// The page assistant's own UI state: which page's panel is open, and a first message handed over from
// elsewhere (the set-up page) for the panel to send as soon as it is ready. It is kept apart from the
// store of the assistant of Today, the Feed and the reader, which stays as it is.
import { useSyncExternalStore } from 'react'
import { navigate } from '../router'
import type { AgentName } from './agentApi'

/** The pages that carry the assistant button and the panel beside them. */
export type PanelPage = AgentName | 'papers' | 'help'

/** The agent of a page, or null for a page that has none yet. */
export function agentOf(page: PanelPage): AgentName | null {
  return page === 'profile' || page === 'sources' || page === 'settings' ? page : null
}

/** The page whose panel belongs to a route name, or null for a route with none (Today, the Feed, the reader). */
export function panelPageOf(routeName: string): PanelPage | null {
  return routeName === 'profile' || routeName === 'sources' || routeName === 'settings' || routeName === 'papers' || routeName === 'help' ? routeName : null
}

/** What the panel says about the page ("Profile", "Sources", "Settings"). */
export const PAGE_NAMES: Record<PanelPage, string> = {
  profile: 'Profile',
  sources: 'Sources',
  settings: 'Settings',
  papers: 'Find papers',
  help: 'How to',
}

export interface QueuedMessage {
  page: AgentName
  content: string
}

export interface PageAgentState {
  open: Record<PanelPage, boolean>
  queued: QueuedMessage | null
  /** Bumped when something asks the composer to take focus. */
  focusToken: number
}

let state: PageAgentState = {
  open: { profile: false, sources: false, settings: false, papers: false, help: false },
  queued: null,
  focusToken: 0,
}
const listeners = new Set<() => void>()

function set(patch: Partial<PageAgentState>): void {
  state = { ...state, ...patch }
  listeners.forEach((listener) => listener())
}

/** Current snapshot (stable between changes). */
export function getPageAgentState(): PageAgentState {
  return state
}

/** React hook: the page assistant's UI state. */
export function usePageAgentState(): PageAgentState {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
    () => state,
    () => state,
  )
}

/** Open or close the panel of one page. */
export function setPageAgentOpen(page: PanelPage, open: boolean): void {
  set({ open: { ...state.open, [page]: open } })
}

/** Open the panel of a page and ask its composer to take focus. */
export function focusPageAgent(page: PanelPage): void {
  set({ open: { ...state.open, [page]: true }, focusToken: state.focusToken + 1 })
}

/** Go to a page with its panel open and a first message sent for the reader once the panel is ready. */
export function openPageAgentWith(page: AgentName, content: string): void {
  set({ open: { ...state.open, [page]: true }, queued: { page, content } })
  navigate({ name: page })
}

/** Hand the queued message to the panel of `page` exactly once. */
export function takeQueuedMessage(page: AgentName): string | null {
  const queued = state.queued
  if (!queued || queued.page !== page) return null
  set({ queued: null })
  return queued.content
}

/** Back to the starting state (tests). */
export function resetPageAgentState(): void {
  state = { open: { profile: false, sources: false, settings: false, papers: false, help: false }, queued: null, focusToken: 0 }
  listeners.forEach((listener) => listener())
}
