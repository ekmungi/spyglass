// Tests for the Plugins and tools tab: the eight rows, the set-up form of the three connectors
// (a password field for each secret, Save, Test), what a stored secret shows, and the fixed texts.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import { clearLoadCache } from '../sources/useLoad'
import type { PluginField, PluginRow } from './pluginsApi'
import { PluginsSection } from './PluginsSection'

const api = vi.hoisted(() => ({ loadPlugins: vi.fn(), savePlugin: vi.fn(), removePluginKey: vi.fn(), testPlugin: vi.fn() }))
vi.mock('./pluginsApi', async (original) => ({ ...(await original<typeof import('./pluginsApi')>()), ...api }))

const SECRET = 'xoxb-test-secret-0001'

function field(over: Partial<PluginField> & { name: string; label: string }): PluginField {
  return { secret: false, value: null, set: false, source: null, help: null, required: true, ...over }
}

function row(over: Partial<PluginRow> & { id: string; name: string }): PluginRow {
  return { state: 'ready', reason: null, summary: `${over.name} summary.`, used_by: 'Sources', needs: [], fields: [], guide: [], ...over }
}

const SLACK_FIELDS = [
  field({ name: 'slack_bot_token', label: 'Bot token', secret: true, help: 'Starts with xoxb-.' }),
  field({ name: 'slack_channel', label: 'Channel', value: '', required: true }),
]

function rows(): PluginRow[] {
  return [
    row({ id: 'feed_reader', name: 'Feed reader', summary: 'Reads any site that publishes a feed.', used_by: 'Sources, Feeds' }),
    row({ id: 'web_reader', name: 'Web page reader', used_by: 'the assistants and the reader' }),
    row({ id: 'file_reader', name: 'File reader', used_by: 'the assistants' }),
    row({ id: 'news_search', name: 'News search', used_by: 'Sources, Watch' }),
    row({
      id: 'slack',
      name: 'Slack connector',
      state: 'needs_key',
      summary: 'Reads the links you post in one Slack channel.',
      used_by: 'Sources, From you',
      fields: SLACK_FIELDS,
      guide: ['Create a Slack app for your workspace.', 'Copy its bot token.'],
    }),
    row({ id: 'mail', name: 'Mail connector', state: 'needs_key', used_by: 'Sources, From you', fields: [field({ name: 'mail_address', label: 'Mail address', value: '' }), field({ name: 'mail_password', label: 'App password', secret: true })] }),
    row({ id: 'raindrop', name: 'Raindrop connector', state: 'failing', reason: 'Raindrop did not accept the token.', used_by: 'Sources, From you', fields: [field({ name: 'raindrop_token', label: 'Access token', secret: true, set: true, source: 'keyring' })] }),
    row({ id: 'video_transcriber', name: 'Video transcriber', state: 'not_installed', summary: 'Turns a video into text that Spyglass can read.', used_by: 'the reader', needs: ['The yt-transcribe program'] }),
  ]
}

beforeEach(() => {
  vi.clearAllMocks()
  clearLoadCache()
  api.loadPlugins.mockResolvedValue(rows())
})

/** The list item of the plug-in with this name. */
async function rowOf(name: string): Promise<HTMLElement> {
  return (await screen.findByText(name)).closest('li') as HTMLElement
}

describe('PluginsSection', () => {
  it('lists the eight plug-ins with name, state, sentence and who uses it', async () => {
    render(<PluginsSection />)
    const slack = await rowOf('Slack connector')
    expect(within(slack).getByText('Needs a key')).toBeInTheDocument()
    expect(within(slack).getByText(/Reads the links you post in one Slack channel\./)).toBeInTheDocument()
    expect(within(slack).getByText(/Used by: Sources, From you\./)).toBeInTheDocument()
    expect(within(await rowOf('Feed reader')).getByText('Ready')).toBeInTheDocument()
    expect(within(await rowOf('Video transcriber')).getByText('Not installed')).toBeInTheDocument()
    expect(screen.getAllByRole('listitem')).toHaveLength(8)
  })

  it('gives the heading no note and shows the fixed line and the switched-off Add a plug-in', async () => {
    render(<PluginsSection />)
    const heading = await screen.findByRole('heading', { name: 'Plugins and tools' })
    expect(heading.closest('.r-section-heading')).toHaveTextContent(/^Plugins and tools$/)
    expect(screen.getByText(/Your sources themselves, such as a news site or a journal, are on the Sources page\. One plug-in serves many sources/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add a plug-in' })).toBeDisabled()
    expect(screen.getByText('Later: a plug-in from outside, such as a connector for PubMed or arXiv, or a search service with your own key.')).toBeInTheDocument()
  })

  it('offers Set up on the three connectors only', async () => {
    render(<PluginsSection />)
    await screen.findByText('Feed reader')
    expect(screen.getAllByRole('button', { name: /^Set up / })).toHaveLength(3)
    expect(within(await rowOf('Feed reader')).queryByRole('button', { name: /Set up/ })).toBeNull()
  })

  it('says why a failing plug-in fails', async () => {
    render(<PluginsSection />)
    const raindrop = await rowOf('Raindrop connector')
    expect(within(raindrop).getByText('Failing')).toBeInTheDocument()
    expect(within(raindrop).getByText('Raindrop did not accept the token.')).toBeInTheDocument()
  })

  it('opens the form of a connector with its guide, a password field for each secret, Save and Test', async () => {
    render(<PluginsSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up Slack connector' }))
    const form = screen.getByRole('form', { name: 'Set up Slack connector' })
    expect(within(form).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Create a Slack app for your workspace.', 'Copy its bot token.'])
    expect(within(form).getByLabelText('Bot token')).toHaveAttribute('type', 'password')
    expect(within(form).getByLabelText('Channel')).toHaveAttribute('type', 'text')
    expect(within(form).getByText('Starts with xoxb-.')).toBeInTheDocument()
    expect(within(form).getByRole('button', { name: 'Save' })).toBeInTheDocument()
    expect(within(form).getByRole('button', { name: 'Test' })).toBeInTheDocument()
  })

  it('shows a stored secret as Set and never its value, and switches off one set outside Spyglass', async () => {
    const stored = rows().map((entry) =>
      entry.id === 'slack'
        ? { ...entry, fields: [{ ...SLACK_FIELDS[0], set: true, source: 'env' as const, value: SECRET }, { ...SLACK_FIELDS[1], value: 'links' }] }
        : entry.id === 'raindrop'
          ? entry
          : entry,
    )
    api.loadPlugins.mockResolvedValue(stored)
    render(<PluginsSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up Slack connector' }))
    const slack = screen.getByRole('form', { name: 'Set up Slack connector' })
    expect(within(slack).getByText('Set outside Spyglass')).toBeInTheDocument()
    expect(within(slack).getByLabelText('Bot token')).toBeDisabled()
    expect(within(slack).getByLabelText('Bot token')).toHaveValue('')
    expect(within(slack).getByLabelText('Channel')).toHaveValue('links')
    expect(document.body.textContent).not.toContain(SECRET)

    fireEvent.click(screen.getByRole('button', { name: 'Set up Raindrop connector' }))
    const raindrop = screen.getByRole('form', { name: 'Set up Raindrop connector' })
    expect(within(raindrop).getByText('Set')).toBeInTheDocument()
    expect(within(raindrop).getByLabelText('Access token')).toHaveValue('')
    expect(within(raindrop).getByLabelText('Access token')).toBeEnabled()
  })

  it('saves the typed fields, empties the secret field and shows the row as stored', async () => {
    api.savePlugin.mockResolvedValue(
      row({
        id: 'slack',
        name: 'Slack connector',
        state: 'ready',
        used_by: 'Sources, From you',
        fields: [{ ...SLACK_FIELDS[0], set: true, source: 'keyring' }, { ...SLACK_FIELDS[1], value: 'links' }],
      }),
    )
    render(<PluginsSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up Slack connector' }))
    const form = screen.getByRole('form', { name: 'Set up Slack connector' })
    fireEvent.change(within(form).getByLabelText('Bot token'), { target: { value: SECRET } })
    fireEvent.change(within(form).getByLabelText('Channel'), { target: { value: 'links' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePlugin).toHaveBeenCalledWith('slack', { slack_bot_token: SECRET, slack_channel: 'links' }))
    await within(form).findByText('Set')
    expect(within(form).getByLabelText('Bot token')).toHaveValue('')
    expect(within(await rowOf('Slack connector')).getByText('Ready')).toBeInTheDocument()
    expect(document.body.textContent).not.toContain(SECRET)
  })

  it('leaves a secret that was not retyped empty in the request, so the service keeps it', async () => {
    api.savePlugin.mockResolvedValue(rows()[6])
    render(<PluginsSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up Raindrop connector' }))
    fireEvent.click(within(screen.getByRole('form', { name: 'Set up Raindrop connector' })).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePlugin).toHaveBeenCalledWith('raindrop', { raindrop_token: '' }))
  })

  it('does not send a field that is set outside Spyglass', async () => {
    const outside = rows().map((entry) => (entry.id === 'slack' ? { ...entry, fields: [{ ...SLACK_FIELDS[0], set: true, source: 'env' as const }, SLACK_FIELDS[1]] } : entry))
    api.loadPlugins.mockResolvedValue(outside)
    api.savePlugin.mockResolvedValue(outside[4])
    render(<PluginsSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up Slack connector' }))
    const form = screen.getByRole('form', { name: 'Set up Slack connector' })
    fireEvent.change(within(form).getByLabelText('Channel'), { target: { value: 'links' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePlugin).toHaveBeenCalledWith('slack', { slack_channel: 'links' }))
  })

  it('offers "Remove saved key" only beside a secret that Spyglass stores', async () => {
    const mixed = rows().map((entry) => (entry.id === 'slack' ? { ...entry, fields: [{ ...SLACK_FIELDS[0], set: true, source: 'env' as const }, SLACK_FIELDS[1]] } : entry))
    api.loadPlugins.mockResolvedValue(mixed)
    render(<PluginsSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up Raindrop connector' }))
    expect(within(screen.getByRole('form', { name: 'Set up Raindrop connector' })).getByRole('button', { name: 'Remove saved key' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Set up Slack connector' }))
    // Set outside Spyglass (so cannot be removed here), and a plain field: neither has the control.
    expect(within(screen.getByRole('form', { name: 'Set up Slack connector' })).queryByRole('button', { name: 'Remove saved key' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Set up Mail connector' }))
    // A secret that is not set has nothing to remove.
    expect(within(screen.getByRole('form', { name: 'Set up Mail connector' })).queryByRole('button', { name: 'Remove saved key' })).toBeNull()
  })

  it('asks once before removing a saved key, and sends nothing when the reader cancels', async () => {
    render(<PluginsSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up Raindrop connector' }))
    fireEvent.click(within(screen.getByRole('form', { name: 'Set up Raindrop connector' })).getByRole('button', { name: 'Remove saved key' }))
    const dialog = await screen.findByRole('dialog')
    expect(dialog).toHaveTextContent(/Access token/)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(api.removePluginKey).not.toHaveBeenCalled()
  })

  it('removes the saved key after the reader agrees and shows the field as not set', async () => {
    api.removePluginKey.mockResolvedValue(
      row({ id: 'raindrop', name: 'Raindrop connector', state: 'needs_key', fields: [field({ name: 'raindrop_token', label: 'Access token', secret: true, set: false })] }),
    )
    render(<PluginsSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up Raindrop connector' }))
    const form = screen.getByRole('form', { name: 'Set up Raindrop connector' })
    fireEvent.click(within(form).getByRole('button', { name: 'Remove saved key' }))
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Remove' }))
    await waitFor(() => expect(api.removePluginKey).toHaveBeenCalledWith('raindrop', 'raindrop_token'))
    expect(api.removePluginKey).toHaveBeenCalledTimes(1)
    // The question's buttons do not submit the form.
    expect(api.savePlugin).not.toHaveBeenCalled()
    await within(form).findByText('Not set')
    expect(within(form).queryByRole('button', { name: 'Remove saved key' })).toBeNull()
    expect(within(await rowOf('Raindrop connector')).getByText('Needs a key')).toBeInTheDocument()
  })

  it('says why a key could not be removed and keeps the field as it was', async () => {
    api.removePluginKey.mockRejectedValue(new ApiError('This key is set outside Spyglass and cannot be removed here.', { status: 409, kind: 'http', path: '/plugins/raindrop' }))
    render(<PluginsSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up Raindrop connector' }))
    const form = screen.getByRole('form', { name: 'Set up Raindrop connector' })
    fireEvent.click(within(form).getByRole('button', { name: 'Remove saved key' }))
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Remove' }))
    expect(await screen.findByText('This key is set outside Spyglass and cannot be removed here.')).toBeInTheDocument()
    expect(within(form).getByText('Set')).toBeInTheDocument()
  })

  it('shows the sentence the service gives when a save is refused', async () => {
    api.savePlugin.mockRejectedValue(new ApiError('The channel name is missing.', { status: 422, kind: 'http', path: '/plugins/slack' }))
    render(<PluginsSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up Slack connector' }))
    const form = screen.getByRole('form', { name: 'Set up Slack connector' })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    expect(await within(form).findByText('The channel name is missing.')).toBeInTheDocument()
  })

  it('shows the message that Test returns, good or bad', async () => {
    api.testPlugin.mockResolvedValueOnce({ ok: true, message: 'Connected to the workspace.' }).mockResolvedValueOnce({ ok: false, message: 'Slack refused the token.' })
    render(<PluginsSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up Slack connector' }))
    const form = screen.getByRole('form', { name: 'Set up Slack connector' })
    fireEvent.click(within(form).getByRole('button', { name: 'Test' }))
    expect(await within(form).findByText('Connected to the workspace.')).toBeInTheDocument()
    expect(api.testPlugin).toHaveBeenCalledWith('slack')
    fireEvent.click(within(form).getByRole('button', { name: 'Test' }))
    expect(await within(form).findByText('Slack refused the token.')).toBeInTheDocument()
  })

  it('closes the form again', async () => {
    render(<PluginsSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Set up Slack connector' }))
    fireEvent.click(screen.getByRole('button', { name: 'Close the form for Slack connector' }))
    expect(screen.queryByRole('form', { name: 'Set up Slack connector' })).toBeNull()
  })

  it('opens the form of the connector named by a link and scrolls to its row', async () => {
    const scroll = vi.fn()
    const original = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = scroll
    try {
      render(<PluginsSection focus="raindrop" />)
      expect(await screen.findByRole('form', { name: 'Set up Raindrop connector' })).toBeInTheDocument()
      await waitFor(() => expect(scroll).toHaveBeenCalled())
    } finally {
      Element.prototype.scrollIntoView = original
    }
  })

  it('says so, with a way to try again, when the list cannot be loaded', async () => {
    api.loadPlugins.mockRejectedValueOnce(new Error('offline'))
    render(<PluginsSection />)
    expect(await screen.findByRole('alert')).toHaveTextContent('offline')
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Feed reader')).toBeInTheDocument()
  })

  it('shows what a plug-in that is not installed needs', async () => {
    render(<PluginsSection />)
    const video = await rowOf('Video transcriber')
    fireEvent.click(within(video).getByRole('button', { name: 'How to install' }))
    expect(within(video).getByText(/The yt-transcribe program/)).toBeInTheDocument()
  })
})
