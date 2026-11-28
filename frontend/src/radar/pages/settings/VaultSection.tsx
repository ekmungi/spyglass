// VaultSection: the folder in which Claude Code is opened to file the queue, on the AI engines tab.
// Spyglass itself writes nothing into this folder; its own notes go to the folder for saved notes.
import { useId, useState, type FormEvent } from 'react'
import { pickFolder } from '../../api/client'
import { errorMessage } from '../../api/errors'
import { useFilingConfigured } from '../../state/filingConfigured'
import { Button, SectionRow } from '../../ui'
import { patchSettings, type SettingsValues } from './api'
import { SaveNote } from './SaveNote'
import { validateVault, type VaultValues } from './validateSettings'
import { useSaveState } from './useSaveState'

export interface VaultSectionProps {
  settings: SettingsValues
  onSaved: (stored: SettingsValues) => void
}

/** The "Claude Code folder" group; saves on its own. */
export function VaultSection({ settings, onSaved }: VaultSectionProps) {
  // The sentences about the filing queue are shown only where filing is set up.
  const filingOn = useFilingConfigured()
  const [values, setValues] = useState<VaultValues>({ vault: String(settings.vault_path ?? '') })
  const [showErrors, setShowErrors] = useState(false)
  const [browseError, setBrowseError] = useState<string | null>(null)
  const save = useSaveState()
  const vaultId = useId()
  const errors = validateVault(values)
  const shown = showErrors ? errors : {}
  const unsaved = values.vault.trim() !== String(settings.vault_path ?? '')

  const edit = (patch: Partial<VaultValues>) => {
    setValues((current) => ({ ...current, ...patch }))
    setBrowseError(null)
    save.reset()
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setShowErrors(true)
    if (Object.keys(errors).length > 0) return
    void save.run(async () => {
      onSaved(await patchSettings({ vault_path: values.vault.trim() }))
    })
  }

  /** Put the folder the reader chose in the window into the box; Save then stores it. */
  const browse = async () => {
    try {
      const { path } = await pickFolder('claude')
      if (path) edit({ vault: path })
    } catch (cause) {
      setBrowseError(errorMessage(cause))
    }
  }

  return (
    <SectionRow id="settings-vault" title="Claude Code folder" note="Where Claude Code is opened" keepOpen={unsaved}>
      <p className="r-meta">
        Spyglass itself writes nothing into this folder.
        {filingOn && ' File in vault adds an item to a queue. File now opens one Claude Code session in this folder, where your own skills file the items after your yes.'}
      </p>
      <form onSubmit={submit} noValidate>
        <div className="r-field">
          <label htmlFor={vaultId}>Folder in which Claude Code is opened</label>
          <div className="rst-inline-field">
            <input
              id={vaultId}
              className="r-input rst-path"
              value={values.vault}
              placeholder="The folder your notes live in"
              spellCheck={false}
              autoComplete="off"
              aria-invalid={shown.vault ? true : undefined}
              onChange={(event) => edit({ vault: event.target.value })}
            />
            <Button size="sm" onClick={() => void browse()}>
              Browse
            </Button>
          </div>
          {shown.vault && <span className="r-error-text">{shown.vault}</span>}
          {browseError && <span className="r-error-text">{browseError}</span>}
        </div>
        <div className="rst-actions">
          <Button type="submit" variant="secondary" disabled={save.status === 'saving'}>
            Save folder
          </Button>
          <SaveNote state={save} />
        </div>
      </form>
    </SectionRow>
  )
}
