// builtinSources: the two sources Spyglass offers by name instead of by address, Hacker News and the
// community paper picks. Each one is a row of the feeds list once added, and the "Add a source" control
// offers only the ones that are not there.
import type { BuiltinKind, FeedRow } from './api'

export interface BuiltinSource {
  kind: BuiltinKind
  /** The name the service gives the row, and the name the control offers. */
  name: string
  /** One line saying what the source brings. */
  hint: string
}

export const BUILTIN_SOURCES: readonly BuiltinSource[] = [
  { kind: 'hacker_news', name: 'Hacker News', hint: 'The stories on its front page' },
  { kind: 'community_papers', name: 'Community papers (Hugging Face)', hint: 'The papers its community picks each day' },
]

/** The built-in sources that are not in the feed list yet, in their fixed order. */
export function missingBuiltins(feeds: readonly FeedRow[]): BuiltinSource[] {
  return BUILTIN_SOURCES.filter((source) => !feeds.some((feed) => feed.kind === source.kind))
}
