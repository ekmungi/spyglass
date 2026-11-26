// ConnectorForm: the set-up form of one connector (Slack, mail or Raindrop). A secret is typed into a
// password field, sent once and never shown again; the form only says whether it is set and where.
import { useId, useState, type FormEvent } from 'react'
import { errorMessage } from '../../api/errors'
import { Button, Dialog, IconButton, IconClose, useKeepOpen } from '../../ui'
import { removePluginKey, savePlugin, testPlugin, type PluginField, type PluginRow, type PluginTestResult } from './pluginsApi'
import { storedNote } from './pluginsRow'
import { SaveNote } from './SaveNote'
import { useSaveState } from './useSaveState'

export interface ConnectorFormProps {
  row: PluginRow
  /** The row as the service now describes it, after a save. */
  onSaved: (row: PluginRow) => void
  onClose: () => void
}

/** The starting text of each field: a plain field shows what is stored, a secret starts empty. */
function startValues(fields: readonly PluginField[]): Record<string, string> {
  return Object.fromEntries(fields.map((field) => [field.name, field.secret ? '' : (field.value ?? '')]))
}

/** The fields to send: a value from the environment wins, so that field is left out of the request. */
function payload(fields: readonly PluginField[], values: Record<string, string>): Record<string, string> {
  return Object.fromEntries(fields.filter((field) => field.source !== 'env').map((field) => [field.name, field.secret ? values[field.name] : values[field.name].trim()]))
}

/** The form for one connector: its guide, its fields, Save and Test. */
export function ConnectorForm({ row, onSaved, onClose }: ConnectorFormProps) {
  const prefix = useId()
  const [values, setValues] = useState(() => startValues(row.fields))
  const [testing, setTesting] = useState(false)
  const [result, setResult] = useState<PluginTestResult | null>(null)
  const save = useSaveState()
  // The secret the reader is being asked about removing, or null while no question is open.
  const [removing, setRemoving] = useState<PluginField | null>(null)
  // Text typed into a field and not yet saved keeps the Plugins and tools row open, so it is never hidden.
  const start = startValues(row.fields)
  useKeepOpen(Object.keys(values).some((name) => values[name] !== start[name]))

  const edit = (name: string, text: string) => {
    setValues((current) => ({ ...current, [name]: text }))
    save.reset()
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const sent = payload(row.fields, values)
    const ok = await save.run(async () => {
      const updated = await savePlugin(row.id, sent)
      onSaved(updated)
      // Whatever happened to the typed secrets, they are not kept on screen.
      setValues(startValues(updated.fields))
      return 'Saved.'
    })
    if (!ok) setValues((current) => ({ ...current, ...Object.fromEntries(row.fields.filter((field) => field.secret).map((field) => [field.name, ''])) }))
  }

  /** Remove the saved key of `field` after the reader agreed; the answer says the field is not set. */
  const removeKey = async (target: PluginField) => {
    setRemoving(null)
    await save.run(async () => {
      const updated = await removePluginKey(row.id, target.name)
      onSaved(updated)
      setValues(startValues(updated.fields))
      return 'The saved key was removed.'
    })
  }

  const runTest = async () => {
    setTesting(true)
    setResult(null)
    try {
      setResult(await testPlugin(row.id))
    } catch (cause) {
      setResult({ ok: false, message: errorMessage(cause) })
    } finally {
      setTesting(false)
    }
  }

  return (
    <form className="rpl-form" aria-label={`Set up ${row.name}`} noValidate onSubmit={(event) => void submit(event)}>
      <div className="rpl-form__head">
        <strong>Set up {row.name}</strong>
        <IconButton label={`Close the form for ${row.name}`} icon={<IconClose />} size="sm" tooltip={false} onClick={onClose} />
      </div>
      {row.guide.length > 0 && (
        <ol className="rpl-guide">
          {row.guide.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      )}
      {row.fields.map((field, index) => {
        const inputId = `${prefix}-${index}`
        const note = storedNote(field)
        const outside = field.source === 'env'
        return (
          <div key={field.name} className="r-field">
            <label htmlFor={inputId}>{field.label}</label>
            <input
              id={inputId}
              className="r-input"
              type={field.secret ? 'password' : 'text'}
              autoComplete="off"
              spellCheck={false}
              disabled={outside}
              value={values[field.name] ?? ''}
              placeholder={field.secret && field.set && !outside ? 'Leave empty to keep it' : undefined}
              onChange={(event) => edit(field.name, event.target.value)}
            />
            {note && <span className={field.set ? 'rst-ok' : 'r-meta'}>{note}</span>}
            {field.secret && field.set && field.source === 'keyring' && (
              <Button type="button" variant="quiet" size="sm" disabled={save.status === 'saving'} onClick={() => setRemoving(field)}>
                Remove saved key
              </Button>
            )}
            {(field.help || !field.required) && (
              <p className="r-meta rpl-help">
                {[field.help, field.required ? null : 'Optional.'].filter(Boolean).join(' ')}
              </p>
            )}
          </div>
        )
      })}
      <div className="rst-inline">
        <Button type="submit" variant="secondary" disabled={save.status === 'saving'}>
          Save
        </Button>
        <Button variant="quiet" disabled={testing} onClick={() => void runTest()}>
          Test
        </Button>
        <SaveNote state={save} />
        <span className="rst-note" role="status" aria-live="polite">
          {testing && <span className="r-meta">Testing…</span>}
          {result && <span className={result.ok ? 'rst-ok' : 'r-error-text'}>{result.message}</span>}
        </span>
      </div>
      <Dialog
        open={removing !== null}
        onClose={() => setRemoving(null)}
        title="Remove the saved key?"
        footer={
          <>
            <Button variant="quiet" onClick={() => setRemoving(null)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={() => removing && void removeKey(removing)}>
              Remove
            </Button>
          </>
        }
      >
        <p className="r-meta">
          Spyglass forgets the {removing?.label} it stored for {row.name}. {row.name} stops working until you add a key again.
        </p>
      </Dialog>
    </form>
  )
}
