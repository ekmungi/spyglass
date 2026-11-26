// Sources page: where Spyglass gets its material. A header line (last collection, next brief,
// Collect now), then one strip of three tabs: the feeds (with Hacker News and
// the community paper picks), the Watch page, and what the reader sends in. The page opens on Feeds.
// The chosen tab is part of the address, so a reload stays on it.
// The Feeds and From you tabs stay in the page, hidden, when not selected, so text typed in them is kept; the
// Watch tab is built when it is opened, because it loads a good deal of its own.
import './sources/sources.css'
import { useCallback, type ReactNode } from 'react'
import { DEFAULT_SOURCES_TAB, navigate, useRoute, type SourcesTab } from '../router'
import { Button, Skeleton, Tabs, type TabItem } from '../ui'
import { loadSources, loadStatus, type FeedRow, type SourcesView, type StatusView } from './sources/api'
import { CollectBar } from './sources/CollectBar'
import { fromYouAlert } from './sources/collectorHealth'
import { failingAlert } from './sources/feedHealth'
import { FeedsSection } from './sources/FeedsSection'
import { FromYou } from './sources/FromYou'
import { useLoad } from './sources/useLoad'
import WatchPage from './WatchPage'
import { PageTitle } from '../assistant/PageAssistantButton'
import { useReloadOnAgentChange } from '../assistant/pageSignal'

/** One tab's content. It stays in the page when it is not selected, only hidden, so its state is kept. */
function Panel({ shown, children }: { shown: boolean; children: ReactNode }) {
  return (
    <div role="tabpanel" className="rs-panel" hidden={!shown}>
      {children}
    </div>
  )
}

/** The Sources page (no props). The tab comes from the address and a click on a tab changes the address. */
export default function SourcesPage() {
  const route = useRoute()
  const sources = useLoad<SourcesView>((signal) => loadSources(signal), 'sources')
  const status = useLoad<StatusView>((signal) => loadStatus(signal), 'sources-status')
  const view = sources.data
  // The sources assistant adds feeds from the panel beside the page: load the lists again. The forms on the
  // page stay mounted, so nothing typed in them is lost.
  useReloadOnAgentChange(
    'sources',
    () => {
      sources.reload()
      status.reload()
    },
    false,
  )
  const tab: SourcesTab = route.name === 'sources' && route.tab ? route.tab : DEFAULT_SOURCES_TAB

  // A tab change replaces the history entry, so Back leaves the page instead of stepping through its tabs.
  const choose = useCallback((key: string) => navigate({ name: 'sources', tab: key as SourcesTab }, { replace: true }), [])

  const tabs: TabItem[] = [
    { key: 'feeds', label: 'Feeds', alert: view ? failingAlert(view.feeds) : undefined },
    { key: 'watch', label: 'Watch' },
    { key: 'from-you', label: 'From you', alert: view ? fromYouAlert(view.collectors) : undefined },
  ]

  const setFeeds = (feeds: FeedRow[]) => {
    if (view) sources.replace({ ...view, feeds })
  }

  return (
    <div className="r-page r-page--wide">
      <PageTitle page="sources">Sources</PageTitle>
      <p className="r-page-meta">Where your material comes from, and whether each source is working.</p>

      <CollectBar
        status={status.data}
        onStatus={status.replace}
        onFinished={() => {
          sources.reload()
          status.reload()
        }}
      />
      {status.error && !status.data && <p className="r-meta">The collection status could not be read. {status.error}</p>}

      {sources.loading && !view && tab !== 'watch' && (
        <div aria-busy="true" aria-label="Loading your sources" className="rs-skeleton">
          <Skeleton width="25%" height={14} />
          <Skeleton lines={3} />
          <Skeleton width="25%" height={14} />
          <Skeleton lines={4} />
        </div>
      )}

      {sources.error && tab !== 'watch' && (
        <div className="rs-error" role="alert">
          <p className="r-error-text">{view ? `Could not refresh the sources. ${sources.error}` : sources.error}</p>
          <Button onClick={sources.reload}>Try again</Button>
        </div>
      )}

      {/* The strip does not wait for the sources: the Watch tab has its own data, and the others show a
          skeleton or the error above until theirs arrives. */}
      <Tabs label="Sources" tabs={tabs} value={tab} onChange={choose} />
      {/* The Feeds and From you groups stay mounted and the unselected one is hidden, so text typed and not yet
          submitted (a feed address, a link) is still there after a visit to another tab. */}
      {view && (
        <>
          <Panel shown={tab === 'feeds'}>
            <FeedsSection feeds={view.feeds} onChange={setFeeds} />
          </Panel>
          <Panel shown={tab === 'from-you'}>
            <FromYou collectors={view.collectors} />
          </Panel>
        </>
      )}
      {tab === 'watch' && (
        <Panel shown>
          <WatchPage />
        </Panel>
      )}
    </div>
  )
}
