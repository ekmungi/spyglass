// The fixed words of the Plugins and tools tab, and the fallback wording of its rows. The texts the
// service sends win; the fallbacks are used only for a part of a row the service left out.
import type { PluginState } from './pluginsRow'

export const PLUGINS_LEAD =
  'Your sources themselves, such as a news site or a journal, are on the Following page. One plug-in serves many sources: the feed reader reads every site that publishes a feed.'

export const ADD_PLUGIN_NOTE =
  'Later: a plug-in from outside, such as a connector for PubMed or arXiv, or a search service with your own key.'

/** The state words shown beside a plug-in's name. */
export const STATE_LABEL: Record<PluginState, string> = {
  ready: 'Ready',
  needs_key: 'Needs a key',
  not_installed: 'Not installed',
  failing: 'Failing',
}

interface Fallback {
  name: string
  summary: string
  usedBy: string
}

/** Row wording by plug-in id, for a row the service describes only in part. */
export const FALLBACK_TEXT: Record<string, Fallback> = {
  feed_reader: { name: 'Feed reader', summary: 'Reads any site that publishes a feed.', usedBy: 'Following' },
  web_reader: { name: 'Web page reader', summary: 'Opens a page you give it, reads its text and finds its feed.', usedBy: 'the assistants and the reader' },
  file_reader: { name: 'File reader', summary: 'Reads a PDF or another file you attach.', usedBy: 'the assistants' },
  news_search: { name: 'News search', summary: 'Searches the news for the names and subjects you set up earlier.', usedBy: 'Following (the earlier way)' },
  slack: { name: 'Slack connector', summary: 'Reads the links you post in one Slack channel.', usedBy: 'Following, From you' },
  mail: { name: 'Mail connector', summary: 'Reads newsletters and links under a mail label.', usedBy: 'Following, From you' },
  raindrop: { name: 'Raindrop connector', summary: 'Brings in the pages you bookmark in Raindrop.', usedBy: 'Following, From you' },
  video_transcriber: { name: 'Video transcriber', summary: 'Turns a video into text that Spyglass can read.', usedBy: 'the reader' },
}
