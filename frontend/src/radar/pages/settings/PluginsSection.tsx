// Settings tab "Plugins and tools": the pieces of code Spyglass uses to reach its sources, with each
// one's state, what it does and who uses it. The Slack, mail and Raindrop connectors have a set-up
// form. No source is listed here; sources are on the Sources page.
import './plugins.css'
import { useEffect, useRef, useState } from 'react'
import { Button, IconAdd, SectionHeading, Skeleton } from '../../ui'
import { useLoad } from '../sources/useLoad'
import { ConnectorForm } from './ConnectorForm'
import { loadPlugins, type PluginRow } from './pluginsApi'
import { ADD_PLUGIN_NOTE, PLUGINS_LEAD, STATE_LABEL } from './pluginsText'

export interface PluginsSectionProps {
  /** The id of a connector to open at once (arriving from a link on another page), or undefined. */
  focus?: string
}

/** The tab: the list of plug-ins, a connector's form open under its row, and the switched-off "Add a plug-in". */
export function PluginsSection({ focus }: PluginsSectionProps) {
  const plugins = useLoad<PluginRow[]>((signal) => loadPlugins(signal))
  const [opened, setOpened] = useState<ReadonlySet<string>>(() => new Set(focus ? [focus] : []))
  const [seenFocus, setSeenFocus] = useState(focus)
  const rowRefs = useRef(new Map<string, HTMLLIElement>())

  // A link followed while the tab is open names another connector: open it (done while rendering, so no extra pass).
  if (focus !== seenFocus) {
    setSeenFocus(focus)
    if (focus) setOpened((current) => new Set(current).add(focus))
  }

  const rows = plugins.data
  useEffect(() => {
    if (focus && rows) rowRefs.current.get(focus)?.scrollIntoView({ block: 'center' })
  }, [focus, rows])

  const replaceRow = (updated: PluginRow) => plugins.replace((rows ?? []).map((row) => (row.id === updated.id ? updated : row)))

  return (
    <section aria-labelledby="settings-plugins" className="rst-section">
      <SectionHeading id="settings-plugins">Plugins and tools</SectionHeading>
      <p className="r-meta rpl-lead">{PLUGINS_LEAD}</p>
      {plugins.error && !rows && (
        <div className="rst-error" role="alert">
          <p className="r-error-text">{plugins.error}</p>
          <Button onClick={plugins.reload}>Try again</Button>
        </div>
      )}
      {plugins.loading && !rows && (
        <div aria-busy="true" aria-label="Loading the plug-ins" className="rst-skeleton">
          <Skeleton lines={4} />
        </div>
      )}
      {rows && (
        <ul className="r-rows">
          {rows.map((row) => (
            <PluginItem
              key={row.id}
              row={row}
              open={opened.has(row.id)}
              onOpen={(open) => setOpened((current) => (open ? new Set(current).add(row.id) : new Set([...current].filter((id) => id !== row.id))))}
              onSaved={replaceRow}
              register={(node) => (node ? rowRefs.current.set(row.id, node) : rowRefs.current.delete(row.id))}
            />
          ))}
        </ul>
      )}
      <div className="rpl-add">
        <Button variant="secondary" icon={<IconAdd />} disabled>
          Add a plug-in
        </Button>
        <span className="r-meta">{ADD_PLUGIN_NOTE}</span>
      </div>
    </section>
  )
}

interface PluginItemProps {
  row: PluginRow
  open: boolean
  onOpen: (open: boolean) => void
  onSaved: (row: PluginRow) => void
  register: (node: HTMLLIElement | null) => void
}

/** One plug-in: name, state, sentence, who uses it, and the button that opens what it needs (a form, or how to install). */
function PluginItem({ row, open, onOpen, onSaved, register }: PluginItemProps) {
  const isConnector = row.fields.length > 0
  const canExplain = row.state === 'not_installed' && row.needs.length > 0
  const ready = row.state === 'ready'
  return (
    <li ref={register} className="rpl-row">
      <div className="rpl-main">
        <div className="rpl-line">
          <span className="rst-name">{row.name}</span>
          <span className={ready ? 'rst-ok' : row.state === 'failing' ? 'rpl-problem' : 'r-meta'}>{STATE_LABEL[row.state]}</span>
        </div>
        <p className="r-meta rpl-text">
          {row.summary}
          {row.used_by && <span className="rpl-used"> Used by: {row.used_by}.</span>}
        </p>
        {row.state === 'failing' && row.reason && <p className="rpl-problem rpl-text">{row.reason}</p>}
        {isConnector && open && <ConnectorForm row={row} onSaved={onSaved} onClose={() => onOpen(false)} />}
        {canExplain && open && <p className="r-meta rpl-text">Needs: {row.needs.join(', ')}.</p>}
      </div>
      <div className="rpl-actions">
        {isConnector && !open && (
          <Button variant="secondary" size="sm" aria-label={`Set up ${row.name}`} onClick={() => onOpen(true)}>
            Set up
          </Button>
        )}
        {canExplain && (
          <Button variant="secondary" size="sm" aria-expanded={open} onClick={() => onOpen(!open)}>
            How to install
          </Button>
        )}
      </div>
    </li>
  )
}
