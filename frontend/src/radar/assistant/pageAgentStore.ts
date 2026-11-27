// The page assistant's own UI state: which page's panel is open, and a first message handed over from
// elsewhere (the set-up page) for the panel to send as soon as it is ready. It is kept apart from the
// store of the assistant of Today, the Feed and the reader, which stays as it is.
import { useSyncExternalStore } from 'react'
import { navigate } from '../router'
import type { AgentName } from './agentApi'
import type { Route } from '../router'

/** The pages that carry the assistant button and the panel beside them. */
export type PanelPage = AgentName | 'papers' | 'help'

/** The agent of a page, or null for a page that has none yet. */
export function agentOf(page: PanelPage): AgentName | null {
  return page === 'profile' || page === 'sources' || page === 'settings' ? page : null
}

/**
 * The page whose panel belongs to a route name, or null for a route with none (Today, the Feed, the reader).
 * The Following page's assistant is still the one the service names `sources`.
 */
export function panelPageOf(routeName: string): PanelPage | null {
  if (routeName === 'following') return 'sources'
  return routeName === 'profile' || routeName === 'settings' || routeName === 'papers' || routeName === 'help' ? routeName : null
}

/** The route of the page an agent belongs to. */
function routeOfAgent(page: AgentName): Route {
  return page === 'sources' ? { name: 'following' } : { name: page }
}

/** What the panel says about the page ("Profile", "Following", "Settings"). */
export const PAGE_NAMES: Record<PanelPage, string> = {
  profile: 'Profile',
  sources: 'Following',
  settings: 'Settings',
  papers: 'Find papers',
  help: 'How to',
}

export interface QueuedMessage {
  page: AgentName
  content: string
  /** True when the message must start a new conversation (the assistant looks sites up only at the start of one). */
  fresh: boolean
  /** When it was queued; a message nobody picked up within QUEUED_MESSAGE_TTL_MS is dropped. */
  at: number
}

/** How long a queued first message waits for its panel; later it would be sent by surprise. */
export const QUEUED_MESSAGE_TTL_MS = 60_000

export interface PageAgentState {
  open: Record<PanelPage, boolean>
  queued: QueuedMessage | null
  /** Bumped when something asks the composer to take focus. */
  focusToken: number
  /** A request to show a tab of Settings; each request has its own token, so asking twice works twice. */
  settingsTab: { tab: string; token: number } | null
}

let state: PageAgentState = {
  open: { profile: false, sources: false, settings: false, papers: false, help: false },
  queued: null,
  focusToken: 0,
  settingsTab: null,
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

/**
 * Go to a page with its panel open and a first message sent for the reader once the panel is ready.
 * With `fresh` the panel begins a new conversation before sending it, unless the conversation is empty.
 */
export function openPageAgentWith(page: AgentName, content: string, options: { fresh?: boolean } = {}): void {
  set({ open: { ...state.open, [page]: true }, queued: { page, content, fresh: options.fresh === true, at: Date.now() } })
  navigate(routeOfAgent(page))
}

/**
 * Go to a page with its panel open on a new conversation and nothing sent. An empty first message only
 * asks for the new conversation (it is started unless the present one is empty); the panel sends nothing.
 */
export function openPageAgentFresh(page: AgentName): void {
  openPageAgentWith(page, '', { fresh: true })
}

/** Ask the Settings page to show one of its tabs (also when its address already names that tab). */
export function requestSettingsTab(tab: string): void {
  set({ settingsTab: { tab, token: (state.settingsTab?.token ?? 0) + 1 } })
}

/**
 * Show Settings on its AI engines tab. On Settings itself the tab is asked for, because the address
 * already names the page; from another page the address is followed.
 */
export function openAiEngines(from: PanelPage): void {
  if (from === 'settings') requestSettingsTab('engines')
  else navigate({ name: 'settings', section: 'engines' })
}

/** The message waiting for the panel of `page` and whether it wants a new conversation, without taking it. */
export function peekQueuedMessage(page: AgentName): { content: string; fresh: boolean } | null {
  const queued = state.queued
  if (!queued || queued.page !== page || Date.now() - queued.at > QUEUED_MESSAGE_TTL_MS) return null
  return { content: queued.content, fresh: queued.fresh }
}

/** Hand the queued message to the panel of `page` exactly once. */
export function takeQueuedMessage(page: AgentName): string | null {
  const queued = state.queued
  if (!queued || queued.page !== page) return null
  set({ queued: null })
  return Date.now() - queued.at <= QUEUED_MESSAGE_TTL_MS ? queued.content : null
}

/** Back to the starting state (tests). */
export function resetPageAgentState(): void {
  state = { open: { profile: false, sources: false, settings: false, papers: false, help: false }, queued: null, focusToken: 0, settingsTab: null }
  listeners.forEach((listener) => listener())
}
