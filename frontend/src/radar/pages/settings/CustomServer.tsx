// CustomServer: the last card of the Local Servers group, which adds a server of your own that speaks
// the same protocol as OpenAI (for example one on your network).
import { useId, useState, type FormEvent } from 'react'
import { Button, IconAdd } from '../../ui'
import { configureEngine, type EngineRow } from './api'
import { SaveNote } from './SaveNote'
import { slugify } from './slug'
import { useSaveState } from './useSaveState'

export interface CustomServerProps {
  existingIds: readonly string[]
  onAdded: (engine: EngineRow) => void
}

/** A dashed card with "Add a custom server", which opens a two-field form inside the card. */
export function CustomServer({ existingIds, onAdded }: CustomServerProps) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [address, setAddress] = useState('')
  const save = useSaveState()
  const nameId = useId()
  const addressId = useId()
  const formId = useId()

  const submit = (event: FormEvent) => {
    event.preventDefault()
    void save.run(async () => {
      const id = `custom-${slugify(name)}`
      if (!slugify(name)) throw new Error('Give the server a name made of letters or numbers.')
      if (!/^https?:\/\/\S+$/.test(address.trim())) throw new Error('The address must start with http:// or https://')
      if (existingIds.includes(id)) throw new Error('A server with that name already exists.')
      onAdded(await configureEngine(id, { base_url: address.trim(), label: name.trim() }))
      setName('')
      setAddress('')
      setOpen(false)
      return 'Server added.'
    })
  }

  return (
    <li className="rst-card rst-card--add">
      <div className="rst-card__line rst-card__line--add">
        <span className="rst-tile rst-tile--add" aria-hidden="true">
          <IconAdd size={16} />
        </span>
        <Button variant="quiet" size="sm" className="rst-card__add" aria-expanded={open} aria-controls={open ? formId : undefined} onClick={() => setOpen(!open)}>
          Add a custom server
        </Button>
      </div>
      {open && (
        <form id={formId} className="rst-custom" onSubmit={submit} noValidate>
          <div className="r-field">
            <label htmlFor={nameId}>Server name</label>
            <input id={nameId} className="r-input" value={name} onChange={(event) => setName(event.target.value)} />
          </div>
          <div className="r-field">
            <label htmlFor={addressId}>Server address</label>
            <input id={addressId} className="r-input" value={address} placeholder="http://192.168.1.20:8000/v1" onChange={(event) => setAddress(event.target.value)} />
          </div>
          <div className="rst-actions">
            <Button type="submit" variant="secondary" disabled={save.status === 'saving'}>
              Add server
            </Button>
            <Button variant="quiet" onClick={() => setOpen(false)}>
              Cancel
            </Button>
          </div>
        </form>
      )}
      <SaveNote state={save} />
    </li>
  )
}
