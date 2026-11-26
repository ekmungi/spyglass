// EngineMenu: the control in an assistant's chat that shows which AI engine and model answer, and opens a
// menu to change them. It shows only what it is given and reports a choice; where the choice is kept (the
// saved setting "The assistant", or a pick this browser remembers) is up to the panel that uses it.
import './assistant.css'
import '../pages/settings/engines.css'
import type { MouseEvent } from 'react'
import type { Engine } from '../api/types'
import { initialModel } from '../pages/settings/defaults'
import { splitLabel } from '../pages/settings/engineFacts'
import { EngineTile } from '../pages/settings/EngineTile'
import { Button, IconExpand, Menu, type MenuItem } from '../ui'

export interface EnginePick {
  engine: string
  model: string
}

export interface EngineMenuProps {
  engines: readonly Engine[]
  /** The engine and model in use; null when no engine is set up. */
  choice: EnginePick | null
  /** Called with the engine and model the reader picked. */
  onChoose: (choice: EnginePick) => void
  /** Called when the reader asks to set up another engine, or the first one. */
  onSetUp: () => void
  /** True while an answer is being written: the control cannot be opened. */
  disabled?: boolean
  /** True while a choice is being saved: the entries take no second choice. */
  busy?: boolean
  /** Called each time the menu opens, so the panel can ask for a fresh list of engines. */
  onOpen?: () => void
  /** One quiet sentence at the end of the menu, for a panel whose choice is a shared setting. */
  footnote?: string
}

/** The menu's rows: the engines that are set up, the models of the chosen one, the way to set up more, and the footnote. */
function rowsOf(props: EngineMenuProps, usable: readonly Engine[], current: Engine | undefined): MenuItem[] {
  const { choice, onChoose, onSetUp, busy, footnote } = props
  const rows: MenuItem[] = [{ id: 'engines', label: 'AI engine', kind: 'heading', onSelect: () => undefined }]
  for (const engine of usable) {
    rows.push({
      id: `engine:${engine.id}`,
      label: splitLabel(engine.label).name,
      kind: 'radio',
      icon: <EngineTile engine={engine} size="sm" />,
      checked: engine.id === choice?.engine,
      keepOpen: true,
      disabled: busy,
      // The engine in use is not saved again; another one starts on its own default model.
      onSelect: () => {
        if (engine.id !== choice?.engine) onChoose({ engine: engine.id, model: initialModel(engine, '') })
      },
    })
  }
  if (current && current.models.length > 0) {
    rows.push({ id: 'models', label: 'Model', kind: 'heading', onSelect: () => undefined })
    for (const model of current.models) {
      rows.push({
        id: `model:${model.id}`,
        label: model.label,
        kind: 'radio',
        checked: model.id === choice?.model,
        disabled: busy,
        onSelect: () => {
          if (model.id !== choice?.model) onChoose({ engine: current.id, model: model.id })
        },
      })
    }
  }
  rows.push({ id: 'set-up', label: 'Set up another engine', onSelect: onSetUp })
  if (footnote) rows.push({ id: 'footnote', label: footnote, kind: 'note', onSelect: () => undefined })
  return rows
}

/** The control and its menu; with no engine set up it says so and offers the way to Settings instead. */
export function EngineMenu(props: EngineMenuProps) {
  const { engines, choice, onSetUp, disabled = false, onOpen } = props
  const usable = engines.filter((engine) => engine.available)
  const current = usable.find((engine) => engine.id === choice?.engine)
  if (!choice || !current) {
    return (
      <p className="r-engine-menu r-engine-menu--none">
        <span>No AI engine is set up.</span>
        <Button variant="quiet" size="sm" onClick={onSetUp}>
          Set one up
        </Button>
      </p>
    )
  }
  const model = current.models.find((entry) => entry.id === choice.model)
  const text = [splitLabel(current.label).name, model?.label ?? (choice.model || null)].filter(Boolean).join(' · ')
  return (
    // The key closes an open menu when the control becomes disabled (an answer starts to be written).
    <Menu
      key={disabled ? 'disabled' : 'enabled'}
      label="AI engine and model"
      align="start"
      items={rowsOf(props, usable, current)}
      trigger={
        <button
          type="button"
          className="r-engine-menu__trigger"
          aria-label={`AI engine: ${text}`}
          disabled={disabled}
          onClick={(event: MouseEvent<HTMLButtonElement>) => {
            // The menu is about to open when the control still says it is closed.
            if (event.currentTarget.getAttribute('aria-expanded') === 'false') onOpen?.()
          }}
        >
          <EngineTile engine={current} size="sm" />
          <span className="r-engine-menu__text">{text}</span>
          <IconExpand size={14} />
        </button>
      }
    />
  )
}
