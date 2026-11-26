// EnginesSection: the AI engines tab: the block "Which AI does what" at the top, then the engines in
// three named groups, one bordered card of one line per engine, the set-up engines first in each group.
// Every engine is always listed; the last card of the Local Servers group adds a custom server.
import './engines.css'
import { useStayListed } from '../../hooks/useStayListed'
import { Button, SectionHeading, Skeleton } from '../../ui'
import type { EngineRow, SettingsValues } from './api'
import { CustomServer } from './CustomServer'
import { ENGINE_GROUPS, enginesInGroup, type EngineGroup, type EngineUse } from './engineFacts'
import { EngineItem } from './EngineItem'
import { judgingPlaceOf } from './providers'
import { WhoDoesWhat } from './WhoDoesWhat'

export interface EnginesSectionProps {
  engines: readonly EngineRow[] | null
  loading: boolean
  error: string | null
  onRetry: () => void
  /** Replace the list (after a change to one engine, an add or a removal). */
  onEngines: (engines: EngineRow[]) => void
  savedDefault: { engine: string; model: string }
  onDefaultSaved: (value: { engine: string; model: string }) => void
  /** The editable settings, once loaded; the judging row of the block needs them. */
  settings?: SettingsValues | null
  onSettingsSaved?: (stored: SettingsValues) => void
}

/** "2 of 9 set up": how many of the engines given work now. */
const setUpCount = (engines: readonly EngineRow[]) => `${engines.filter((engine) => engine.available).length} of ${engines.length} set up`

/**
 * The tab's content; each card saves on its own. An engine the reader changed during this visit keeps
 * the place it had in its group when first changed (set up or not), so a card does not jump away from
 * under the reader's hand and focus when, for example, it is switched off.
 */
export function EnginesSection({ engines, loading, error, onRetry, onEngines, savedDefault, onDefaultSaved, settings, onSettingsSaved }: EnginesSectionProps) {
  const changed = useStayListed<string, boolean>()
  const counted = (engine: EngineRow) => changed.pinned.get(engine.id) ?? engine.available
  /** Which jobs rely on an engine, for the card's second line. */
  const jobsOf = (engine: EngineRow): EngineUse => {
    const place = judgingPlaceOf(settings, engine.id)
    return { assistant: savedDefault.engine === engine.id, judgingFirst: place.first, judgingLater: place.later }
  }
  /** One named group with its cards; the Local Servers group ends with the card that adds a custom server. */
  const group = (all: readonly EngineRow[], { key, title }: EngineGroup) => {
    const members = enginesInGroup(all, key, counted)
    if (members.length === 0 && key !== 'local') return null
    return (
      <div key={key} className="rst-group">
        <div className="rst-group__head">
          <h3>{title}</h3>
          <span className="r-meta">{setUpCount(members)}</span>
        </div>
        <ul className="rst-cards">
          {members.map((engine) => (
            <EngineItem
              key={engine.id}
              engine={engine}
              use={jobsOf(engine)}
              onChange={(updated) => {
                changed.pin(engine.id, counted(engine))
                onEngines(all.map((entry) => (entry.id === updated.id ? { ...entry, ...updated } : entry)))
              }}
              onRemoved={(id) => onEngines(all.filter((entry) => entry.id !== id))}
            />
          ))}
          {key === 'local' && <CustomServer existingIds={all.map((engine) => engine.id)} onAdded={(added) => onEngines([...all, added])} />}
        </ul>
      </div>
    )
  }
  return (
    <section aria-labelledby="settings-engines" className="rst-section">
      {engines && <WhoDoesWhat engines={engines} savedDefault={savedDefault} onDefaultSaved={onDefaultSaved} settings={settings} onSettingsSaved={onSettingsSaved} />}
      <SectionHeading id="settings-engines" note={engines ? setUpCount(engines) : undefined}>
        AI engines
      </SectionHeading>
      {loading && !engines && (
        <div aria-busy="true" aria-label="Loading the AI engines">
          <Skeleton lines={4} />
        </div>
      )}
      {error && (
        <div className="rst-error" role="alert">
          <p className="r-error-text">{error}</p>
          <Button onClick={onRetry}>Try again</Button>
        </div>
      )}
      {engines && ENGINE_GROUPS.map((entry) => group(engines, entry))}
    </section>
  )
}
