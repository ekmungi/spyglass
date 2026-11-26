// AddSource: the "Add a source" control beside "Add a feed". It offers Hacker News and the community
// paper picks by name; one that is already in the list is not offered, and with both there the control is gone.
import { useState } from 'react'
import { errorMessage } from '../../api/errors'
import { Button, IconAdd, Menu, toast } from '../../ui'
import { addBuiltinFeed, toFeedRow, type FeedRow } from './api'
import { missingBuiltins, type BuiltinSource } from './builtinSources'

export interface AddSourceProps {
  feeds: readonly FeedRow[]
  /** Called with the row the service made for the added source. */
  onAdded: (feed: FeedRow) => void
}

/** The "Add a source" button with the list of built-in sources still missing; nothing when none is missing. */
export function AddSource({ feeds, onAdded }: AddSourceProps) {
  const [busy, setBusy] = useState(false)
  const missing = missingBuiltins(feeds)
  if (missing.length === 0) return null

  const add = async (source: BuiltinSource) => {
    setBusy(true)
    try {
      const row = toFeedRow(await addBuiltinFeed(source.kind))
      onAdded(row)
      toast(`Added ${row.name}`)
    } catch (cause) {
      toast(errorMessage(cause), { tone: 'error' })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="rs-addsource">
      <span className="rs-name">
        Add a source
      </span>
      <p className="rs-sub">Ready-made sources, with no address to paste.</p>
      <Menu
        label="Add a source"
        align="start"
        items={missing.map((source) => ({ id: source.kind, label: source.name, hint: source.hint, disabled: busy, onSelect: () => void add(source) }))}
        trigger={
          <Button variant="secondary" icon={<IconAdd size={16} />} disabled={busy}>
            Choose a source
          </Button>
        }
      />
    </div>
  )
}
