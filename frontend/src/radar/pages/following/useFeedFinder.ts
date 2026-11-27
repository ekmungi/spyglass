// useFeedFinder: the "Find" step of adding a source. It looks for the feed behind an address with the
// existing feed finding (the service reads the page and checks each feed it finds), and keeps what the
// reader needs to see: the checks that passed, the feed chosen, the other feeds on the page, and the
// reason when nothing was found.
import { useCallback, useRef, useState } from 'react'
import { errorMessage } from '../../api/errors'
import { discoverFeeds, type FeedCandidate } from './api'
import { cleanKind, type SourceKind } from './types'

/** One feed the reader may add. */
export interface FoundFeed {
  url: string
  name: string
  suggestedKind: SourceKind | null
  /** True when the service has already read and checked this feed. */
  checked: boolean
  followed: boolean
}

/** One line of the checks: what was looked at and whether it passed. */
export interface Check {
  text: string
  ok: boolean
}

export interface FinderState {
  busy: boolean
  chosen: FoundFeed | null
  /** The other feeds of a page that has several, for the reader to choose from. */
  choices: FoundFeed[]
  problem: string | null
  /** True when nothing was found, so the address itself may be tried as a feed. */
  canTryAddress: boolean
}

const START: FinderState = { busy: false, chosen: null, choices: [], problem: null, canTryAddress: false }

const toFeed = (candidate: FeedCandidate): FoundFeed => ({
  url: candidate.feed_url,
  name: candidate.name,
  suggestedKind: cleanKind(candidate.suggested_kind),
  checked: true,
  followed: candidate.already_subscribed,
})

/** The checks shown for a chosen feed. */
export function checksFor(feed: FoundFeed): Check[] {
  if (!feed.checked) return [{ text: 'Spyglass checks the address when you add it. If it is not a feed, you are told and nothing is added.', ok: true }]
  return [
    { text: `Found a feed: ${feed.name}`, ok: true },
    feed.followed ? { text: 'You already follow this feed', ok: false } : { text: 'You do not follow it yet', ok: true },
  ]
}

/** The state of the Find step and the three things the reader can do in it. */
export function useFeedFinder() {
  const [state, setState] = useState<FinderState>(START)
  const [address, setAddress] = useState('')
  // Counts the looks started and the resets; an answer that comes back for an older look is thrown away,
  // so a late answer never fills the form for an address that is no longer in the field.
  const latest = useRef(0)

  /** Look for the feed behind `text`; a page with one feed chooses it, a page with several lists them. */
  const find = useCallback(async (text: string) => {
    const url = text.trim()
    const mine = ++latest.current
    setAddress(url)
    if (!/^https?:\/\//i.test(url)) {
      setState({ ...START, problem: 'Enter a full web address starting with http:// or https://.' })
      return
    }
    setState({ ...START, busy: true })
    try {
      const found = await discoverFeeds(url)
      if (mine !== latest.current) return
      const feeds = found.candidates.map(toFeed)
      const fresh = feeds.filter((feed) => !feed.followed)
      if (feeds.length === 0) setState({ ...START, problem: found.reason ?? 'No feed was found at that address.', canTryAddress: true })
      else if (fresh.length === 0) setState({ ...START, chosen: feeds[0] })
      else if (fresh.length === 1) setState({ ...START, chosen: fresh[0] })
      else setState({ ...START, choices: fresh })
    } catch (cause) {
      if (mine !== latest.current) return
      setState({ ...START, problem: errorMessage(cause), canTryAddress: true })
    }
  }, [])

  /** Take one of the feeds a page offers. */
  const choose = useCallback((feed: FoundFeed) => {
    latest.current += 1
    setState({ ...START, chosen: feed, choices: [] })
  }, [])

  /** Treat the typed address as the address of a feed; the service checks it when the source is added. */
  const tryAddress = useCallback(() => {
    let name = address
    try {
      name = new URL(address).hostname
    } catch {
      // The address was checked to start with http(s) already; keep it as the name if it still does not parse.
    }
    setState({ ...START, chosen: { url: address, name, suggestedKind: null, checked: false, followed: false } })
  }, [address])

  /** Forget the result, because the address was changed. */
  const reset = useCallback(() => {
    latest.current += 1
    setState(START)
  }, [])

  return { state, find, choose, tryAddress, reset }
}
