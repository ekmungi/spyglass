// "Find sources" for an area: hand the assistant that request on a NEW conversation. The assistant can look
// sites up only at the start of a conversation, so the request never goes into a conversation that is
// already running. The panel opens beside the page and sends the message for the reader.
import { openPageAgentWith } from '../../assistant/pageAgentStore'

/** The request sent for an area: its name is what the assistant reads on the page to find the area. */
export function findSourcesMessage(area: { label: string }): string {
  return `Find sources for my area "${area.label}".`
}

/** Open the assistant of the Following page on a new conversation and send the request for `area`. */
export function findSourcesFor(area: { label: string }): void {
  openPageAgentWith('sources', findSourcesMessage(area), { fresh: true })
}
