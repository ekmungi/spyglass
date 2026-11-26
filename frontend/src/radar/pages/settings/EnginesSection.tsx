// EnginesSection: the "AI engines" group: the default engine and model, then one row per engine.
import { useState } from 'react'
import { useStayListed } from '../../hooks/useStayListed'
import { Button, SectionHeading, Skeleton } from '../../ui'
import type { EngineRow, SettingsValues } from './api'
import { CustomServer } from './CustomServer'
import { DefaultEngine } from './DefaultEngine'
import { EngineItem } from './EngineItem'
import { JudgingProviders } from './JudgingProviders'
import { NotSetUpFold } from './NotSetUpFold'

/** Where an engine row sits: above the "Not set up" fold row, or under it. */
type Place = 'above' | 'under'

export interface EnginesSectionProps {
  engines: readonly EngineRow[] | null
  loading: boolean
  error: string | null
  onRetry: () => void
  /** Replace the list (after a change to one engine, an add or a removal). */
  onEngines: (engines: EngineRow[]) => void
  savedDefault: { engine: string; model: string }
  onDefaultSaved: (value: { engine: string; model: string }) => void
  /** The editable settings, once loaded; the judging block needs them. */
  settings?: SettingsValues | null
  onSettingsSaved?: (stored: SettingsValues) => void
}

/**
 * The engines that are not set up, when the list can fold them away: the ones to hide. A custom server
 * counts as set up whatever its status, because the reader added it on purpose and it would otherwise
 * disappear from the list the moment it was added. With none set up, or all set up, there is nothing to
 * fold away: no row is hidden and no button shows.
 */
function foldable(engines: readonly EngineRow[]): ReadonlySet<string> {
  const off = engines.filter((engine) => !engine.available && !engine.custom)
  return off.length > 0 && off.length < engines.length ? new Set(off.map((engine) => engine.id)) : new Set()
}

/**
 * Lists the engines that are set up (every engine on request); each row saves on its own. An engine the
 * reader changed during this visit stays listed even when the change leaves it not set up (switched off,
 * key removed), so its note and the focus stay in view until the reader folds or unfolds the list.
 */
export function EnginesSection({ engines, loading, error, onRetry, onEngines, savedDefault, onDefaultSaved, settings, onSettingsSaved }: EnginesSectionProps) {
  const [showAll, setShowAll] = useState(false)
  // A row the reader changed keeps the place it had then: above the fold row or under it.
  const changed = useStayListed<string, Place>()
  const folded = engines ? foldable(engines) : null
  const placeOf = (id: string): Place => changed.pinned.get(id) ?? (folded?.has(id) ? 'under' : 'above')
  const underCount = engines ? engines.filter((engine) => placeOf(engine.id) === 'under').length : 0
  const keptOpen = engines ? engines.some((engine) => placeOf(engine.id) === 'under' && changed.pinned.has(engine.id)) : false
  /** One engine row; the rows under the fold row stay mounted while folded, so a key typed into one is not lost. */
  const item = (engine: EngineRow, all: readonly EngineRow[]) => (
    <EngineItem
      key={engine.id}
      engine={engine}
      hidden={placeOf(engine.id) === 'under' && !showAll && !changed.pinned.has(engine.id)}
      onChange={(updated) => {
        changed.pin(engine.id, placeOf(engine.id))
        onEngines(all.map((entry) => (entry.id === updated.id ? { ...entry, ...updated } : entry)))
      }}
      onRemoved={(id) => onEngines(all.filter((entry) => entry.id !== id))}
    />
  )
  return (
    <section aria-labelledby="settings-engines" className="rst-section">
      <SectionHeading id="settings-engines" note="Used by the assistant in the reader">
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
      {engines && folded && (
        <>
          <DefaultEngine key={engines.map((engine) => `${engine.id}${engine.available}`).join(',')} engines={engines} saved={savedDefault} onSaved={onDefaultSaved} />
          <ul className={underCount > 0 ? 'r-rows rst-engines rst-engines--above' : 'r-rows rst-engines'}>
            {engines.filter((engine) => placeOf(engine.id) === 'above').map((engine) => item(engine, engines))}
          </ul>
          {/* The row stays while any engine is under it, even when the reader changed every one of them. */}
          {underCount > 0 && (
            <>
              <NotSetUpFold
                open={showAll}
                count={underCount}
                controls="settings-engines-not-set-up"
                onToggle={() => {
                  setShowAll((current) => !current)
                  changed.release()
                }}
              />
              {/* Folded, the list is out of sight unless the reader changed a row in it; its rows stay mounted. */}
              <ul id="settings-engines-not-set-up" className="r-rows rst-engines" hidden={!showAll && !keptOpen}>
                {engines.filter((engine) => placeOf(engine.id) === 'under').map((engine) => item(engine, engines))}
              </ul>
            </>
          )}
          <CustomServer existingIds={engines.map((engine) => engine.id)} onAdded={(added) => onEngines([...engines, added])} />
          {/* Shown only when this copy of the service reports the setting (an older one does not). */}
          {settings && 'radar_llm_provider' in settings && onSettingsSaved && (
            <JudgingProviders engines={engines} settings={settings} onSaved={onSettingsSaved} />
          )}
        </>
      )}
    </section>
  )
}
