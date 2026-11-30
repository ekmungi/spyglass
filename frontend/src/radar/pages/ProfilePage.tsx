// Profile page: the description of the reader that Spyglass judges every item against. Editable
// statement, projects and avoid list; a read-only block of what Spyglass has learned. The areas of interest
// and their details are not edited here: they live on the Following page, and go back with the profile as loaded.
// The parts are tabs; every part stays mounted (the unselected ones are hidden) so an edit made on one
// tab is still there on the next and one Save bar covers them all, the project lines included.
import './profile/profile.css'
import { useEffect, useId, useState, type ReactNode } from 'react'
import { ApiError, errorMessage } from '../api/errors'
import type { Profile } from '../api/types'
import { PROFILE_USE_TOPIC } from '../help/topics'
import { navigate } from '../router'
import { Button, IconButton, IconHelp, SectionList, SectionRow, Skeleton, Tabs, type TabItem } from '../ui'
import { loadProfile, saveProfile, type ProfileReply } from './profile/api'
import { AvoidEditor } from './profile/AvoidEditor'
import { mergeEdits } from './profile/mergeEdits'
import { forgetDraft, recallDraft, rememberDraft } from './profile/draftMemory'
import { LearnedBlock } from './profile/LearnedBlock'
import { profileGap } from './profile/profileGap'
import { firstTabWithProblem, PROFILE_TABS, type ProfileTabKey } from './profile/profileTabs'
import { ProjectsSection } from './profile/ProjectsSection'
import { useProjectsDraft } from './profile/useProjectsDraft'
import { cleanProfile, countErrors, LIMITS, sameProfile, validateProfile } from './profile/validate'
import { useLoad } from './sources/useLoad'
import { PageTitle } from '../assistant/PageAssistantButton'
import { PageChangedNote } from '../assistant/PageChangedNote'
import { useReloadOnAgentChange } from '../assistant/pageSignal'

/** What the Save bar says after a save: a confirmation, or which part was not saved and why. */
type SaveOutcome = { ok: boolean; message: string }

/** What the bar says when the service refused a save because the profile was changed elsewhere in the meantime. */
const STALE_SENTENCE =
  'Your profile was changed elsewhere, so it was not saved. Spyglass read the stored profile again and kept what you typed. Press Save profile to save it.'

/** The bar's sentences after a save in which a part failed: each part that was sent, saved or not (with why). */
function describeFailure(parts: { label: string; error: string | null }[]): string {
  return parts
    .map((part) => (part.error === null ? `${part.label} saved.` : part.error === STALE_SENTENCE ? part.error : `${part.label} not saved. ${part.error}`))
    .join(' ')
}

/**
 * One tab's content. It stays in the page when it is not selected, only hidden, so its state is kept. Its
 * sections are one list: each tab holds one section today, so no open-all icon shows until a tab has two.
 */
function Panel({ shown, children }: { shown: boolean; children: ReactNode }) {
  return (
    <div role="tabpanel" className="rpr-panel" hidden={!shown}>
      <SectionList>{children}</SectionList>
    </div>
  )
}

/** The Profile page (no props). */
export default function ProfilePage() {
  const load = useLoad<ProfileReply>((signal) => loadProfile(signal))
  const saved = load.data?.profile ?? null
  // `edits` is null until the reader changes something; a draft left behind earlier is picked up.
  const [edits, setEdits] = useState<Profile | null>(null)
  // The stored profile the edits were started on. When the stored profile changes under the reader (an
  // assistant's change, or a save the service refused as stale), the edits are laid on top of the new one.
  const [base, setBase] = useState<Profile | null>(null)
  if (saved && edits && base && saved.version !== base.version) {
    const merged = mergeEdits(base, edits, saved)
    const unchanged = sameProfile(merged, saved)
    if (unchanged) forgetDraft()
    else rememberDraft(saved.version, merged)
    setBase(saved)
    setEdits(unchanged ? null : merged)
  }
  const recalled = saved ? recallDraft(saved.version) : null
  const current = edits ?? recalled ?? saved
  const dirty = current !== null && saved !== null && !sameProfile(current, saved)
  // The projects are loaded and saved through their own call, but the same Save bar covers them.
  const projects = useProjectsDraft()
  const changed = dirty || projects.dirty
  const [showErrors, setShowErrors] = useState(false)
  const [saving, setSaving] = useState(false)
  const [outcome, setOutcome] = useState<SaveOutcome | null>(null)
  // True after a save the service refused because the profile was changed elsewhere in the meantime.
  const [stale, setStale] = useState(false)
  const statementId = useId()
  const [tab, setTab] = useState<ProfileTabKey>('about')
  // The profile assistant changes this page from the panel beside it: load the data again, and keep the reader's edits.
  const agentChange = useReloadOnAgentChange('profile', load.reload, changed)

  useEffect(() => {
    if (!changed) return
    // The browser's own "leave this page?" prompt, for closing the tab or reloading with unsaved edits.
    const guard = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', guard)
    return () => window.removeEventListener('beforeunload', guard)
  }, [changed])

  if (load.error && !load.data) {
    return (
      <div className="r-page r-page--wide">
        <PageTitle page="profile">Profile</PageTitle>
        <div className="rpr-error" role="alert">
          <p className="r-error-text">{load.error}</p>
          <Button onClick={load.reload}>Try again</Button>
        </div>
      </div>
    )
  }
  if (!current || !saved) {
    return (
      <div className="r-page r-page--wide">
        <PageTitle page="profile">Profile</PageTitle>
        <div aria-busy="true" aria-label="Loading your profile" className="rpr-skeleton">
          <Skeleton lines={4} />
          <Skeleton width="30%" height={14} />
          <Skeleton lines={5} />
        </div>
      </div>
    )
  }

  // A part with unsaved edits keeps its row open, so the edit is never out of sight.
  const changedPart = {
    statement: current.statement !== saved.statement,
    avoid: JSON.stringify(current.avoid) !== JSON.stringify(saved.avoid),
  }

  const gap = profileGap(current)
  const errors = validateProfile(current)
  const problems = countErrors(errors)
  const shown = showErrors ? errors : { avoid: {}, lists: [] }

  // The projects count is read from the saved rows: it says what the assistant sees now.
  const counts: Partial<Record<ProfileTabKey, string>> = {
    ...(projects.count !== null && { projects: String(projects.count) }),
  }
  const tabs: TabItem[] = PROFILE_TABS.map(({ key, label }) => ({ key, label, count: counts[key] }))

  /** Apply one edit to the current draft and remember it for later. */
  const change = (update: (profile: Profile) => Profile) => {
    const next = update(current)
    if (edits === null) setBase(saved)
    setEdits(next)
    setOutcome(null)
    if (sameProfile(next, saved)) forgetDraft()
    else rememberDraft(saved.version, next)
  }

  const editProjects: typeof projects.edit = (update) => {
    projects.edit(update)
    setOutcome(null)
  }

  const discard = () => {
    forgetDraft()
    setBase(saved)
    setEdits(saved)
    projects.discard()
    setShowErrors(false)
    setOutcome(null)
  }

  /** Save the profile, when it changed. Returns the error message, or null when it was saved. */
  const saveProfilePart = async (): Promise<string | null> => {
    try {
      // The profile sent back carries the version it was loaded with; the service refuses it when another writer saved since.
      const reply = await saveProfile(cleanProfile(current))
      forgetDraft()
      load.replace(reply)
      setEdits(null)
      setBase(null)
      setShowErrors(false)
      setStale(false)
      return null
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) {
        // The stored profile is read again and the reader's edits are laid on top of it; Save then works.
        // The button that drops the edits on purpose stays until the reader saves or chooses it.
        setStale(true)
        load.reload()
        return STALE_SENTENCE
      }
      setStale(false)
      return errorMessage(cause)
    }
  }

  /** The reader chose to reload and drop their edits: the stored profile is read again and shown as it is. */
  const reloadStale = () => {
    forgetDraft()
    setEdits(null)
    setBase(null)
    setStale(false)
    setShowErrors(false)
    setOutcome(null)
    load.reload()
  }

  /** Save the projects, when they changed. Returns the error message, or null when they were saved. */
  const saveProjectsPart = async (): Promise<string | null> => {
    try {
      await projects.save()
      return null
    } catch (cause) {
      return errorMessage(cause)
    }
  }

  // Each part that changed is saved through its own call; a part that fails stays changed and is named.
  const save = async () => {
    if (dirty) {
      setShowErrors(true)
      if (problems > 0) {
        // The problem may sit on a tab that is hidden; open the first one that has one.
        const where = firstTabWithProblem(errors)
        if (where) setTab(where)
        return
      }
    }
    setSaving(true)
    setOutcome(null)
    const parts = [
      ...(dirty ? [{ label: 'Your profile was', error: await saveProfilePart() }] : []),
      ...(projects.dirty ? [{ label: 'Your projects were', error: await saveProjectsPart() }] : []),
    ]
    setSaving(false)
    if (parts.some((part) => part.error !== null)) {
      setOutcome({ ok: false, message: describeFailure(parts) })
    } else if (dirty) {
      setOutcome({ ok: true, message: 'Saved. Changes apply to items collected from now on.' })
    } else {
      setOutcome({ ok: true, message: 'Saved. The assistant may now mention the projects on your list.' })
    }
  }

  return (
    <div className="r-page r-page--wide">
      <PageTitle page="profile">Profile</PageTitle>
      <p className="r-page-meta">
        Spyglass judges every item it collects against this profile. The more exactly it describes you and what you want left out, the
        better your daily brief. Your areas of interest are on the Following page.
      </p>

      {gap && (
        <div className="rpr-gap">
          <p className="r-meta" role="status">
            {gap}
          </p>
          {current.sections.length === 0 && (
            <Button variant="secondary" size="sm" onClick={() => navigate({ name: 'following' })}>
              Open Following
            </Button>
          )}
        </div>
      )}

      <PageChangedNote show={agentChange.changed} />

      {recalled !== null && edits === null && dirty && (
        <p className="r-meta rpr-restored" role="status">
          Your unsaved edits from earlier are back. Save them or discard them below.
        </p>
      )}

      <Tabs label="Profile" tabs={tabs} value={tab} onChange={(key) => setTab(key as ProfileTabKey)} />

      <Panel shown={tab === 'about'}>
        <SectionRow id="profile-statement" title="About you" defaultOpen keepOpen={changedPart.statement}>
          <div className="r-field">
            <label htmlFor={statementId}>Who you are and what you need to know</label>
            <textarea
              id={statementId}
              className="r-textarea"
              rows={5}
              placeholder="Empty. The assistant drafts this from what you tell it, or you write it yourself."
              value={current.statement}
              aria-invalid={shown.statement ? true : undefined}
              aria-describedby={shown.statement ? `${statementId}-error` : undefined}
              onChange={(event) => change((profile) => ({ ...profile, statement: event.target.value }))}
            />
            <span className="r-meta rpr-count">
              {current.statement.length} of {LIMITS.statement} characters
              <IconButton size="sm" label="Where this text is used" icon={<IconHelp size={16} />} onClick={() => navigate({ name: 'help', task: PROFILE_USE_TOPIC })} />
            </span>
            {shown.statement && (
              <span id={`${statementId}-error`} className="r-error-text">
                {shown.statement}
              </span>
            )}
          </div>
        </SectionRow>
      </Panel>

      <Panel shown={tab === 'projects'}>
        <ProjectsSection projects={{ ...projects, edit: editProjects }} />
      </Panel>

      <Panel shown={tab === 'avoid'}>
        <SectionRow id="profile-avoid" title="Leave out" note="Never in your brief" defaultOpen keepOpen={changedPart.avoid}>
          <AvoidEditor
            items={current.avoid}
            errors={shown.avoid}
            onChange={(index, value) => change((profile) => ({ ...profile, avoid: profile.avoid.map((entry, i) => (i === index ? value : entry)) }))}
            onRemove={(index) => change((profile) => ({ ...profile, avoid: profile.avoid.filter((_, i) => i !== index) }))}
            onAdd={(value) => change((profile) => ({ ...profile, avoid: [...profile.avoid, value] }))}
          />
        </SectionRow>
      </Panel>

      <Panel shown={tab === 'learned'}>
        <LearnedBlock examples={load.data?.examples ?? { liked: [], disliked: [] }} />
      </Panel>

      <div className="rpr-savebar">
        <div className="rpr-savebar__text" role="status" aria-live="polite">
          {showErrors && problems > 0 ? (
            <span className="r-error-text">
              {problems === 1 ? 'One thing needs fixing before you can save.' : `${problems} things need fixing before you can save.`}
              {shown.lists.length > 0 && ` ${shown.lists.join(' ')}`}
            </span>
          ) : outcome ? (
            <span className={outcome.ok ? 'rpr-saved' : 'r-error-text'}>{outcome.message}</span>
          ) : dirty ? (
            <span className="r-meta">You have unsaved changes. They apply to items collected after you save.</span>
          ) : projects.dirty ? (
            <span className="r-meta">You have unsaved changes to your projects.</span>
          ) : (
            <span className="r-meta">Changes apply to newly collected items; items already collected keep their earlier judgement.</span>
          )}
        </div>
        {stale && (
          <Button variant="secondary" disabled={saving} onClick={reloadStale}>
            Discard and reload
          </Button>
        )}
        <Button variant="quiet" disabled={!changed || saving} onClick={discard}>
          Discard changes
        </Button>
        <Button variant="primary" disabled={!changed || saving} onClick={() => void save()}>
          {saving ? 'Saving…' : 'Save profile'}
        </Button>
      </div>
    </div>
  )
}
