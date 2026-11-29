// useFeedFinder: the "Find" step of adding a source. It looks for the feed behind an address with the
// existing feed finding (the service reads the page and checks each feed it finds), and keeps what the
// reader needs to see: the checks that passed, the feed chosen, the other feeds on the page, and the
// reason when nothing was found. A page that has no feed but lists articles is offered as the one
// choice: Spyglass then reads the page itself.
import { useCallback, useRef, useState } from 'react'
import { errorMessage } from '../../api/errors'
import { discoverFeeds, type FeedCandidate, type PageOffer } from './api'
import { cleanKind, type SourceKind } from './types'

/** One feed the reader may add. */
export interface FoundFeed {
  url: string
  name: string
  suggestedKind: SourceKind | null
  /** True when the service has already read and checked this feed. */
  checked: boolean
  followed: boolean
  /** Set when this is a page without a feed: how many articles it lists now, and the first titles. */
  page?: { count: number; titles: string[] }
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

/** A page the service offers, or null when the reply holds none; titles that are not text are dropped. */
function toPage(offer: PageOffer | null | undefined): FoundFeed | null {
  if (!offer || typeof offer.address !== 'string' || !offer.address) return null
  const titles = Array.isArray(offer.titles) ? offer.titles.filter((title): title is string => typeof title === 'string' && title.trim() !== '') : []
  return {
    url: offer.address,
    name: typeof offer.name === 'string' && offer.name ? offer.name : offer.address,
    suggestedKind: cleanKind(offer.suggested_kind),
    checked: true,
    followed: offer.already_followed === true,
    page: { count: typeof offer.count === 'number' ? offer.count : titles.length, titles },
  }
}

/** The checks shown for a chosen feed, or for a page that has no feed. */
export function checksFor(feed: FoundFeed): Check[] {
  if (feed.page) {
    const listed = `It lists ${feed.page.count} articles now`
    return [
      { text: 'This page has no feed. Spyglass will read the page itself.', ok: true },
      feed.followed ? { text: 'You already follow this page', ok: false } : { text: 'You do not follow it yet', ok: true },
      { text: feed.page.titles.length > 0 ? `${listed}, for example:` : `${listed}.`, ok: true },
    ]
  }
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
      const page = feeds.length === 0 ? toPage(found.page) : null
      if (page) setState({ ...START, chosen: page })
      else if (feeds.length === 0) setState({ ...START, problem: found.reason ?? 'No feed was found at that address.', canTryAddress: true })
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
