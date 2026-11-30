// Settings page: eight tabs (General, AI engines, Plugins and tools, Appearance, Bringing things in, Saved notes (was Vault and filing, Privacy and usage,
// Danger zone).
// Each tab shows its own parts: AI engines (and which AI judges), privacy, the daily brief schedule, the vault folders, filing,
// the plug-ins and connectors, the browser extension and the Send to Spyglass bookmark button, this computer (start with Windows, quit), the optional parts
// not installed, usage, the theme and the two resets. Each part saves on its own and reports success or failure beside its own button.
import './settings/settings.css'
import { Fragment, useEffect, useState, type ReactNode } from 'react'
import { Button, revealSection, SectionList, Skeleton, Tabs } from '../ui'
import { loadEngines, loadSettings, type EngineRow, type SettingsValues } from './settings/api'
import { useRoute } from '../router'
import { AppearanceSection } from './settings/AppearanceSection'
import { BRING_IN_SECTION, BringInSection } from './settings/BringInSection'
import { BriefSection } from './settings/BriefSection'
import { DangerZoneSection } from './settings/DangerZoneSection'
import { DesktopSection } from './settings/DesktopSection'
import { EnginesSection } from './settings/EnginesSection'
import { FilingSection } from './settings/FilingSection'
import { NotesSection } from './settings/NotesSection'
import { PartsSection } from './settings/PartsSection'
import { PluginsSection } from './settings/PluginsSection'
import { PrivacySection } from './settings/PrivacySection'
import { connectorOfSection, SETTINGS_TABS, sectionRowIds, tabForSection, type SettingsTabKey } from './settings/settingsTabs'
import { UsageSection } from './settings/UsageSection'
import { VaultSection } from './settings/VaultSection'
import { useAssistantDefaultSync } from './settings/useAssistantDefaultSync'
import { useLoad } from './sources/useLoad'
import { PageTitle } from '../assistant/PageAssistantButton'
import { PageChangedNote } from '../assistant/PageChangedNote'
import { usePageAgentState } from '../assistant/pageAgentStore'
import { useReloadOnAgentChange } from '../assistant/pageSignal'

interface PartProps {
  /** Whether this part's tab is the selected one. */
  on: boolean
  /**
   * True for a part with fields the reader types into before saving. Such a part keeps its state by
   * staying mounted, hidden, once its tab has been opened; the other parts leave the document.
   */
  holdsInput?: boolean
  /** Whether this part's tab has been opened at least once (nothing can have been typed before that). */
  opened: boolean
  children: ReactNode
}

/** One part of a tab: in the document while its tab is selected, and (if it holds typed input) kept hidden afterwards. */
function Part({ on, holdsInput = false, opened, children }: PartProps) {
  if (!holdsInput) return on ? <>{children}</> : null
  // The wrapper is always there for these parts, so hiding and showing never remounts (and never empties) the fields.
  return opened ? <div hidden={!on}>{children}</div> : null
}

/** The Settings page (no props). */
export default function SettingsPage() {
  const route = useRoute()
  const section = route.name === 'settings' ? route.section : undefined
  const [tab, setTab] = useState<SettingsTabKey>(() => tabForSection(section))
  const [openedTabs, setOpenedTabs] = useState<ReadonlySet<SettingsTabKey>>(() => new Set([tabForSection(section)]))
  const choose = (key: SettingsTabKey) => {
    setTab(key)
    setOpenedTabs((current) => new Set(current).add(key))
  }
  // An address that names a part (from a link on another page) opens the tab that holds it. This is
  // done while rendering, by comparing with the address seen last time, so no extra render is needed.
  const [seenSection, setSeenSection] = useState(section)
  // The assistant's "Open AI engines" asks for a tab; each request has its own token, so it works even
  // when the address already names that tab and the reader has moved to another one.
  const tabRequest = usePageAgentState().settingsTab
  const [seenRequest, setSeenRequest] = useState(tabRequest?.token ?? 0)
  if (tabRequest && tabRequest.token !== seenRequest) {
    setSeenRequest(tabRequest.token)
    choose(tabRequest.tab as SettingsTabKey)
  }
  if (section !== seenSection) {
    setSeenSection(section)
    if (section) choose(tabForSection(section))
  }
  // The row that holds the named part is opened and scrolled to, whether the reader had folded it or not.
  useEffect(() => {
    revealSection(...sectionRowIds(section))
  }, [section])

  const engines = useLoad<EngineRow[]>((signal) => loadEngines(signal))
  const settings = useLoad<SettingsValues>(() => loadSettings())
  const values = settings.data
  // The settings assistant changes settings from the panel beside the page. The data loads again; the parts
  // start from what is stored, so they are built again once it arrived, unless the reader has typed into
  // one of them (then the typing is kept and a quiet line says the page changed).
  const [typed, setTyped] = useState(false)
  const [rebuilt, setRebuilt] = useState(0)
  // True from the assistant's change until the two loads that change started (the settings and the
  // engines list) have both finished, whichever answers first and whether or not the data differs.
  const [waiting, setWaiting] = useState(false)
  const agentChange = useReloadOnAgentChange(
    'settings',
    () => {
      if (!typed) setWaiting(true)
      settings.reload()
      engines.reload()
    },
    typed,
  )
  // Both loads are done: build the parts again from what is stored now (state set while rendering, as
  // React recommends for a value derived from other state).
  if (waiting && !settings.loading && !engines.loading) {
    setWaiting(false)
    setRebuilt((count) => count + 1)
  }
  const saved = {
    engine: String(values?.assist_default_engine ?? ''),
    model: String(values?.assist_default_model ?? ''),
  }

  const merge = (stored: SettingsValues) => settings.replace({ ...(values ?? {}), ...stored })
  // A choice of the assistant's engine saved in the chat shows here at once.
  useAssistantDefaultSync(values, merge)
  /** Props for the parts of one tab. */
  const at = (key: SettingsTabKey) => ({ on: tab === key, opened: openedTabs.has(key) })

  // The brief, vault and filing parts are made of the stored settings, so their tabs show how loading is
  // going. The AI engines tab needs them too (the default engine, the choice of which AI judges), but it
  // has its own loading view for the engines, so it shows only the error.
  const settingsLoading = settings.loading && !values && (
    <div aria-busy="true" aria-label="Loading your settings" className="rst-skeleton">
      <Skeleton lines={4} />
    </div>
  )
  const settingsError = settings.error && (
    <div className="rst-error" role="alert">
      <p className="r-error-text">{settings.error}</p>
      <Button onClick={settings.reload}>Try again</Button>
    </div>
  )

  return (
    <div className="r-page r-page--wide rst-page">
      <PageTitle page="settings">Settings</PageTitle>
      <p className="r-page-meta">Which AI answers your questions, when the brief is made, and where saved notes go.</p>

      <Tabs tabs={SETTINGS_TABS} value={tab} onChange={(key) => choose(key as SettingsTabKey)} label="Settings" />

      <PageChangedNote show={agentChange.changed} text="The assistant changed these settings. A form you started editing keeps your text; open Settings again to see its new values." />

      <div
        role="tabpanel"
        className="rst-tabpanel"
        aria-label={SETTINGS_TABS.find((entry) => entry.key === tab)?.label}
        onInput={() => setTyped(true)}
        onChange={() => setTyped(true)}
      >
        <Fragment key={rebuilt}>
          {tab === 'general' && settingsLoading}
          {(tab === 'general' || tab === 'engines') && settingsError}

          {/* Each tab's rows are one list, so a tab's open-all icon changes only that tab. The General tab's
              rows are three parts, one of which stays in the page hidden, so its list is told when it is out of sight. */}
          <SectionList hidden={tab !== 'general'}>
            <Part {...at('general')} holdsInput>
              {values && <BriefSection settings={values} onSaved={merge} />}
            </Part>
            <Part {...at('general')}>
              <DesktopSection />
            </Part>
            <Part {...at('general')}>
              <PartsSection />
            </Part>
          </SectionList>

          <Part {...at('engines')} holdsInput>
            <EnginesSection
              engines={engines.data}
              loading={engines.loading}
              error={engines.error}
              onRetry={engines.reload}
              onEngines={engines.replace}
              savedDefault={saved}
              onDefaultSaved={(value) => merge({ assist_default_engine: value.engine, assist_default_model: value.model })}
              settings={values}
              onSettingsSaved={merge}
            />
            {/* The engines are not rows; the icon sits above the two rows below them. */}
            {values && (
              <SectionList>
                <VaultSection settings={values} onSaved={merge} />
                <FilingSection settings={values} onSaved={merge} />
              </SectionList>
            )}
          </Part>

          <Part {...at('plugins')} holdsInput>
            <SectionList>
              <PluginsSection focus={connectorOfSection(section)} />
            </SectionList>
          </Part>

          <Part {...at('appearance')}>
            <SectionList>
              <AppearanceSection />
            </SectionList>
          </Part>

          <Part {...at('bring-in')}>
            <SectionList>
              <BringInSection focus={route.name === 'settings' && route.section === BRING_IN_SECTION} />
            </SectionList>
          </Part>

          <Part {...at('vault')} holdsInput>
            <SectionList>
              <NotesSection />
            </SectionList>
          </Part>

          <Part {...at('privacy')}>
            <SectionList>
              <PrivacySection />
              <UsageSection />
            </SectionList>
          </Part>
        </Fragment>

        {/* Outside the keyed fragment above, so that loading the settings again after a reset keeps this part's result on screen. */}
        <Part {...at('danger')} holdsInput>
          <DangerZoneSection
            onDone={() => {
              // What the page shows is out of date after a reset: load it again and build the parts anew.
              setWaiting(true)
              settings.reload()
              engines.reload()
            }}
          />
        </Part>
      </div>
    </div>
  )
}
