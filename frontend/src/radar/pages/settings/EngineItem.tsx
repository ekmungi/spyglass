// EngineItem: one engine as a bordered card of one line: its tile, its name, its state, "Can judge"
// where true, its one control, and an info icon whose tip holds the explanations. A second line appears
// only when something matters: a job relies on it and it fails, it fails after being set up, or its key
// is set outside Spyglass. A custom server also offers its removal there.
import { useState } from 'react'
import { Button, IconInfo, Tooltip } from '../../ui'
import { removeEngine, type EngineRow } from './api'
import { EngineControl } from './EngineControl'
import { aboutText, hintOf, splitLabel, type EngineUse } from './engineFacts'
import { EngineTile } from './EngineTile'
import { SaveNote } from './SaveNote'
import { useSaveState } from './useSaveState'

export interface EngineItemProps {
  engine: EngineRow
  /** The engine as the service now describes it. */
  onChange: (engine: EngineRow) => void
  /** A custom server was removed. */
  onRemoved: (id: string) => void
  /** Which jobs rely on this engine; none when left out. */
  use?: EngineUse
}

const NO_USE: EngineUse = { assistant: false, judgingFirst: false, judgingLater: false }

/** A card in one of the three groups of the AI engines tab. */
export function EngineItem({ engine, onChange, onRemoved, use = NO_USE }: EngineItemProps) {
  const save = useSaveState()
  const [confirmingRemove, setConfirmingRemove] = useState(false)
  const { name, sub } = splitLabel(engine.label)
  const hint = hintOf(engine, use)
  const about = aboutText(engine, hint !== null && !engine.available)

  const remove = () => {
    if (!confirmingRemove) {
      setConfirmingRemove(true)
      return
    }
    void save.run(async () => {
      await removeEngine(engine.id)
      onRemoved(engine.id)
    })
  }

  return (
    <li className={engine.available ? 'rst-card rst-card--on' : 'rst-card'}>
      <div className="rst-card__line">
        <EngineTile engine={engine} />
        <span className="rst-card__name">
          <span className="rst-name">{name}</span>
          {sub && <span className="rst-card__sub">{sub}</span>}
        </span>
        <span className="rst-card__badges">
          <span className={engine.available ? 'rst-badge rst-badge--ok' : 'rst-badge'}>{engine.available ? 'Available' : 'Not configured'}</span>
          {engine.can_judge === true && (
            <Tooltip label="Can also do the daily judging.">
              <span className="rst-badge rst-badge--judge">Can judge</span>
            </Tooltip>
          )}
        </span>
        <div className="rst-card__control">
          <EngineControl engine={engine} save={save} onChange={onChange} />
        </div>
        <Tooltip label={about} side="bottom">
          {/* Focusable, so the keyboard shows the tip too; screen readers read the same text as its name. */}
          <span className="rst-card__info" role="img" tabIndex={0} aria-label={`About ${name}: ${about}`}>
            <IconInfo size={16} />
          </span>
        </Tooltip>
      </div>
      {hint && <p className={hint.bad ? 'rst-card__hint rst-card__hint--bad' : 'rst-card__hint'}>{hint.text}</p>}
      {engine.custom && (
        <div className="rst-card__hint">
          <Button variant="quiet" size="sm" onClick={remove} disabled={save.status === 'saving'}>
            {confirmingRemove ? 'Click again to remove it and its key' : 'Remove this server'}
          </Button>
        </div>
      )}
      <SaveNote state={save} />
    </li>
  )
}
