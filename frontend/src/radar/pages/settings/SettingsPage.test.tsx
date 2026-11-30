// Tests for the Settings page: engines (status, key storage, switches, addresses, defaults), the
// brief and vault groups with validation, the theme, and the error states.
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import * as client from '../../api/client'
import { resetFilingConfigured, setFilingConfigured } from '../../state/filingConfigured'
import { resetNotesFolder } from '../../state/notesFolder'
import SettingsPage from '../SettingsPage'
import type { EngineRow } from './api'
import { validateBrief, validateVault } from './validateSettings'
import { slugify } from './slug'

const api = vi.hoisted(() => ({
  loadEngines: vi.fn(),
  configureEngine: vi.fn(),
  removeEngine: vi.fn(),
  loadSettings: vi.fn(),
  patchSettings: vi.fn(),
  loadPrivacy: vi.fn(),
}))
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...api }))
// The Plugins and tools tab asks the service for its plug-ins; this file is about the tabs, not their rows.
vi.mock('./pluginsApi', async (importOriginal) => ({ ...(await importOriginal<typeof import('./pluginsApi')>()), loadPlugins: vi.fn().mockResolvedValue([]) }))
// The bookmark button section asks the service for its key; this file is not about that.
vi.mock('../../api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../api/client')>()),
  getImportButtonKey: vi.fn().mockResolvedValue({ key: '0123456789abcdef0123456789abcdef' }),
  rotateImportButtonKey: vi.fn(),
  // The extension and this-computer sections ask the desktop app about itself; this file is not about that.
  getBrowsers: vi.fn().mockResolvedValue([]),
  getExtensionFolder: vi.fn().mockRejectedValue(new Error('not the desktop app')),
  getAutostart: vi.fn().mockResolvedValue({ available: false, enabled: false }),
  // The "Parts not installed" note asks which optional parts are missing; most tests have none missing.
  getCapabilities: vi.fn().mockResolvedValue({ pdf_reading: 'full', local_ai: true, missing: [] }),
  // The Saved notes part asks for its folder, and Browse asks the desktop app for a window.
  getNotesFolder: vi.fn().mockResolvedValue({ folder: null, found: false }),
  pickFolder: vi.fn().mockResolvedValue({ path: null }),
}))

const SECRET = 'sk-test-secret-1234567890'

function engine(over: Partial<EngineRow> & { id: string; label: string }): EngineRow {
  return {
    kind: 'api',
    available: true,
    reason: null,
    models: [
      { id: `${over.id}-a`, label: `${over.label} A` },
      { id: `${over.id}-b`, label: `${over.label} B` },
    ],
    default_model: `${over.id}-a`,
    enabled: true,
    needs_key: false,
    has_key: false,
    key_source: null,
    is_default: false,
    custom: false,
    base_url: null,
    ...over,
  }
}

function engines(): EngineRow[] {
  return [
    engine({ id: 'openrouter', label: 'OpenRouter', needs_key: true, has_key: true, key_source: 'keyring', is_default: true }),
    engine({ id: 'openai', label: 'OpenAI', available: false, reason: 'No API key saved.', needs_key: true, models: [] }),
    engine({ id: 'anthropic', label: 'Anthropic', needs_key: true, has_key: true, key_source: 'env' }),
    engine({ id: 'claude_code', label: 'Claude Code', kind: 'cli', available: false, reason: 'Switched off', enabled: false, models: [] }),
    engine({ id: 'lmstudio', label: 'LM Studio', kind: 'local', available: false, reason: 'No local server is running.', models: [], base_url: 'http://localhost:1234/v1' }),
    engine({ id: 'custom-lab', label: 'Lab server', kind: 'custom', custom: true, base_url: 'http://10.0.0.5:8000/v1' }),
  ]
}

const settings = { vault_path: 'C:/Vault', radar_brief_time: '06:30', radar_timezone: '', radar_collect_hours: 2, assist_default_engine: 'openrouter', assist_default_model: 'openrouter-a' }


/** Choose a tab of the Settings strip by its visible name. */
function openTab(name: string) {
  // The Danger zone tab carries a red mark whose label is part of its name.
  fireEvent.click(screen.getByRole('tab', { name: name === 'Danger zone' ? /^Danger zone/ : name }))
}

/** Wait for the engine cards; every engine is always listed, each on a card of one line. */
async function showEveryEngine() {
  await screen.findByText('OpenRouter', { selector: '.rst-card .rst-name' })
}

/** The card of one engine, by the name it shows. */
const cardOf = (name: string) => screen.getByText(name, { selector: '.rst-card .rst-name' }).closest('.rst-card') as HTMLElement

beforeEach(() => {
  vi.clearAllMocks()
  document.documentElement.removeAttribute('data-theme')
  window.localStorage.clear()
  // Most of these tests are about an install where filing is set up; one below turns it off.
  setFilingConfigured(true)
  api.loadEngines.mockResolvedValue(engines())
  api.loadSettings.mockResolvedValue(settings)
  api.loadPrivacy.mockResolvedValue(null)
  api.patchSettings.mockImplementation(async (change: Record<string, unknown>) => ({ ...settings, ...change }))
  api.configureEngine.mockImplementation(async (id: string, change: Record<string, unknown>) => ({ ...engines().find((e) => e.id === id), ...change }))
})

afterEach(() => {
  document.documentElement.removeAttribute('data-theme')
  resetFilingConfigured()
  resetNotesFolder()
})

describe('AI engines', () => {
  it('lists every engine with its status in words, and the reason on a second line where it matters or behind the info icon', async () => {
    render(<SettingsPage />)
    openTab('AI engines')
    await showEveryEngine()
    expect(screen.getByText('OpenAI', { selector: '.rst-name' })).toBeInTheDocument()
    const about = (name: string) => within(cardOf(name)).getByRole('img', { name: new RegExp(`^About ${name}:`) }).getAttribute('aria-label')
    expect(about('OpenAI')).toContain('Not available now: No API key saved.')
    expect(screen.getByText('No local server is running.')).toBeInTheDocument()
    expect(screen.getAllByText('Available').length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText('Not configured').length).toBe(3)
    expect(screen.getByText('Key stored')).toBeInTheDocument()
    expect(screen.getByText(/read from this computer's environment/)).toBeInTheDocument()
    expect(about('Claude Code')).toContain('Uses the program and sign-in already on this computer, for your personal use only.')
  })

  it('sends a pasted key once and never shows it again', async () => {
    render(<SettingsPage />)
    openTab('AI engines')
    await showEveryEngine()
    const field = await screen.findByLabelText('API key for OpenAI')
    expect(field).toHaveAttribute('type', 'password')
    fireEvent.change(field, { target: { value: SECRET } })
    fireEvent.click(screen.getByRole('button', { name: 'Save key' }))
    await waitFor(() => expect(api.configureEngine).toHaveBeenCalledWith('openai', { api_key: SECRET }))
    const row = screen.getByText('OpenAI', { selector: '.rst-name' }).closest('li') as HTMLElement
    expect(await within(row).findByText('Key stored', { selector: 'span.rst-ok' })).toBeInTheDocument()
    expect(screen.queryByLabelText('API key for OpenAI')).not.toBeInTheDocument()
    expect(document.body.innerHTML).not.toContain(SECRET)
    expect(screen.queryByDisplayValue(SECRET)).not.toBeInTheDocument()
  })

  it('does not leave a key in the field when storing it fails', async () => {
    api.configureEngine.mockRejectedValueOnce(new ApiError('The operating system key store is not available.', { status: 503, kind: 'http', path: '/engines/openai' }))
    render(<SettingsPage />)
    openTab('AI engines')
    await showEveryEngine()
    const field = await screen.findByLabelText('API key for OpenAI')
    fireEvent.change(field, { target: { value: SECRET } })
    fireEvent.click(screen.getByRole('button', { name: 'Save key' }))
    expect(await screen.findByText('The operating system key store is not available.')).toBeInTheDocument()
    expect(screen.getByLabelText('API key for OpenAI')).toHaveValue('')
    expect(document.body.innerHTML).not.toContain(SECRET)
  })

  it('switches a command-line engine on', async () => {
    render(<SettingsPage />)
    openTab('AI engines')
    await showEveryEngine()
    fireEvent.click(await screen.findByRole('switch', { name: 'Use Claude Code' }))
    await waitFor(() => expect(api.configureEngine).toHaveBeenCalledWith('claude_code', { enabled: true }))
    expect(await screen.findByText('Switched on.')).toBeInTheDocument()
  })

  it('saves a local server address and refuses a malformed one', async () => {
    render(<SettingsPage />)
    openTab('AI engines')
    await showEveryEngine()
    const address = await screen.findByLabelText('Server address for LM Studio')
    // The Save of LM Studio's own card; the custom server's card has one too.
    const save = () => fireEvent.click(within(address.closest('.rst-card') as HTMLElement).getByRole('button', { name: 'Save address' }))
    fireEvent.change(address, { target: { value: 'localhost:1234' } })
    save()
    expect(await screen.findByText('The address must start with http:// or https://')).toBeInTheDocument()
    expect(api.configureEngine).not.toHaveBeenCalled()
    fireEvent.change(address, { target: { value: 'http://localhost:5000/v1' } })
    save()
    await waitFor(() => expect(api.configureEngine).toHaveBeenCalledWith('lmstudio', { base_url: 'http://localhost:5000/v1' }))
  })

  it('adds a custom server and removes one after a second click', async () => {
    render(<SettingsPage />)
    openTab('AI engines')
    fireEvent.click(await screen.findByRole('button', { name: 'Add custom server' }))
    fireEvent.change(screen.getByLabelText('Server name'), { target: { value: 'Office Box' } })
    fireEvent.change(screen.getByLabelText('Server address'), { target: { value: 'http://10.0.0.9:8000/v1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add server' }))
    await waitFor(() => expect(api.configureEngine).toHaveBeenCalledWith('custom-office-box', { base_url: 'http://10.0.0.9:8000/v1', label: 'Office Box' }))

    api.removeEngine.mockResolvedValue(null)
    fireEvent.click(screen.getAllByRole('button', { name: 'Remove server' })[0])
    expect(api.removeEngine).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: /Confirm removal/ }))
    await waitFor(() => expect(api.removeEngine).toHaveBeenCalledWith('custom-lab'))
  })

  it('saves the default engine and model through the settings', async () => {
    render(<SettingsPage />)
    openTab('AI engines')
    // The block "Which AI does what" names the assistant's engine; Change opens the two lists.
    fireEvent.click(await screen.findByRole('button', { name: 'Change the assistant’s engine' }))
    fireEvent.change(screen.getByLabelText('Default engine'), { target: { value: 'anthropic' } })
    expect(screen.getByLabelText('Default model')).toHaveValue('anthropic-a')
    fireEvent.change(screen.getByLabelText('Default model'), { target: { value: 'anthropic-b' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save default' }))
    await waitFor(() => expect(api.patchSettings).toHaveBeenCalledWith({ assist_default_engine: 'anthropic', assist_default_model: 'anthropic-b' }))
    expect(await screen.findByText('Saved.')).toBeInTheDocument()
  })

  it('warns when the service does not report the default back', async () => {
    api.patchSettings.mockResolvedValue({ vault_path: 'C:/Vault' })
    render(<SettingsPage />)
    openTab('AI engines')
    fireEvent.click(await screen.findByRole('button', { name: 'Change the assistant’s engine' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save default' }))
    expect(await screen.findByText(/did not confirm the new default/)).toBeInTheDocument()
  })

  it('shows an error and a retry when the engines cannot be loaded', async () => {
    api.loadEngines.mockRejectedValueOnce(new ApiError('Spyglass is not reachable. Check that the service is running, then try again.', { status: 0, kind: 'network', path: '/engines' }))
    render(<SettingsPage />)
    openTab('AI engines')
    expect(await screen.findByRole('alert')).toHaveTextContent('Spyglass is not reachable')
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('OpenRouter', { selector: '.rst-name' })).toBeInTheDocument()
  })
})

describe('Daily brief, the Claude Code folder and Saved notes', () => {
  it('saves the brief schedule', async () => {
    render(<SettingsPage />)
    const time = await screen.findByLabelText('Brief time')
    expect(time).toHaveValue('06:30')
    fireEvent.change(time, { target: { value: '07:15' } })
    fireEvent.change(screen.getByLabelText('Collect every (hours)'), { target: { value: '3' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save brief settings' }))
    await waitFor(() => expect(api.patchSettings).toHaveBeenCalledWith({ radar_brief_time: '07:15', radar_timezone: '', radar_collect_hours: 3 }))
    expect(await screen.findByText(/Close and start Spyglass again for the new times to apply/)).toBeInTheDocument()
  })

  it('explains what is wrong and does not save an invalid schedule', async () => {
    render(<SettingsPage />)
    fireEvent.change(await screen.findByLabelText('Time zone'), { target: { value: 'Mars/Base' } })
    fireEvent.change(screen.getByLabelText('Collect every (hours)'), { target: { value: '0' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save brief settings' }))
    expect(await screen.findByText(/Use a time zone name like Europe\/Amsterdam/)).toBeInTheDocument()
    expect(screen.getByText(/Enter a number of hours from 0.25 to 24/)).toBeInTheDocument()
    expect(api.patchSettings).not.toHaveBeenCalled()
  })

  it('has the Claude Code folder on the AI engines tab, and explains the queue in plain sentences', async () => {
    render(<SettingsPage />)
    openTab('AI engines')
    expect(await screen.findByLabelText('Folder in which Claude Code is opened')).toHaveValue('C:/Vault')
    expect(screen.queryByLabelText('Folder for saved notes')).not.toBeInTheDocument()
    expect(screen.getByText(/Spyglass itself writes nothing into this folder\. File in vault adds an item to a queue\. File now opens one Claude Code session in this folder, where your own skills file the items after your yes\./)).toBeInTheDocument()
  })

  it('where filing is not set up, explains it in one place and leaves the queue out of the Claude Code folder', async () => {
    setFilingConfigured(false)
    render(<SettingsPage />)
    openTab('AI engines')
    expect(await screen.findByLabelText('Folder in which Claude Code is opened')).toHaveValue('C:/Vault')
    expect(screen.getByText(/Filing into a notes vault is an optional integration\./)).toBeInTheDocument()
    expect(screen.queryByLabelText(/^Off/)).not.toBeInTheDocument()
    expect(screen.queryByText(/File in vault adds an item to a queue/)).not.toBeInTheDocument()
    expect(screen.getByText('Spyglass itself writes nothing into this folder.')).toBeInTheDocument()
  })

  it('saves the Claude Code folder alone and reports a failure in words', async () => {
    render(<SettingsPage />)
    openTab('AI engines')
    fireEvent.change(await screen.findByLabelText('Folder in which Claude Code is opened'), { target: { value: 'D:/Notes' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save folder' }))
    await waitFor(() => expect(api.patchSettings).toHaveBeenCalledWith({ vault_path: 'D:/Notes' }))
    expect(await screen.findByText('Saved.', { selector: '.rst-ok' })).toBeInTheDocument()

    api.patchSettings.mockRejectedValueOnce(new ApiError('Spyglass hit an error while doing this. Try again; if it repeats, check the service log.', { status: 500, kind: 'http', path: '/api/settings' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save folder' }))
    expect(await screen.findByText(/Spyglass hit an error/)).toBeInTheDocument()
  })

  it('does not save an empty Claude Code folder', async () => {
    render(<SettingsPage />)
    openTab('AI engines')
    fireEvent.change(await screen.findByLabelText('Folder in which Claude Code is opened'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save folder' }))
    expect(await screen.findByText('Enter the folder in which Claude Code is opened.')).toBeInTheDocument()
    expect(api.patchSettings).not.toHaveBeenCalled()
  })

  it('puts the folder the reader chose in the window into the Claude Code folder box', async () => {
    vi.mocked(client.pickFolder).mockResolvedValue({ path: 'D:/Chosen' })
    render(<SettingsPage />)
    openTab('AI engines')
    fireEvent.click(await screen.findByRole('button', { name: 'Claude Code folder' }))
    const box = await screen.findByLabelText('Folder in which Claude Code is opened')
    fireEvent.click(within(box.closest('form') as HTMLElement).getByRole('button', { name: 'Browse' }))
    await waitFor(() => expect(box).toHaveValue('D:/Chosen'))
    expect(client.pickFolder).toHaveBeenCalledWith('claude')
    expect(api.patchSettings).not.toHaveBeenCalled()
  })

  it('has one folder on the tab Saved notes, and never says vault there', async () => {
    render(<SettingsPage />)
    openTab('Saved notes')
    expect(await screen.findByLabelText('Folder for saved notes')).toHaveValue('')
    expect(screen.getByText(/It never changes or deletes a file of yours, and it writes only new notes, only into this folder\./)).toBeInTheDocument()
    expect(await screen.findByText('Until you choose a folder, the button "Save note" on a story is switched off.')).toBeInTheDocument()
    expect(screen.getByRole('tabpanel').textContent).not.toMatch(/vault/i)
  })

  it('shows an error with a retry when the settings cannot be loaded', async () => {
    api.loadSettings.mockRejectedValueOnce(new ApiError('Spyglass is not reachable. Check that the service is running, then try again.', { status: 0, kind: 'network', path: '/api/settings' }))
    render(<SettingsPage />)
    const alert = await screen.findByRole('alert')
    fireEvent.click(within(alert.parentElement as HTMLElement).getByRole('button', { name: 'Try again' }))
    expect(await screen.findByLabelText('Brief time')).toBeInTheDocument()
  })
})

describe('Appearance', () => {
  it('switches the theme through the app theme mechanism', async () => {
    render(<SettingsPage />)
    openTab('Appearance')
    fireEvent.click(await screen.findByLabelText('Dark'))
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark')
    fireEvent.click(screen.getByLabelText('Follow system'))
    expect(document.documentElement.hasAttribute('data-theme')).toBe(false)
  })
})

/** The ids of the parts that are on screen (not in a hidden part), without the "settings-" start, in page order. */
function partsOnScreen(): string[] {
  return Array.from(document.querySelectorAll('[id^="settings-"]'))
    .filter((heading) => !heading.closest('[hidden]'))
    .map((heading) => heading.id.replace('settings-', ''))
}

/** The part with this heading id, whether or not it is hidden; null when it is not in the document at all. */
const partNamed = (name: string) => document.getElementById(`settings-${name}`)

describe('Settings tabs', () => {
  afterEach(() => {
    window.location.hash = ''
    // Back to "no part is missing", which the other tests rely on.
    vi.mocked(client.getCapabilities).mockResolvedValue({ pdf_reading: 'full', local_ai: true, missing: [] })
  })

  it('has the eight tabs in order, with General selected and the page in its wide width', () => {
    const { container } = render(<SettingsPage />)
    const strip = screen.getByRole('tablist', { name: 'Settings' })
    expect(within(strip).getAllByRole('tab').map((tab) => tab.textContent)).toEqual([
      'General',
      'AI engines',
      'Plugins and tools',
      'Appearance',
      'Bringing things in',
      'Saved notes',
      'Privacy and usage',
      'Danger zone',
    ])
    expect(screen.getByRole('tab', { name: 'General' })).toHaveAttribute('aria-selected', 'true')
    expect(container.firstElementChild).toHaveClass('r-page', 'r-page--wide')
  })

  it('shows on each tab exactly its own parts', async () => {
    vi.mocked(client.getCapabilities).mockResolvedValue({ pdf_reading: 'basic', local_ai: false, missing: [{ id: 'pdf', name: 'PDF reading', effect: 'PDF reading is basic.', how_to_add: 'Modify the install.' }] })
    render(<SettingsPage />)
    await waitFor(() => expect(partsOnScreen()).toEqual(['brief', 'desktop', 'parts']))
    const expected: Array<[string, string[]]> = [
      ['AI engines', ['engines', 'vault', 'filing']],
      ['Plugins and tools', ['plugins']],
      ['Appearance', ['appearance']],
      ['Bringing things in', ['extension', 'bring-in']],
      ['Saved notes', ['notes']],
      ['Privacy and usage', ['privacy', 'usage']],
      ['Danger zone', ['danger']],
    ]
    for (const [tab, parts] of expected) {
      openTab(tab)
      expect(partsOnScreen()).toEqual(parts)
    }
    // Coming back asks the service again which parts are missing, so the note appears a moment later.
    openTab('General')
    await waitFor(() => expect(partsOnScreen()).toEqual(['brief', 'desktop', 'parts']))
  })

  it('leaves a tab that has not been opened out of the document, and a part with nothing to keep when its tab is left', async () => {
    render(<SettingsPage />)
    await screen.findByLabelText('Brief time')
    for (const name of ['engines', 'plugins', 'appearance', 'extension', 'bring-in', 'vault', 'filing', 'notes', 'privacy', 'usage', 'danger']) expect(partNamed(name)).toBeNull()
    openTab('Privacy and usage')
    expect(partNamed('privacy')).not.toBeNull()
    openTab('General')
    expect(partNamed('privacy')).toBeNull()
    expect(partNamed('usage')).toBeNull()
    expect(partNamed('desktop')).not.toBeNull()
    openTab('Appearance')
    expect(partNamed('desktop')).toBeNull()
  })

  it('opens the tab that holds the part named in the address, and scrolls the part into view', async () => {
    const scroll = vi.fn()
    const original = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = scroll
    window.location.hash = '#/settings?section=bring-in'
    try {
      render(<SettingsPage />)
      expect(screen.getByRole('tab', { name: 'Bringing things in' })).toHaveAttribute('aria-selected', 'true')
      expect(partsOnScreen()).toEqual(['extension', 'bring-in'])
      await waitFor(() => expect(scroll).toHaveBeenCalled())
    } finally {
      Element.prototype.scrollIntoView = original
    }
  })

  it.each([
    ['engines', 'AI engines'],
    ['plugins', 'Plugins and tools'],
    ['plugin-slack', 'Plugins and tools'],
    ['plugin-raindrop', 'Plugins and tools'],
    ['extension', 'Bringing things in'],
    ['vault', 'AI engines'],
    ['filing', 'AI engines'],
    ['notes', 'Saved notes'],
    ['usage', 'Privacy and usage'],
    ['appearance', 'Appearance'],
    ['desktop', 'General'],
    ['danger', 'Danger zone'],
  ])('opens %s on the tab "%s"', (section, tab) => {
    window.location.hash = `#/settings?section=${section}`
    render(<SettingsPage />)
    expect(screen.getByRole('tab', { name: tab === 'Danger zone' ? /^Danger zone/ : tab })).toHaveAttribute('aria-selected', 'true')
  })

  it('moves to the tab of a part named by a link followed while the page is open', async () => {
    render(<SettingsPage />)
    expect(screen.getByRole('tab', { name: 'General' })).toHaveAttribute('aria-selected', 'true')
    act(() => {
      window.location.hash = '#/settings?section=notes'
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })
    await waitFor(() => expect(screen.getByRole('tab', { name: 'Saved notes' })).toHaveAttribute('aria-selected', 'true'))
    expect(partsOnScreen()).toEqual(['notes'])
  })

  it('opens General when the address names no part, or one that does not exist', () => {
    window.location.hash = '#/settings?section=nothing'
    render(<SettingsPage />)
    expect(screen.getByRole('tab', { name: 'General' })).toHaveAttribute('aria-selected', 'true')
  })

  it('keeps what was typed and not yet saved in the Daily brief, the Claude Code folder, and an engine key, when the reader comes back', async () => {
    render(<SettingsPage />)
    fireEvent.change(await screen.findByLabelText('Brief time'), { target: { value: '07:45' } })
    openTab('AI engines')
    await showEveryEngine()
    fireEvent.change(await screen.findByLabelText('API key for OpenAI'), { target: { value: SECRET } })
    fireEvent.change(await screen.findByLabelText('Folder in which Claude Code is opened'), { target: { value: 'D:/Unsaved' } })
    // On another tab the parts are hidden: they are not on screen, yet the typed text is still held.
    openTab('Privacy and usage')
    expect(partsOnScreen()).toEqual(['privacy', 'usage'])
    expect(screen.getByLabelText('Folder in which Claude Code is opened')).not.toBeVisible()
    openTab('General')
    expect(screen.getByLabelText('Brief time')).toHaveValue('07:45')
    openTab('AI engines')
    expect(screen.getByLabelText('API key for OpenAI')).toHaveValue(SECRET)
    expect(screen.getByLabelText('Folder in which Claude Code is opened')).toHaveValue('D:/Unsaved')
    expect(api.patchSettings).not.toHaveBeenCalled()
  })

  it('shows the loading error of the settings on every tab that needs them, and only there', async () => {
    api.loadSettings.mockRejectedValueOnce(new ApiError('Spyglass is not reachable. Check that the service is running, then try again.', { status: 0, kind: 'network', path: '/api/settings' }))
    render(<SettingsPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Spyglass is not reachable')
    // AI engines needs them for the default engine and the choice of which AI judges.
    openTab('AI engines')
    await screen.findByText('OpenRouter', { selector: '.rst-name' })
    expect(screen.getByRole('alert')).toHaveTextContent('Spyglass is not reachable')
    openTab('Appearance')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('Settings sections as rows that open', () => {
  afterEach(() => {
    window.location.hash = ''
  })

  /** The row of a section by its name, and whether it is open. */
  const row = (name: string) => screen.getByRole('button', { name })
  const isOpen = (name: string) => row(name).getAttribute('aria-expanded') === 'true'

  it('opens the first row of each tab on a first visit and leaves the others closed', async () => {
    render(<SettingsPage />)
    await screen.findByLabelText('Brief time')
    expect([isOpen('Daily brief'), isOpen('Spyglass on this computer')]).toEqual([true, false])
    const expected: Array<[string, string, string?]> = [
      ['Plugins and tools', 'Plugins and tools'],
      ['Appearance', 'Appearance'],
      ['Bringing things in', 'Browser extension (recommended)', 'Without installing anything'],
      ['Saved notes', 'Saved notes'],
      ['Privacy and usage', 'Privacy', 'Usage'],
    ]
    for (const [tab, first, second] of expected) {
      openTab(tab)
      expect(isOpen(first)).toBe(true)
      if (second) expect(isOpen(second)).toBe(false)
    }
  })

  it('keeps the engines as they were on the AI engines tab, with the Claude Code folder and Filing as closed rows below them', async () => {
    render(<SettingsPage />)
    openTab('AI engines')
    await showEveryEngine()
    // Rows of tabs left earlier stay in the page, hidden; they do not count here.
    const shownRows = () => Array.from(document.querySelectorAll('.r-srow')).filter((node) => !node.closest('[hidden]'))
    expect(shownRows()).toHaveLength(2)
    expect([isOpen('Claude Code folder'), isOpen('Filing')]).toEqual([false, false])
    expect(screen.getByRole('heading', { name: 'AI engines' }).closest('.r-section-heading')).not.toBeNull()
    openTab('Danger zone')
    expect(screen.getByRole('heading', { name: 'Danger zone' }).closest('.r-section-heading')).not.toBeNull()
    expect(shownRows()).toHaveLength(0)
  })

  it("gives each tab its own open-all icon, which changes only that tab's rows", async () => {
    const icons = () => screen.queryAllByRole('button', { name: /^(Open|Close) all sections$/ })
    render(<SettingsPage />)
    openTab('AI engines')
    await screen.findByRole('button', { name: 'Claude Code folder' })
    // Both rows of this tab are closed, so its icon opens them.
    expect(screen.getByRole('button', { name: 'Open all sections' })).toBeInTheDocument()
    openTab('General')
    await screen.findByLabelText('Brief time')
    // The AI engines tab stays in the page, hidden; only the icon of the tab in view shows.
    expect(icons()).toHaveLength(1)
    fireEvent.click(screen.getByRole('button', { name: 'Close all sections' }))
    expect(isOpen('Daily brief')).toBe(false)
    openTab('Bringing things in')
    expect(isOpen('Browser extension (recommended)')).toBe(true)
    openTab('AI engines')
    expect([isOpen('Claude Code folder'), isOpen('Filing')]).toEqual([false, false])
    // A tab with one row shows no icon.
    openTab('Plugins and tools')
    expect(icons()).toHaveLength(0)
  })

  it('remembers a folded row for the next visit', async () => {
    const first = render(<SettingsPage />)
    fireEvent.click(await screen.findByRole('button', { name: 'Daily brief' }))
    expect(isOpen('Daily brief')).toBe(false)
    first.unmount()
    render(<SettingsPage />)
    await screen.findByRole('button', { name: 'Daily brief' })
    expect(isOpen('Daily brief')).toBe(false)
  })

  it('opens a closed row and scrolls to it when the address names its part', async () => {
    const scroll = vi.fn()
    const original = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = scroll
    window.location.hash = '#/settings?section=filing'
    try {
      render(<SettingsPage />)
      await waitFor(() => expect(isOpen('Filing')).toBe(true))
      expect(screen.getByRole('tab', { name: 'AI engines' })).toHaveAttribute('aria-selected', 'true')
      await waitFor(() => expect(scroll).toHaveBeenCalled())
      expect(scroll.mock.contexts.at(-1)).toBe(row('Filing').closest('section'))
    } finally {
      Element.prototype.scrollIntoView = original
    }
  })

  it('opens a row the reader had folded when a link followed while the page is open points into it', async () => {
    render(<SettingsPage />)
    openTab('AI engines')
    await screen.findByRole('button', { name: 'Claude Code folder' })
    expect(isOpen('Claude Code folder')).toBe(false)
    act(() => {
      window.location.hash = '#/settings?section=vault'
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })
    await waitFor(() => expect(isOpen('Claude Code folder')).toBe(true))
  })

  it('opens the Plugins and tools row for a link to one connector, even when it was folded', async () => {
    window.location.hash = '#/settings?section=plugin-slack'
    window.localStorage.setItem('spyglass.sections', JSON.stringify({ 'settings-plugins': false }))
    render(<SettingsPage />)
    await waitFor(() => expect(isOpen('Plugins and tools')).toBe(true))
  })

  it('opens both rows of the Bringing things in tab for the link to the Send to Spyglass set-up', async () => {
    window.location.hash = '#/settings?section=bring-in'
    render(<SettingsPage />)
    await waitFor(() => expect(isOpen('Without installing anything')).toBe(true))
    expect(isOpen('Browser extension (recommended)')).toBe(true)
  })

  it('holds the Daily brief row open while a change is not saved, and after a save lets it close', async () => {
    render(<SettingsPage />)
    fireEvent.change(await screen.findByLabelText('Brief time'), { target: { value: '07:15' } })
    fireEvent.click(row('Daily brief'))
    expect(isOpen('Daily brief')).toBe(true)
    expect(row('Daily brief')).toHaveAttribute('aria-disabled', 'true')
    fireEvent.click(screen.getByRole('button', { name: 'Save brief settings' }))
    await screen.findByText(/Close and start Spyglass again/)
    await waitFor(() => expect(row('Daily brief')).not.toHaveAttribute('aria-disabled'))
    fireEvent.click(row('Daily brief'))
    expect(isOpen('Daily brief')).toBe(false)
  })

  it('holds the Claude Code folder row open after a failed save, because the failure must stay in sight', async () => {
    api.patchSettings.mockRejectedValueOnce(new ApiError('Spyglass hit an error while doing this. Try again; if it repeats, check the service log.', { status: 500, kind: 'http', path: '/api/settings' }))
    render(<SettingsPage />)
    openTab('AI engines')
    fireEvent.click(await screen.findByRole('button', { name: 'Claude Code folder' }))
    fireEvent.change(await screen.findByLabelText('Folder in which Claude Code is opened'), { target: { value: 'D:/Notes' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save folder' }))
    expect(await screen.findByText(/Spyglass hit an error/)).toBeVisible()
    fireEvent.click(row('Claude Code folder'))
    expect(isOpen('Claude Code folder')).toBe(true)
  })

  it('opens the Usage row when the usage cannot be read, so the error is not hidden', async () => {
    render(<SettingsPage />)
    openTab('Privacy and usage')
    expect(isOpen('Usage')).toBe(false)
    // The usage load has no mock in this file, so it fails with a network error that shows in the row.
    await waitFor(() => expect(isOpen('Usage')).toBe(true))
  })
})

/** The engine cards the reader can see (the card that adds a custom server is not an engine). */
const visibleEngines = () => Array.from(document.querySelectorAll('.rst-card:not(.rst-card--add)')).filter((card) => !card.closest('[hidden]'))

/** The names on the engine cards, in the order the page shows them. */
const cardNames = () => visibleEngines().map((card) => card.querySelector('.rst-name')?.textContent)

describe('The list of AI engines', () => {
  /** Nine engines, the last two set up. */
  function nine(): EngineRow[] {
    return [
      ...[1, 2, 3, 4, 5, 6, 7].map((n) => engine({ id: `e${n}`, label: `Engine ${n}`, available: false, reason: 'Not set up.', models: [] })),
      engine({ id: 'e8', label: 'Engine Eight' }),
      engine({ id: 'e9', label: 'Engine Nine' }),
    ]
  }

  it('lists every engine at once, the set-up ones first, with no fold', async () => {
    api.loadEngines.mockResolvedValue(nine())
    render(<SettingsPage />)
    openTab('AI engines')
    expect(await screen.findByText('Engine Eight', { selector: '.rst-name' })).toBeInTheDocument()
    expect(visibleEngines()).toHaveLength(9)
    expect(cardNames().slice(0, 3)).toEqual(['Engine Eight', 'Engine Nine', 'Engine 1'])
    expect(screen.queryByRole('button', { name: /not set up/i })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'AI engines' }).parentElement).toHaveTextContent('2 of 9 set up')
  })

  it('shows the whole list when none is set up, and says so in the block at the top, and when all are', async () => {
    api.loadEngines.mockResolvedValue(nine().map((entry) => ({ ...entry, available: false })))
    const none = render(<SettingsPage />)
    openTab('AI engines')
    expect(await screen.findByText('Engine Eight', { selector: '.rst-name' })).toBeInTheDocument()
    expect(visibleEngines()).toHaveLength(9)
    expect(screen.getByText('No AI engine is set up yet. Set one up below.')).toBeInTheDocument()
    none.unmount()

    api.loadEngines.mockResolvedValue(nine().map((entry) => ({ ...entry, available: true })))
    render(<SettingsPage />)
    openTab('AI engines')
    expect(await screen.findByText('Engine Eight', { selector: '.rst-name' })).toBeInTheDocument()
    expect(visibleEngines()).toHaveLength(9)
    expect(screen.queryByText('No AI engine is set up yet. Set one up below.')).not.toBeInTheDocument()
  })

  it('keeps an engine the reader switches off where it was, with its note and the focus', async () => {
    api.loadEngines.mockResolvedValue([
      engine({ id: 'e1', label: 'Engine One', available: false, reason: 'Not set up.', models: [] }),
      engine({ id: 'claude_code', label: 'Claude Code', kind: 'cli', available: true, enabled: true, models: [] }),
    ])
    // Switched off, the command-line engine is no longer available, which would sort it last.
    api.configureEngine.mockImplementation(async (id: string, change: { enabled?: boolean }) => ({
      ...engine({ id, label: 'Claude Code', kind: 'cli', models: [] }),
      enabled: change.enabled,
      available: change.enabled === true,
    }))
    render(<SettingsPage />)
    openTab('AI engines')
    const toggle = await screen.findByRole('switch', { name: 'Use Claude Code' })
    expect(cardNames()).toEqual(['Claude Code', 'Engine One'])
    toggle.focus()
    fireEvent.click(toggle)
    expect(await screen.findByText('Switched off.')).toBeVisible()
    expect(toggle).toBeVisible()
    expect(document.activeElement).toBe(toggle)
    expect(cardNames()).toEqual(['Claude Code', 'Engine One'])
  })

  it('keeps a custom server the reader added in the list when its server is down, with its address and its removal', async () => {
    api.loadEngines.mockResolvedValue([
      engine({ id: 'e1', label: 'Engine One' }),
      engine({ id: 'custom-x', label: 'Lab box', kind: 'custom', custom: true, available: false, reason: 'The server did not answer.', models: [], base_url: 'http://10.0.0.5/v1' }),
    ])
    render(<SettingsPage />)
    openTab('AI engines')
    expect(await screen.findByText('Lab box', { selector: '.rst-name' })).toBeInTheDocument()
    expect(within(cardOf('Lab box')).getByLabelText('Server address for Lab box')).toHaveValue('http://10.0.0.5/v1')
    expect(within(cardOf('Lab box')).getByText('The server did not answer.')).toBeInTheDocument()
    expect(within(cardOf('Lab box')).getByRole('button', { name: 'Remove server' })).toBeInTheDocument()
  })
})

describe('helpers', () => {
  it('validates the brief fields', () => {
    expect(validateBrief({ time: '06:30', zone: '', hours: '2' }, [])).toEqual({})
    expect(validateBrief({ time: '25:00', zone: 'x', hours: 'abc' }, ['Europe/Amsterdam'])).toHaveProperty('time')
    expect(validateBrief({ time: '06:30', zone: 'Europe/Amsterdam', hours: '30' }, ['Europe/Amsterdam']).hours).toBeDefined()
  })

  it('validates the vault folder', () => {
    expect(validateVault({ vault: 'C:/Vault' })).toEqual({})
    expect(validateVault({ vault: '  ' }).vault).toBeDefined()
  })

  it('makes a safe id from a server name', () => {
    expect(slugify('  Office Box #2 ')).toBe('office-box-2')
    expect(slugify('***')).toBe('')
  })
})
