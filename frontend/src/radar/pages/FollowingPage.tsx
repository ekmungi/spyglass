// Following page: the areas of interest the reader follows and the sources Spyglass reads for them, on one
// page with no tabs. A line of counts and the two buttons that add come first; then one box per area with
// its details and its sources; then the general outlets, the sources not yet assigned, what the reader
// sends in, and (only for a data folder that still holds them) the earlier names and searches.
// The page's assistant is the one the service names `sources`; it reloads the page after it changes something.
import './sources/sources.css'
import './following/following.css'
import { useCallback, useEffect, useRef } from 'react'
import { clearResourceCache } from '../hooks/useResource'
import { Button, EmptyState, IconAdd, SectionList, SectionRow, Skeleton, toast } from '../ui'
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
import { replaceSourceIn, useFollowingChanges } from './following/useFollowingChanges'
import { pageCounts, plural } from './following/words'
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
  // The assistant changes areas and sources: what is cached about the profile (the Feed's area tabs read it)
  // and this page's own content are loaded again.
  const reloadAll = () => {
    clearResourceCache('profile')
    following.reload()
    status.reload()
    collectors.reload()
  }
  // The assistant adds areas and sources from the panel beside the page: load the content again.
  useReloadOnAgentChange('sources', reloadAll, false)

  const viewRef = useRef(view)
  useEffect(() => {
    viewRef.current = view
  })
  // A source the service answered with after a test or a fix replaces its row at once.
  const { replace: replaceView } = following
  const replaceSource = useCallback((source: FollowingSource) => {
    const current = viewRef.current
    if (current) replaceView(replaceSourceIn(current, source))
  }, [replaceView])
  const changes = useFollowingChanges(following.reload, () => viewRef.current?.areas ?? [], replaceSource)
  const { takeFocusArea } = changes
  // Set when a dialog changed something: the control it was opened from may be gone once the page has loaded.
  const checkFocus = useRef(false)
  // After a move, the page has loaded the new order: the area's menu button gets focus back, since the box moved.
  // After a dialog changed something, focus that was left on a control that is gone goes to the page heading.
  useEffect(() => {
    if (following.loading) return
    const label = takeFocusArea()
    if (label) Array.from(document.querySelectorAll<HTMLElement>('button')).find((button) => button.getAttribute('aria-label') === `Actions for ${label}`)?.focus()
    if (checkFocus.current) {
      checkFocus.current = false
      const held = document.activeElement
      const heading = document.querySelector<HTMLElement>('h1')
      if ((!held || held === document.body) && heading) {
        if (!heading.hasAttribute('tabindex')) heading.tabIndex = -1
        heading.focus()
      }
    }
  }, [following.loading, takeFocusArea])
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
    if (action === 'edit') areaDialog.showLater({ area })
    else if (action === 'remove') removeDialog.showLater(area)
    else void changes.move(area.key, action === 'up' ? -1 : 1)
  }

  /** A source row stored a change: the page loads again, and if the row moved to another box, focus goes to the heading. */
  const sourceChanged = () => {
    checkFocus.current = true
    following.reload()
  }

  const onSourceAction = (action: SourceAction, source: FollowingSource) => {
    if (action === 'test') void changes.test(source)
    else if (action === 'fix') void changes.fix(source)
    else if (action === 'clear') changes.clear(source.id)
    // Removing asks first, in a window that hands focus back to the button it was opened from.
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

      <div role="status" aria-label="Changes" className="r-sr-only">
        {changes.announcement}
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
          {/* One list: the areas and the boxes below them open or close together; the source rows inside are not part of it. */}
          <SectionList>
            {view.areas.map((area, index) => (
              <AreaBox
                key={area.key}
                area={area}
                index={index}
                total={view.areas.length}
                busy={changes.busy}
                notes={changes.notes}
                onAreaAction={onAreaAction}
                onFindSources={findSourcesFor}
                onToggle={(source, enabled) => void changes.toggle(source, enabled)}
                onSourceAction={onSourceAction}
                areaChoices={areaChoices}
                onSourceChanged={sourceChanged}
              />
            ))}
            <SourceGroup
              id="following-general"
              title="General outlets"
              intro="These outlets serve every area. Every story from them is judged against all your areas."
              emptyText="No general outlet yet. An outlet that serves every area, such as Hacker News, is listed here."
              sources={view.general}
              busy={changes.busy}
              notes={changes.notes}
              onToggle={(source, enabled) => void changes.toggle(source, enabled)}
              onAction={onSourceAction}
              areaChoices={areaChoices}
              onSourceChanged={sourceChanged}
            />
            <SourceGroup
              id="following-unassigned"
              title="Not yet assigned"
              intro="No area has been chosen for these yet. Until you choose, their stories are judged against all your areas, like a general outlet."
              sources={view.unassigned}
              busy={changes.busy}
              notes={changes.notes}
              onToggle={(source, enabled) => void changes.toggle(source, enabled)}
              onAction={onSourceAction}
              areaChoices={areaChoices}
              onSourceChanged={sourceChanged}
            />
            {collectors.data && <FromYou collectors={collectors.data.collectors} note={view.sent_by_you ? 'Set up' : 'Not set up'} />}
            {earlier && (
              <SectionRow id="following-earlier" title="Names and searches (the earlier way)" note={`${plural(view.earlier.watch_names, 'name', 'names')} · ${plural(view.earlier.subjects, 'search', 'searches')}`}>
                <WatchPage />
              </SectionRow>
            )}
          </SectionList>
        </>
      )}

      <AreaDialog
        key={`area-${areaDialog.key}`}
        open={areaDialog.open}
        area={areaDialog.value?.area ?? null}
        onClose={areaDialog.close}
        returnFocus={areaDialog.returnFocus}
        onPartial={areasChanged}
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
          returnFocus={removeDialog.returnFocus}
          onDone={(area) => {
            checkFocus.current = true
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
          onClose={sourceDialog.close}
          returnFocus={sourceDialog.returnFocus}
          onDone={(message) => {
            checkFocus.current = true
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
          returnFocus={addDialog.returnFocus}
          onAdded={(name, id) => {
            addDialog.close()
            following.reload()
            toast(`Added ${name}`)
            // Read the new source once and say in its row what was found (an address cannot be tested before it is added).
            if (id > 0) void changes.test({ id })
          }}
        />
      )}
    </div>
  )
}
