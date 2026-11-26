// PageAssistantButton: the same speech-bubble button at the top right of every page's title. On
// Profile, Sources and Settings it opens that page's agent; on Today, the Feed and the reader it opens
// the assistant they already have; on a page without an agent it opens the panel with one sentence.
import type { ReactNode } from 'react'
import { IconAsk, IconButton } from '../ui'
import { focusComposer, setAssistOpen, useAssistState, type Surface } from './assistStore'
import { focusPageAgent, setPageAgentOpen, usePageAgentState, type PanelPage } from './pageAgentStore'
import './pageAgent.css'

/** Where the button belongs: a page with the page assistant, or one of the three with the older assistant. */
export type ButtonPage = PanelPage | Surface

/** The label of the button, as the tip and the accessible name. */
export const BUTTON_LABEL = 'Assistant for this page'

const OLDER_SURFACES: readonly string[] = ['today', 'feed', 'reader']

/** The button for `page`; it is pressed while that page's assistant is open. */
export function PageAssistantButton({ page }: { page: ButtonPage }) {
  const agents = usePageAgentState()
  const older = useAssistState()
  const isOlder = OLDER_SURFACES.includes(page)
  const open = isOlder ? older.open[page as Surface] : agents.open[page as PanelPage]
  const press = () => {
    if (isOlder) {
      if (open) setAssistOpen(page as Surface, false)
      else focusComposer(page as Surface)
    } else if (open) setPageAgentOpen(page as PanelPage, false)
    else focusPageAgent(page as PanelPage)
  }
  return <IconButton label={BUTTON_LABEL} icon={<IconAsk size={18} />} pressed={open} onClick={press} tooltipSide="bottom" />
}

/** A page's title with the assistant button at its top right. */
export function PageTitle({ page, children }: { page: ButtonPage; children: ReactNode }) {
  return (
    <div className="r-titlerow">
      <h1 className="r-page-title">{children}</h1>
      <PageAssistantButton page={page} />
    </div>
  )
}
