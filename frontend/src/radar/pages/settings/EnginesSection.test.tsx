// Tests for the AI engines tab as the owner chose it: the block "Which AI does what" at the top, then
// three named groups with one card of one line per engine, set-up engines first, and no fold.
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { EngineRow } from './api'
import { EnginesSection, type EnginesSectionProps } from './EnginesSection'

const api = vi.hoisted(() => ({ configureEngine: vi.fn(), removeEngine: vi.fn(), patchSettings: vi.fn() }))
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...api }))

function engine(over: Partial<EngineRow> & { id: string; label: string }): EngineRow {
  return { kind: 'api', available: false, reason: 'No API key set.', models: [], default_model: null, enabled: false, needs_key: true, has_key: false, key_source: null, base_url: null, custom: false, ...over }
}

/** The nine engines of the service, in its order, with only Claude Code set up. */
function nine(): EngineRow[] {
  const program = { kind: 'cli', needs_key: false, reason: 'Switched off' }
  const server = { kind: 'local', needs_key: false, reason: 'No local server is running.' }
  return [
    engine({ id: 'openrouter', label: 'OpenRouter', can_judge: true }),
    engine({ id: 'anthropic', label: 'Claude API' }),
    engine({ id: 'openai', label: 'OpenAI API' }),
    engine({ id: 'gemini', label: 'Google Gemini API', can_judge: true }),
    engine({ id: 'claude_code', label: 'Claude Code (your subscription)', ...program, available: true, reason: null, enabled: true, can_judge: true, models: [{ id: 'sonnet', label: 'Claude Sonnet (latest)' }, { id: 'opus', label: 'Claude Opus' }], default_model: 'sonnet' }),
    engine({ id: 'antigravity', label: 'Antigravity (your Google plan)', ...program, can_judge: true }),
    engine({ id: 'codex_cli', label: 'Codex CLI (your ChatGPT plan)', ...program }),
    engine({ id: 'lmstudio', label: 'LM Studio (this computer)', ...server, base_url: 'http://localhost:1234/v1' }),
    engine({ id: 'ollama', label: 'Ollama (this computer)', ...server, base_url: 'http://localhost:11434/v1' }),
  ]
}

const SETTINGS = { radar_llm_provider: 'openrouter', radar_llm_fallback: 'gemini', assist_default_engine: 'claude_code', assist_default_model: 'sonnet' }

function show(over: Partial<EnginesSectionProps> = {}) {
  const props: EnginesSectionProps = {
    engines: nine(),
    loading: false,
    error: null,
    onRetry: vi.fn(),
    onEngines: vi.fn(),
    savedDefault: { engine: 'claude_code', model: 'sonnet' },
    onDefaultSaved: vi.fn(),
    settings: SETTINGS,
    onSettingsSaved: vi.fn(),
    ...over,
  }
  return { ...render(<EnginesSection {...props} />), props }
}

/** The block at the top, and one of its two rows by the job it names. */
const block = () => screen.getByRole('region', { name: 'Which AI does what' })
const row = (job: 'The assistant' | 'The daily judging') => within(block()).getByText(job).closest('.rst-who__row') as HTMLElement
/** The cards of one group, by the group's heading, as the names they show. */
const group = (title: string) => screen.getByRole('heading', { name: title }).closest('.rst-group') as HTMLElement
const namesIn = (title: string) => within(group(title)).queryAllByText(/./, { selector: '.rst-card .rst-name' }).map((name) => name.textContent)
const card = (name: string) => screen.getByText(name, { selector: '.rst-name' }).closest('.rst-card') as HTMLElement

beforeEach(() => {
  vi.clearAllMocks()
  window.history.replaceState(null, '', '/#/settings?section=engines')
  api.patchSettings.mockImplementation(async (change: Record<string, unknown>) => ({ ...SETTINGS, ...change }))
})
afterEach(() => window.history.replaceState(null, '', '/'))

describe('the block "Which AI does what"', () => {
  it('says which engine and model the assistant uses, and which AI judges first and which comes next', () => {
    show()
    expect(within(row('The assistant')).getByText('Claude Code')).toBeInTheDocument()
    expect(within(row('The assistant')).getByText('Claude Sonnet (latest)')).toBeInTheDocument()
    expect(within(row('The daily judging')).getByText('OpenRouter')).toBeInTheDocument()
    expect(within(row('The daily judging')).getByText('then 1. Google Gemini API')).toBeInTheDocument()
    // The first choice has no key, so the row says that it does not work now.
    expect(within(row('The daily judging')).getByText('Not available now: No API key set.')).toBeInTheDocument()
  })

  it('opens the help item about the two jobs from the question mark of each row', () => {
    show()
    const helps = within(block()).getAllByRole('button', { name: 'What is this?' })
    expect(helps).toHaveLength(2)
    act(() => fireEvent.click(helps[1]))
    expect(window.location.hash).toBe('#/help/what-the-ai-does')
  })

  it('changes the assistant’s engine and model with Change, as Default engine and Default model did', async () => {
    const { props } = show()
    const change = within(row('The assistant')).getByRole('button', { name: 'Change the assistant’s engine' })
    expect(change).toHaveAttribute('aria-expanded', 'false')
    fireEvent.click(change)
    expect(change).toHaveAttribute('aria-expanded', 'true')
    fireEvent.change(screen.getByLabelText('Default model'), { target: { value: 'opus' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save default' }))
    await waitFor(() => expect(api.patchSettings).toHaveBeenCalledWith({ assist_default_engine: 'claude_code', assist_default_model: 'opus' }))
    await waitFor(() => expect(props.onDefaultSaved).toHaveBeenCalledWith({ engine: 'claude_code', model: 'opus' }))
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(screen.queryByLabelText('Default model')).not.toBeInTheDocument()
  })

  it('changes the first choice and the "then try" list of the daily judging with Change', async () => {
    const { props } = show()
    fireEvent.click(within(row('The daily judging')).getByRole('button', { name: 'Change the daily judging' }))
    expect(screen.getByText('If the first is out of credit, at its limit or not signed in, the next is used.', { selector: 'p' })).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('First choice'), { target: { value: 'claude_code' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save choices' }))
    await waitFor(() => expect(api.patchSettings).toHaveBeenCalledWith({ radar_llm_provider: 'claude_code', radar_llm_fallback: 'gemini' }))
    await waitFor(() => expect(props.onSettingsSaved).toHaveBeenCalled())
  })

  it('leaves the judging row out for a service that does not report the setting', () => {
    show({ settings: { vault_path: 'C:/Vault' } })
    expect(within(block()).queryByText('The daily judging')).not.toBeInTheDocument()
    expect(within(block()).getByText('The assistant')).toBeInTheDocument()
  })
})

describe('the engines in three groups', () => {
  it('has the three groups with exactly their names, each engine once, and the set-up ones first', () => {
    show()
    expect(screen.getAllByRole('heading', { level: 3 }).map((heading) => heading.textContent)).toEqual(['API Keys (Pay as you go)', 'Cloud AI Subscriptions', 'Local Servers'])
    expect(namesIn('API Keys (Pay as you go)')).toEqual(['OpenRouter', 'Claude API', 'OpenAI API', 'Google Gemini API'])
    expect(namesIn('Cloud AI Subscriptions')).toEqual(['Claude Code', 'Antigravity', 'Codex CLI'])
    expect(namesIn('Local Servers')).toEqual(['LM Studio', 'Ollama'])
    expect(within(group('Local Servers')).getByRole('button', { name: 'Add a custom server' })).toBeInTheDocument()
  })

  it('moves an engine that is set up to the top of its group', () => {
    show({ engines: nine().map((entry) => (entry.id === 'gemini' ? { ...entry, available: true, reason: null, has_key: true } : entry)) })
    expect(namesIn('API Keys (Pay as you go)')).toEqual(['Google Gemini API', 'OpenRouter', 'Claude API', 'OpenAI API'])
  })

  it('shows every engine at once: no fold, and the count of the set-up ones beside the heading', () => {
    show()
    expect(screen.queryByRole('button', { name: /not set up/i })).not.toBeInTheDocument()
    expect(document.querySelectorAll('.rst-card:not(.rst-card--add)')).toHaveLength(9)
    for (const entry of document.querySelectorAll('.rst-card')) expect(entry.closest('[hidden]')).toBeNull()
    expect(screen.getByText('1 of 9 set up')).toBeInTheDocument()
  })

  it('puts the tile, the name, the state, "Can judge" and the control of an engine on its card', () => {
    show()
    const openrouter = card('OpenRouter')
    expect(openrouter.querySelector('.rst-tile img.rst-tile__img')).not.toBeNull()
    expect(openrouter.querySelector('.rst-tile')?.getAttribute('style')).toContain('--rst-engine-openrouter')
    expect(within(openrouter).getByText('Not configured')).toBeInTheDocument()
    expect(within(openrouter).getByText('Can judge')).toBeInTheDocument()
    const key = within(openrouter).getByLabelText('API key for OpenRouter')
    expect(key).toHaveAttribute('placeholder', 'Paste the key')
    expect(key).toHaveAttribute('type', 'password')
    expect(within(openrouter).getByRole('button', { name: 'Save key' })).toBeDisabled()

    const claudeCode = card('Claude Code')
    expect(within(claudeCode).getByText('Available')).toBeInTheDocument()
    expect(within(claudeCode).getByText('your subscription')).toBeInTheDocument()
    expect(within(claudeCode).getByRole('switch', { name: 'Use Claude Code (your subscription)' })).toHaveAttribute('aria-checked', 'true')
    expect(within(card('Codex CLI')).queryByText('Can judge')).not.toBeInTheDocument()

    expect(within(card('LM Studio')).getByLabelText('Server address for LM Studio (this computer)')).toHaveValue('http://localhost:1234/v1')
    // The owner's own file ('image') on eight tiles, and Gemini's mark from the icon set ('mark').
    const kind = (tile: Element) => (tile.querySelector('img') ? 'image' : tile.querySelector('svg') ? 'mark' : tile.textContent)
    const tiles = Array.from(document.querySelectorAll('.rst-card:not(.rst-card--add) .rst-tile')).map(kind)
    expect(tiles).toEqual(['image', 'image', 'image', 'mark', 'image', 'image', 'image', 'image', 'image'])
  })

  it('keeps the long explanations behind the info icon of each card', () => {
    show()
    const info = within(card('Claude Code')).getByRole('img', { name: /^About Claude Code:/ })
    expect(info.getAttribute('aria-label')).toContain('Uses the program and sign-in already on this computer, for your personal use only.')
    expect(info).toHaveAttribute('tabindex', '0')
    expect(screen.queryByText('Uses the program and sign-in already on this computer, for your personal use only.', { selector: 'p, span:not(.r-tip__bubble)' })).not.toBeInTheDocument()
  })

  it('adds a second line only where it matters', () => {
    show()
    expect(within(card('OpenRouter')).getByText('The daily judging uses it first, but it does not work now: No API key set.')).toHaveClass('rst-card__hint--bad')
    expect(within(card('Google Gemini API')).getByText('The daily judging tries it when the first fails, but it does not work now: No API key set.')).toBeInTheDocument()
    expect(within(card('LM Studio')).getByText('No local server is running.')).toBeInTheDocument()
    for (const name of ['Claude API', 'OpenAI API', 'Claude Code', 'Antigravity', 'Codex CLI']) expect(card(name).querySelector('.rst-card__hint'), name).toBeNull()
  })

  it('lists every engine and says in the block that none is set up, when none is', () => {
    show({ engines: nine().map((entry) => ({ ...entry, available: false, reason: entry.reason ?? 'Switched off', enabled: false })) })
    expect(document.querySelectorAll('.rst-card:not(.rst-card--add)')).toHaveLength(9)
    expect(within(block()).getByText('No AI engine is set up yet. Set one up below.')).toBeInTheDocument()
    expect(within(row('The assistant')).getByText('None is set up yet.')).toBeInTheDocument()
    expect(within(row('The assistant')).queryByRole('button', { name: /^Change/ })).not.toBeInTheDocument()
    expect(within(row('The daily judging')).getByText('None is set up yet.')).toBeInTheDocument()
    expect(screen.getByText('0 of 9 set up')).toBeInTheDocument()
  })

  it('shows a program this version holds back with a switch that cannot be used, a badge that says so, and the reason', () => {
    const reason = 'Not available in this version of Spyglass. Codex can read files on this computer, and Spyglass cannot switch that off yet.'
    show({ engines: nine().map((entry) => (entry.id === 'codex_cli' ? { ...entry, supported: false, enabled: false, reason } : entry)) })
    const codex = card('Codex CLI')
    const toggle = within(codex).getByRole('switch', { name: 'Use Codex CLI (your ChatGPT plan)' })
    expect(toggle).toBeDisabled()
    expect(toggle).toHaveAttribute('aria-checked', 'false')
    expect(within(codex).getByText('Not available yet')).toBeInTheDocument()
    expect(within(codex).queryByText('Not configured')).toBeNull()
    expect(within(codex).getByText(reason)).toBeInTheDocument()
    fireEvent.click(toggle)
    expect(api.configureEngine).not.toHaveBeenCalled()
  })

  it('leaves the switch off and shows the reason when the service refuses to switch a program on', async () => {
    api.configureEngine.mockRejectedValue(new Error('The agy command was not found on this computer.'))
    const { props } = show()
    const toggle = within(card('Antigravity')).getByRole('switch', { name: 'Use Antigravity (your Google plan)' })
    fireEvent.click(toggle)
    expect(await within(card('Antigravity')).findByText('The agy command was not found on this computer.')).toBeInTheDocument()
    expect(within(card('Antigravity')).queryByText('Switched on.')).toBeNull()
    expect(toggle).toHaveAttribute('aria-checked', 'false')
    expect(props.onEngines).not.toHaveBeenCalled()
  })

  it('keeps a card where it was, with the focus, after the reader switches its engine off', async () => {
    // Codex CLI is the one program set up, so it is listed first among the subscriptions.
    const start = nine().map((entry) => {
      if (entry.id === 'codex_cli') return { ...entry, available: true, reason: null, enabled: true }
      return entry.id === 'claude_code' ? { ...entry, available: false, reason: 'Switched off', enabled: false } : entry
    })
    api.configureEngine.mockImplementation(async (id: string, change: { enabled?: boolean }) => ({ ...start.find((entry) => entry.id === id), enabled: change.enabled, available: change.enabled === true, reason: 'Switched off' }))
    let engines = start
    const onEngines = vi.fn((next: EngineRow[]) => {
      engines = next
    })
    const { rerender, props } = show({ engines: start, onEngines })
    expect(namesIn('Cloud AI Subscriptions')).toEqual(['Codex CLI', 'Claude Code', 'Antigravity'])
    const toggle = within(card('Codex CLI')).getByRole('switch', { name: 'Use Codex CLI (your ChatGPT plan)' })
    toggle.focus()
    fireEvent.click(toggle)
    await waitFor(() => expect(onEngines).toHaveBeenCalled())
    rerender(<EnginesSection {...props} engines={engines} />)
    expect(await within(card('Codex CLI')).findByText('Switched off.')).toBeInTheDocument()
    expect(within(card('Codex CLI')).getByText('Not configured')).toBeInTheDocument()
    // Switched off, it would sort last; it stays where the reader's hand is until the next visit.
    expect(namesIn('Cloud AI Subscriptions')).toEqual(['Codex CLI', 'Claude Code', 'Antigravity'])
    expect(document.activeElement).toBe(toggle)
  })

  it('shows the loading state and a loading error with a way to try again', () => {
    const { unmount } = show({ engines: null, loading: true })
    expect(screen.getByLabelText('Loading the AI engines')).toHaveAttribute('aria-busy', 'true')
    unmount()
    const onRetry = vi.fn()
    show({ engines: null, error: 'Spyglass is not reachable.', onRetry })
    expect(screen.getByRole('alert')).toHaveTextContent('Spyglass is not reachable.')
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(onRetry).toHaveBeenCalled()
  })
})
