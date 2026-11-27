// FromYou (shown as "Sent by you" on the Following page): the ways a link gets into Spyglass (Slack, Raindrop, Gmail, the Add link box), each
// shown with its name and whether it is set up; what it does and what to do when it is not set up
// are behind the row's Details button.
import { useId, useState, type FormEvent } from 'react'
import { errorMessage } from '../../api/errors'
import { Button, SectionRow, useKeepOpen } from '../../ui'
import { pluginSection } from '../settings/settingsTabs'
import { captureLink, type CollectorRow } from './api'
import { collectorStatus, isNotConfigured } from './describe'
import { DetailsButton } from './DetailsButton'
import { formatWhen } from './format'
import { CHANNELS, channelRow, isChannelFailing, type Channel } from './fromYouChannels'

export interface FromYouProps {
  collectors: readonly CollectorRow[]
  /** A short quiet line for the closed row ("Set up", "Not set up"). */
  note?: string
}

/** The "From you" group. The Add link row works at once; the other three report their setup state. */
export function FromYou({ collectors, note }: FromYouProps) {
  return (
    <SectionRow id="following-sent-by-you" title="Sent by you" note={note}>
      <ul className="r-rows">
        {CHANNELS.map((channel) => (
          <ChannelRow key={channel.id} channel={channel} row={channelRow(channel, collectors)} />
        ))}
        <li className="rs-row rs-row--stack">
          <AddLink />
        </li>
      </ul>
    </SectionRow>
  )
}

function ChannelRow({ channel, row }: { channel: Channel; row: CollectorRow | undefined }) {
  const [open, setOpen] = useState(false)
  const nameId = useId()
  const notSet = isNotConfigured(row)
  const status = row && !notSet ? collectorStatus(row) : null
  const waiting = row?.status === 'never' && !notSet
  // The same rule puts the alert mark on the From you tab.
  const failing = isChannelFailing(row)
  const label = notSet ? 'Not set up' : waiting ? 'Waiting for its first run' : failing ? 'Set up, but failing' : 'Configured'
  return (
    <li className="rs-row">
      <div className="rs-main">
        <div className="rs-line">
          <span className="rs-name" id={nameId}>
            {channel.name}
          </span>
          <span className={notSet ? 'r-meta' : failing ? 'rs-problem' : 'rs-ok'}>{label}</span>
        </div>
        {/* A failure stays in view: the reader has to act on it, so it is not part of the details. */}
        {failing && status && <p className="rs-problem">{status.text}</p>}
        {open && (
          <>
            <p className="rs-sub">{channel.how}</p>
            {notSet && (
              <p className="r-meta">
                {channel.needs} Set it up once under Plugins and tools in Settings: <a href={`#/settings?section=${pluginSection(channel.connector)}`}>set up {channel.name}</a>.
              </p>
            )}
            {row?.lastRun && !notSet && <p className="r-meta">Last checked {formatWhen(row.lastRun)}</p>}
          </>
        )}
      </div>
      <DetailsButton open={open} onToggle={() => setOpen((shown) => !shown)} nameId={nameId} />
    </li>
  )
}

/** A one-line form that sends a link in now. */
function AddLink() {
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState<{ text: string; failed: boolean } | null>(null)
  const inputId = useId()
  // A link typed and not yet sent keeps the From you row open, so the text is never hidden.
  useKeepOpen(url.trim() !== '')

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const text = url.trim()
    if (!/^https?:\/\//i.test(text)) {
      setNote({ text: 'Enter a full web address starting with http:// or https://.', failed: true })
      return
    }
    setBusy(true)
    setNote(null)
    try {
      await captureLink({ url: text })
      setUrl('')
      setNote({ text: 'Added. It appears under From you in your feed.', failed: false })
    } catch (cause) {
      setNote({ text: errorMessage(cause), failed: true })
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} noValidate className="rs-form">
      <div className="rs-line">
        <label htmlFor={inputId} className="rs-name">
          Add a link
        </label>
        <span className="rs-ok">Always available</span>
      </div>
      <p className="rs-sub">Paste any web address to send it in right now.</p>
      <div className="rs-form__row">
        <input id={inputId} className="r-input" value={url} placeholder="https://" onChange={(event) => setUrl(event.target.value)} />
        <Button type="submit" variant="secondary" disabled={busy || !url.trim()}>
          Add link
        </Button>
      </div>
      <p className="rs-form__note" role="status" aria-live="polite">
        {note && <span className={note.failed ? 'r-error-text' : 'r-meta'}>{note.text}</span>}
      </p>
    </form>
  )
}
