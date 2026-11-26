// WhoDoesWhat: the block at the top of the AI engines tab that says which AI does what: the assistant
// with its engine and model, and the daily judging with its first choice and the "then try" list. Each
// row's Change opens the editor that the two far-apart sections of the tab used to hold.
import './whoDoesWhat.css'
import { useId, useState } from 'react'
import { IconAsk, IconJudging, Tooltip } from '../../ui'
import type { EngineRow, SettingsValues } from './api'
import { DefaultEngine } from './DefaultEngine'
import { initialEngine, initialModel } from './defaults'
import { splitLabel } from './engineFacts'
import { EngineTile } from './EngineTile'
import { JudgingProviders } from './JudgingProviders'
import { engineFor, PROVIDERS, providerName, reportsJudging, savedFirstChoice, savedThenTry } from './providers'
import { WhoRow } from './WhoRow'

export interface WhoDoesWhatProps {
  engines: readonly EngineRow[]
  savedDefault: { engine: string; model: string }
  onDefaultSaved: (value: { engine: string; model: string }) => void
  /** The editable settings, once loaded; the judging row needs them. */
  settings?: SettingsValues | null
  onSettingsSaved?: (stored: SettingsValues) => void
}

type Job = 'assistant' | 'judging'

/** The words said in a row while no engine at all is set up. */
const NONE = <span className="r-meta">None is set up yet.</span>

/** An engine's tile and its name without the words in brackets. */
function Named({ engine }: { engine: Pick<EngineRow, 'id' | 'label'> }) {
  return (
    <>
      <EngineTile engine={engine} size="sm" />
      <strong>{splitLabel(engine.label).name}</strong>
    </>
  )
}

/** The block; each row opens its own editor, one at a time. */
export function WhoDoesWhat({ engines, savedDefault, onDefaultSaved, settings, onSettingsSaved }: WhoDoesWhatProps) {
  const [editing, setEditing] = useState<Job | null>(null)
  const titleId = useId()
  const anySetUp = engines.some((engine) => engine.available)
  const toggle = (job: Job) => setEditing((current) => (current === job ? null : job))
  const assistant = engines.find((engine) => engine.id === initialEngine(engines, savedDefault.engine))
  const model = assistant?.models.find((entry) => entry.id === initialModel(assistant, savedDefault.model))

  return (
    <section className="rst-who" aria-labelledby={titleId}>
      <div className="rst-who__title">
        <h2 id={titleId}>Which AI does what</h2>
        <span className="r-meta">{anySetUp ? 'Pick from the engines that are set up below.' : 'No AI engine is set up yet. Set one up below.'}</span>
      </div>
      <WhoRow
        icon={<IconAsk size={18} />}
        what="The assistant"
        value={
          assistant ? (
            <>
              <Named engine={assistant} />
              {model && (
                <>
                  <span aria-hidden="true">·</span>
                  <span>{model.label}</span>
                </>
              )}
            </>
          ) : (
            NONE
          )
        }
        changeLabel="Change the assistant’s engine"
        canChange={!!assistant}
        open={editing === 'assistant'}
        onToggle={() => toggle('assistant')}
      >
        <DefaultEngine key={engines.map((engine) => `${engine.id}${engine.available}`).join(',')} engines={engines} saved={savedDefault} onSaved={onDefaultSaved} onClose={() => setEditing(null)} />
      </WhoRow>
      {reportsJudging(settings) && onSettingsSaved && (
        <JudgingRow engines={engines} settings={settings} anySetUp={anySetUp} open={editing === 'judging'} onToggle={() => toggle('judging')} onClose={() => setEditing(null)} onSaved={onSettingsSaved} />
      )}
    </section>
  )
}

interface JudgingRowProps {
  engines: readonly EngineRow[]
  settings: SettingsValues
  anySetUp: boolean
  open: boolean
  onToggle: () => void
  onClose: () => void
  onSaved: (stored: SettingsValues) => void
}

/** The row of the daily judging: the saved first choice, the saved "then try" list, and a warning when the first does not work. */
function JudgingRow({ engines, settings, anySetUp, open, onToggle, onClose, onSaved }: JudgingRowProps) {
  const nameOf = (id: string) => {
    const provider = PROVIDERS.find((entry) => entry.id === id)
    return provider ? splitLabel(providerName(provider, engines)).name : id
  }
  const first = PROVIDERS.find((provider) => provider.id === savedFirstChoice(settings)) ?? PROVIDERS[0]
  const engine = engineFor(first, engines)
  const then = savedThenTry(settings)
  const thenText = then.length > 0 ? then.map((id, index) => `${index + 1}. ${nameOf(id)}`).join(', ') : 'nothing else'
  const works = engine?.available === true
  const value = anySetUp ? (
    <>
      <Named engine={{ id: engine?.id ?? first.engineIds[0], label: providerName(first, engines) }} />
      <Tooltip label="If the first is out of credit, at its limit or not signed in, the next is used.">
        <span className="rst-who__then">then {thenText}</span>
      </Tooltip>
    </>
  ) : (
    NONE
  )
  return (
    <WhoRow
      icon={<IconJudging size={18} />}
      what="The daily judging"
      value={value}
      warning={anySetUp && !works ? `Not available now: ${engine?.reason ?? 'this Spyglass does not list it.'}` : null}
      changeLabel="Change the daily judging"
      canChange
      open={open}
      onToggle={onToggle}
    >
      <JudgingProviders engines={engines} settings={settings} onSaved={onSaved} onClose={onClose} />
    </WhoRow>
  )
}
