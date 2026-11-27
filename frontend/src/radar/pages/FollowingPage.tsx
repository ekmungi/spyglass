// Following page: the areas of interest the reader follows and the sources Spyglass reads for them, on one
// page with no tabs. A line of counts and the two buttons that add come first; then one box per area with
// its details and its sources; then the general outlets, the sources not yet assigned, what the reader
// sends in, and (only for a data folder that still holds them) the earlier names and searches.
// The page's assistant is the one the service names `sources`; it reloads the page after it changes something.
import './sources/sources.css'
import './following/following.css'
import { clearResourceCache } from '../hooks/useResource'
import { Button, EmptyState, IconAdd, SectionRow, Skeleton, toast } from '../ui'
import { PageTitle } from '../assistant/PageAssistantButton'
import { useReloadOnAgentChange } from '../assistant/pageSignal'
import { AddSourceDialog } from './following/AddSourceDialog'
import { loadFollowing, loadSources, loadStatus, type SourcesView, type StatusView } from './following/api'
import { AreaBox, type AreaAction } from './following/AreaBox'
import { AreaDialog } from './following/AreaDialog'
import { findSourcesFor } from './following/findSources'
import { RemoveAreaDialog } from './following/RemoveAreaDialog'
import { SourceGroup } from './following/SourceGroup'
import { SourceDialog, type SourceRequest } from './following/SourceDialogs'
import type { SourceAction } from './following/SourceRow'
import type { FollowingArea, FollowingSource, FollowingView } from './following/types'
import { useDialogRequest } from './following/useDialogRequest'
import { useFollowingChanges } from './following/useFollowingChanges'
import { pageCounts } from './following/words'
import { CollectBar } from './sources/CollectBar'
import { FromYou } from './sources/FromYou'
import { useLoad } from './sources/useLoad'
import WatchPage from './WatchPage'

/** The Following page (no props). */
export default function FollowingPage() {
  const following = useLoad<FollowingView>((signal) => loadFollowing(signal), 'following')
  const status = useLoad<StatusView>((signal) => loadStatus(signal), 'following-status')
  const collectors = useLoad<SourcesView>((signal) => loadSources(signal), 'following-collectors')
  const view = following.data
  const reloadAll = () => {
    following.reload()
    status.reload()
    collectors.reload()
  }
  // The assistant adds areas and sources from the panel beside the page: load the content again.
  useReloadOnAgentChange('sources', reloadAll, false)

  const changes = useFollowingChanges(following.reload)
  const areaDialog = useDialogRequest<{ area: FollowingArea | null }>()
  const removeDialog = useDialogRequest<FollowingArea>()
  const sourceDialog = useDialogRequest<SourceRequest>()
  const addDialog = useDialogRequest<true>()

  /** An area changed: the page loads again, and the profile other pages read is out of date. */
  const areasChanged = () => {
    clearResourceCache('profile')
    following.reload()
  }

  const onAreaAction = (action: AreaAction, area: FollowingArea) => {
    const index = view?.areas.findIndex((entry) => entry.key === area.key) ?? 0
    if (action === 'edit') areaDialog.show({ area })
    else if (action === 'remove') removeDialog.show(area)
    else void changes.move(area, action === 'up' ? index - 1 : index + 1)
  }

  const onSourceAction = (action: SourceAction, source: FollowingSource) => {
    if (action === 'general') void changes.makeGeneral(source)
    else if (action === 'test') void changes.test(source)
    else sourceDialog.show({ action, source })
  }

  const areaChoices = (view?.areas ?? []).map((area) => ({ key: area.key, label: area.label }))
  const haveBuiltins = [...(view?.general ?? []), ...(view?.unassigned ?? []), ...(view?.areas.flatMap((area) => area.sources) ?? [])].flatMap((source) => (source.builtin ? [source.builtin] : []))
  const earlier = (view?.earlier.watch_names ?? 0) + (view?.earlier.subjects ?? 0) > 0

  return (
    <div className="r-page r-page--wide">
      <PageTitle page="sources">Following</PageTitle>
      <div className="rf-bar">
        <p className="r-page-meta">{view ? pageCounts(view) : 'Reading your areas and sources'}</p>
        <div className="rf-bar__buttons">
          <Button variant="secondary" icon={<IconAdd size={16} />} onClick={() => areaDialog.show({ area: null })}>
            Add area
          </Button>
          <Button variant="secondary" icon={<IconAdd size={16} />} onClick={() => addDialog.show(true)}>
            Add source
          </Button>
        </div>
      </div>

      <CollectBar status={status.data} onStatus={status.replace} onFinished={reloadAll} />
      {status.error && !status.data && <p className="r-meta">The collection status could not be read. {status.error}</p>}

      {following.loading && !view && (
        <div aria-busy="true" aria-label="Loading your areas and sources" className="rs-skeleton">
          <Skeleton width="25%" height={14} />
          <Skeleton lines={3} />
          <Skeleton width="25%" height={14} />
          <Skeleton lines={4} />
        </div>
      )}
      {following.error && (
        <div className="rs-error" role="alert">
          <p className="r-error-text">{view ? `Could not refresh the page. ${following.error}` : following.error}</p>
          <Button onClick={following.reload}>Try again</Button>
        </div>
      )}

      {view && (
        <>
          {view.areas.length === 0 && (
            <EmptyState
              title="No areas yet"
              body="An area is a field you want to follow, such as AI in healthcare. Add one, and Spyglass can find sources to read for it."
              action={
                <Button variant="primary" onClick={() => areaDialog.show({ area: null })}>
                  Add area
                </Button>
              }
            />
          )}
          {view.areas.map((area, index) => (
            <AreaBox
              key={area.key}
              area={area}
              index={index}
              total={view.areas.length}
              busyId={changes.busyId}
              onAreaAction={onAreaAction}
              onFindSources={findSourcesFor}
              onToggle={(source, enabled) => void changes.toggle(source, enabled)}
              onSourceAction={onSourceAction}
            />
          ))}
          <SourceGroup
            id="following-general"
            title="General outlets"
            intro="These outlets serve every area. Every story from them is judged against all your areas."
            emptyText="No general outlet yet. An outlet that serves every area, such as Hacker News, is listed here."
            sources={view.general}
            busyId={changes.busyId}
            onToggle={(source, enabled) => void changes.toggle(source, enabled)}
            onAction={onSourceAction}
          />
          <SourceGroup
            id="following-unassigned"
            title="Not yet assigned"
            intro="No area has been chosen for these yet. Until you choose, their stories are judged against all your areas, like a general outlet."
            sources={view.unassigned}
            busyId={changes.busyId}
            onToggle={(source, enabled) => void changes.toggle(source, enabled)}
            onAction={onSourceAction}
          />
          {collectors.data && <FromYou collectors={collectors.data.collectors} note={view.sent_by_you ? 'Set up' : 'Not set up'} />}
          {earlier && (
            <SectionRow id="following-earlier" title="Names and searches (the earlier way)" note={`${view.earlier.watch_names} names · ${view.earlier.subjects} searches`}>
              <WatchPage />
            </SectionRow>
          )}
        </>
      )}

      <AreaDialog
        key={`area-${areaDialog.key}`}
        open={areaDialog.open}
        area={areaDialog.value?.area ?? null}
        onClose={areaDialog.close}
        onDone={(area, find) => {
          areaDialog.close()
          areasChanged()
          if (find) findSourcesFor(area)
          else toast(areaDialog.value?.area ? `Saved ${area.label}` : `Added ${area.label}`)
        }}
      />
      {removeDialog.value && (
        <RemoveAreaDialog
          key={`remove-${removeDialog.key}`}
          open={removeDialog.open}
          area={removeDialog.value}
          onClose={removeDialog.close}
          onDone={(area) => {
            removeDialog.close()
            areasChanged()
            toast(`Removed ${area.label}`)
          }}
        />
      )}
      {sourceDialog.value && (
        <SourceDialog
          key={`source-${sourceDialog.key}`}
          open={sourceDialog.open}
          request={sourceDialog.value}
          areas={areaChoices}
          onClose={sourceDialog.close}
          onDone={(message) => {
            sourceDialog.close()
            following.reload()
            if (message) toast(message)
          }}
        />
      )}
      {addDialog.value && (
        <AddSourceDialog
          key={`add-${addDialog.key}`}
          open={addDialog.open}
          areas={areaChoices}
          haveBuiltins={haveBuiltins}
          onClose={addDialog.close}
          onAdded={(name) => {
            addDialog.close()
            following.reload()
            toast(`Added ${name}`)
          }}
        />
      )}
    </div>
  )
}
