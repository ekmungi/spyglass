// Sample-mode answers for the Plugins and tools tab: eight plug-ins, with the three connectors
// settable. A saved secret is only remembered as "set", like the real service, and Test answers at once.
import { normalRow, type PluginField, type PluginRow } from '../pages/settings/pluginsRow'

type Sample = Partial<PluginRow> & { id: string }

const secret = (name: string, label: string, help: string): PluginField => ({ name, label, secret: true, value: null, set: false, source: null, help, required: true })
const plain = (name: string, label: string, help: string | null, required = true): PluginField => ({ name, label, secret: false, value: '', set: false, source: null, help, required })

const START: Sample[] = [
  { id: 'feed_reader', state: 'ready' },
  { id: 'web_reader', state: 'ready' },
  { id: 'file_reader', state: 'ready' },
  { id: 'news_search', state: 'ready' },
  {
    id: 'slack',
    state: 'needs_key',
    guide: ['Create a Slack app for your workspace.', 'Add the permission to read channel history, then install the app.', 'Copy the bot token that starts with xoxb-.'],
    fields: [secret('slack_bot_token', 'Bot token', 'Starts with xoxb-.'), plain('slack_channel', 'Channel', 'The channel to read, for example #spyglass.')],
  },
  {
    id: 'mail',
    state: 'needs_key',
    guide: ['Turn on two-step sign-in for your mail account.', 'Make an app password for Spyglass.', 'Type your address and the app password below.'],
    fields: [plain('mail_address', 'Mail address', null), secret('mail_password', 'App password', 'Not your normal password.'), plain('mail_label', 'Label', 'The label Spyglass reads. Leave it empty for "Spyglass".', false)],
  },
  {
    id: 'raindrop',
    state: 'needs_key',
    guide: ['Open the Raindrop settings page for integrations.', 'Create an app and make a test token.', 'Copy the test token.'],
    fields: [secret('raindrop_token', 'Access token', 'The test token of your Raindrop app.')],
  },
  { id: 'video_transcriber', state: 'not_installed', needs: ['The yt-transcribe program, installed on this computer'] },
]

let rows: PluginRow[] = START.map((entry) => normalRow(entry))

/** Forget what was saved in sample mode. */
export function resetPluginsMock(): void {
  rows = START.map((entry) => normalRow(entry))
}

/** A JSON Response with the given status. */
function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
}

/** The /plugins routes of the sample service; null for a path that is not one of them. */
export function pluginsRoute(method: string, parts: string[], body: Record<string, unknown>): Response | null {
  const row = rows.find((entry) => entry.id === parts[1])
  if (method === 'GET' && parts.length === 1) return json(rows)
  if (!row) return json({ detail: 'Not found' }, 404)
  if (method === 'PUT' && parts.length === 2) {
    const sent = (body.fields ?? {}) as Record<string, string>
    const missing = row.fields.find((field) => field.required && !field.set && !(sent[field.name] ?? field.value ?? '').trim())
    if (missing) return json({ detail: `${missing.label} is needed before this connector can work.` }, 422)
    const fields = row.fields.map((field) => {
      const typed = sent[field.name] ?? ''
      if (field.secret) return { ...field, set: field.set || typed.trim() !== '', source: 'keyring' as const }
      return { ...field, value: typed, set: typed.trim() !== '' }
    })
    const ready = fields.every((field) => !field.required || field.set)
    const updated = { ...row, fields, state: ready ? ('ready' as const) : row.state }
    rows = rows.map((entry) => (entry.id === row.id ? updated : entry))
    return json(updated)
  }
  if (method === 'POST' && parts[2] === 'test') {
    const ready = row.state === 'ready'
    return json({ ok: ready, message: ready ? `${row.name} answered. This is sample data.` : 'Save the key first, then test it.' })
  }
  return null
}
