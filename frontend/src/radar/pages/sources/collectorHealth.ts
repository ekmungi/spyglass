// The alert mark for the From you tab. The rule that marks a channel as failing marks its tab too, so a
// source that is only not set up gets no mark.
import type { CollectorRow } from './api'
import { CHANNELS, channelRow, isChannelFailing } from './fromYouChannels'

/** The alert text for the From you tab ("1 channel is failing"), or undefined when no channel is set up but failing. */
export function fromYouAlert(collectors: readonly CollectorRow[]): string | undefined {
  const count = CHANNELS.filter((channel) => isChannelFailing(channelRow(channel, collectors))).length
  if (count === 0) return undefined
  return count === 1 ? '1 channel is failing' : `${count} channels are failing`
}
