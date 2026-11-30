// AddressField: a source's address as a field the reader can change, with a small link icon that opens the
// address in the browser. A built-in shows the web address its reader reads; an internal label never shows.
import { useId } from 'react'
import { IconExternal } from '../../ui'
import { webLink } from './webLink'

export interface AddressFieldProps {
  value: string
  onChange: (next: string) => void
}

/** The label and the field of a source's address, for the grid of the opened row. */
export function AddressField({ value, onChange }: AddressFieldProps) {
  const id = useId()
  const link = webLink(value.trim())
  return (
    <>
      <label htmlFor={id} className="rf-editor__label">
        Address
      </label>
      <span className="rf-editor__address">
        <input id={id} className="r-input rf-editor__name" value={value} spellCheck={false} onChange={(event) => onChange(event.target.value)} />
        {link && (
          <a href={link} target="_blank" rel="noreferrer noopener" aria-label="Open the address in the browser" title="Open the address in the browser">
            <IconExternal size={14} />
          </a>
        )}
      </span>
    </>
  )
}
