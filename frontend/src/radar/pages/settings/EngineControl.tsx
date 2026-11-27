// EngineControl: the one control on an engine's card line: the key field with its save button, the
// switch of a program with the box for its path, or the address field with its save button. A pasted key is sent once and is
// never shown again; the card's note says how each change went.
import { useId, useState, type FormEvent } from 'react'
import { Button } from '../../ui'
import { Switch } from '../sources/Switch'
import { configureEngine, type EngineRow } from './api'
import { controlOf, programMissing } from './engineFacts'
import { ProgramPath } from './ProgramPath'
import type { SaveState } from './useSaveState'

export interface EngineControlProps {
  engine: EngineRow
  /** The card's save state: its note shows the outcome of the last change. */
  save: SaveState
  /** The engine as the service now describes it. */
  onChange: (engine: EngineRow) => void
}

/** A valid server address starts with http:// or https:// and has no spaces. */
const ADDRESS = /^https?:\/\/\S+$/

/** The key field, a stored key with Replace and Remove, a key set outside Spyglass, a switch, or an address field. */
export function EngineControl({ engine, save, onChange }: EngineControlProps) {
  const keyId = useId()
  const urlId = useId()
  const [key, setKey] = useState('')
  const [replacing, setReplacing] = useState(false)
  const [url, setUrl] = useState(engine.base_url ?? '')
  const control = controlOf(engine)
  const busy = save.status === 'saving'

  const storeKey = async (event?: FormEvent) => {
    event?.preventDefault()
    const secret = key.trim()
    if (!secret) return
    const ok = await save.run(async () => {
      const updated = await configureEngine(engine.id, { api_key: secret })
      onChange({ ...updated, has_key: true })
      return 'Saved to this computer’s key store.'
    })
    // Clear the field whatever happened: the pasted key is never kept on screen.
    setKey('')
    if (ok) setReplacing(false)
  }

  const removeKey = () =>
    save.run(async () => {
      const updated = await configureEngine(engine.id, { api_key: '' })
      onChange({ ...updated, has_key: false })
      return 'Key removed.'
    })

  const toggle = (enabled: boolean) =>
    save.run(async () => {
      onChange(await configureEngine(engine.id, { enabled }))
      return enabled ? 'Switched on.' : 'Switched off.'
    })

  const saveAddress = (event: FormEvent) => {
    event.preventDefault()
    const address = url.trim()
    if (address === (engine.base_url ?? '')) return
    void save.run(async () => {
      if (!ADDRESS.test(address)) throw new Error('The address must start with http:// or https://')
      onChange(await configureEngine(engine.id, { base_url: address }))
      return 'Address saved.'
    })
  }

  if (control === 'switch') {
    // A program that was not found cannot be switched on: the reader gives its path first. One that is
    // already on can always be switched off.
    const missing = programMissing(engine) && engine.enabled !== true
    return (
      <span className="rst-inline-field rst-inline-field--end">
        {/* A new key when the service names another path, so the box never keeps an older text. */}
        <ProgramPath key={`${engine.program?.stored ?? ''}|${engine.program?.path ?? ''}`} engine={engine} save={save} onChange={onChange} />
        <Switch label={`Use ${engine.label}`} checked={engine.enabled === true} disabled={busy || missing} onChange={(next) => void toggle(next)} />
      </span>
    )
  }
  if (control === 'address') {
    return (
      <form className="rst-inline-field" onSubmit={saveAddress} noValidate>
        <label htmlFor={urlId} className="r-sr-only">
          Server address for {engine.label}
        </label>
        <input id={urlId} className="r-input" value={url} placeholder="http://localhost:1234/v1" spellCheck={false} onChange={(event) => { setUrl(event.target.value); save.reset() }} />
        <Button type="submit" size="sm" aria-label="Save address" disabled={busy || url.trim() === (engine.base_url ?? '')}>
          Save
        </Button>
      </form>
    )
  }
  if (control !== 'key') return null
  if (engine.key_source === 'env') return <span className="r-meta">Set outside Spyglass</span>
  if (engine.has_key && !replacing) {
    return (
      <span className="rst-inline-field">
        <span className="rst-ok">Key stored</span>
        <Button variant="quiet" size="sm" onClick={() => setReplacing(true)}>
          Replace key
        </Button>
        <Button variant="quiet" size="sm" disabled={busy} onClick={() => void removeKey()}>
          Remove key
        </Button>
      </span>
    )
  }
  return (
    <form className="rst-inline-field" onSubmit={(event) => void storeKey(event)} noValidate>
      <label htmlFor={keyId} className="r-sr-only">
        API key for {engine.label}
      </label>
      <input id={keyId} className="r-input" type="password" autoComplete="off" spellCheck={false} placeholder="Paste the key" value={key} onChange={(event) => setKey(event.target.value)} />
      <Button type="submit" size="sm" aria-label="Save key" disabled={!key.trim() || busy}>
        Save
      </Button>
      {replacing && (
        <Button variant="quiet" size="sm" onClick={() => { setReplacing(false); setKey('') }}>
          Cancel
        </Button>
      )}
    </form>
  )
}
