// Tests for the page assistant's panel: its title and scope lines, the conversation with its steps,
// proposals as chips with a counted button, locked applied proposals, attached files, the no-engine
// block, and the signal that tells the page beside it to load again. The service is a fake.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import { aMessage, aProposal, aStep, aThread, json, serveAgents, sse } from './agentTestKit'
import { NO_AGENT_TEXT, PageAgentPanel } from './PageAgentPanel'
import { openPageAgentWith, resetPageAgentState } from './pageAgentStore'
import * as signal from './pageSignal'

beforeEach(() => {
  resetPageAgentState()
  window.history.replaceState(null, '', '/#/profile')
})

afterEach(() => {
  cleanup()
  setFetchForTesting(null)
  vi.restoreAllMocks()
})

const box = () => screen.getByLabelText('Message the assistant')

/** Type a message and send it with Enter, as a reader would. */
function say(text: string) {
  fireEvent.change(box(), { target: { value: text } })
  fireEvent.keyDown(box(), { key: 'Enter' })
}

describe('PageAgentPanel header', () => {
  it.each([
    ['profile', 'Profile', false],
    ['sources', 'Sources', true],
    ['settings', 'Settings', false],
  ] as const)('says what it is for on the %s page and that it changes that page only', async (page, name, readsProfile) => {
    serveAgents({ thread: aThread(page) })
    render(<PageAgentPanel page={page} />)
    expect(screen.getByRole('heading', { name: 'Assistant' })).toBeInTheDocument()
    expect(screen.getByText(`For the ${name} page`)).toBeInTheDocument()
    const scope = screen.getByText('Changes this page only.').closest('p') as HTMLElement
    expect(scope).toHaveTextContent(`It uses the actions of ${name} and nothing else.`)
    expect(scope.textContent?.includes('It may read your profile.')).toBe(readsProfile)
    await screen.findByLabelText('Message the assistant')
  })

  it('says in one sentence that a page without an agent has no assistant yet, and offers no composer', () => {
    serveAgents()
    render(<PageAgentPanel page="papers" />)
    expect(screen.getByText(NO_AGENT_TEXT)).toBeInTheDocument()
    expect(NO_AGENT_TEXT).toBe('This page has no assistant yet.')
    expect(screen.queryByLabelText('Message the assistant')).toBeNull()
    expect(screen.queryByText('Changes this page only.')).toBeNull()
  })
})

describe('PageAgentPanel conversation', () => {
  it('shows the stored conversation with its steps as a list with ticks', async () => {
    serveAgents({
      thread: aThread('sources', [
        aMessage({ id: 1, role: 'user', content: 'https://www.theguardian.com/environment' }),
        aMessage({ id: 2, content: 'You asked for this page directly, so I added it.', steps: [aStep({ label: 'Found the feed of this page' }), aStep()] }),
      ]),
    })
    render(<PageAgentPanel page="sources" />)
    expect(await screen.findByText('You asked for this page directly, so I added it.')).toBeInTheDocument()
    const list = screen.getByRole('list', { name: 'What the assistant did' })
    const rows = within(list).getAllByRole('listitem')
    expect(rows).toHaveLength(2)
    expect(rows[1]).toHaveTextContent('Added the feed')
    expect(rows[1]).toHaveTextContent('Environment | The Guardian')
    expect(rows[1].querySelector('svg')).not.toBeNull()
  })

  it('shows a refused step in the neutral style with its reason', async () => {
    serveAgents({
      thread: aThread('sources', [aMessage({ steps: [aStep({ label: 'Could not read the page', detail: 'The site refused automated visits.', ok: false, refused: true, writes: false })] })]),
    })
    render(<PageAgentPanel page="sources" />)
    const row = (await screen.findByText('Could not read the page')).closest('li') as HTMLElement
    expect(row).toHaveClass('r-steps__item--refused')
    expect(row).toHaveTextContent('The site refused automated visits.')
    expect(row).toHaveTextContent('Not done.')
  })

  it('sends a message, streams the answer with its steps, and keeps focus in the composer', async () => {
    const service = serveAgents({
      thread: aThread('profile'),
      messages: () => sse([{ type: 'step', step: aStep({ label: 'Wrote the text about you', detail: null, writes: false }) }, { type: 'delta', text: 'I wrote it. ' }, { type: 'delta', text: 'Tell me what to correct.' }, { type: 'done', message_id: 9 }]),
    })
    render(<PageAgentPanel page="profile" />)
    await screen.findByRole('button', { name: 'Help me set up my profile.' })
    box().focus()
    say('I run a small company.')
    expect(await screen.findByText('I wrote it. Tell me what to correct.')).toBeInTheDocument()
    expect(screen.getByText('I run a small company.')).toBeInTheDocument()
    expect(screen.getByText('Wrote the text about you')).toBeInTheDocument()
    expect(service.lastMessage()).toEqual({ content: 'I run a small company.', attachment_ids: [] })
    expect(box()).toHaveFocus()
    expect(box()).toHaveValue('')
  })

  it('shows a stream error as a sentence in the answer', async () => {
    serveAgents({ messages: () => sse([{ type: 'error', message: 'The engine stopped responding.' }]) })
    render(<PageAgentPanel page="profile" />)
    await screen.findByLabelText('Message the assistant')
    say('hello')
    expect(await screen.findByText('The engine stopped responding.')).toBeInTheDocument()
  })

  it('sends the first message queued by the set-up page for the reader, once', async () => {
    const service = serveAgents()
    act(() => openPageAgentWith('profile', 'Help me set up my profile.'))
    render(<PageAgentPanel page="profile" />)
    expect(await screen.findByText('Help me set up my profile.', { selector: 'p' })).toBeInTheDocument()
    expect(service.lastMessage()).toEqual({ content: 'Help me set up my profile.', attachment_ids: [] })
    expect(service.calls.filter((call) => call.endsWith('/messages'))).toHaveLength(1)
  })

  it('shows the no-assistant block with a button to Settings when no AI engine is set up', async () => {
    serveAgents({ messages: () => json({ detail: 'No AI engine is set up. Add one in Settings.' }, 409) })
    render(<PageAgentPanel page="profile" />)
    await screen.findByLabelText('Message the assistant')
    say('hello')
    expect(await screen.findByText('No assistant is set up yet')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Open Settings' }))
    expect(window.location.hash).toBe('#/settings?section=engines')
    // The question did not reach an agent, so it is taken back.
    expect(screen.queryByText('hello')).toBeNull()
  })
})

describe('PageAgentPanel proposals', () => {
  const withProposal = (over = {}) =>
    serveAgents({ thread: aThread('sources', [aMessage({ content: 'Select what to follow.', proposal: aProposal(over) })]) })

  it('shows groups of chips, pressed as suggested, and a button that names the count', async () => {
    withProposal()
    render(<PageAgentPanel page="sources" />)
    const feeds = await screen.findByRole('group', { name: 'Feeds to read' })
    expect(within(feeds).getByRole('button', { name: 'FDA press announcements' })).toHaveAttribute('aria-pressed', 'true')
    expect(within(feeds).getByRole('button', { name: 'FDA medical device recalls' })).toHaveAttribute('aria-pressed', 'false')
    expect(within(screen.getByRole('group', { name: 'Subjects to watch' })).getByRole('button', { name: '510(k) clearance' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Add to the watch list (2)' })).toBeEnabled()
  })

  it('switches a chip on and off and the count follows', async () => {
    withProposal()
    render(<PageAgentPanel page="sources" />)
    const chip = await screen.findByRole('button', { name: 'FDA medical device recalls' })
    fireEvent.click(chip)
    expect(chip).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Add to the watch list (3)' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'FDA press announcements' }))
    fireEvent.click(screen.getByRole('button', { name: '510(k) clearance' }))
    fireEvent.click(chip)
    expect(screen.getByRole('button', { name: 'Add to the watch list (0)' })).toBeDisabled()
  })

  it('applies only the chosen indexes, then locks the chips and shows the steps, with no button', async () => {
    const seen: number[][] = []
    const service = serveAgents({
      thread: aThread('sources', [aMessage({ content: 'Select what to follow.', proposal: aProposal() })]),
      apply: (selected) => {
        seen.push(selected)
        return { applied: true, steps: [aStep({ label: 'Added 2 feeds', detail: 'FDA press announcements' })], message: 'The feeds are in the list.' }
      },
    })
    render(<PageAgentPanel page="sources" />)
    fireEvent.click(await screen.findByRole('button', { name: 'FDA medical device recalls' }))
    fireEvent.click(screen.getByRole('button', { name: '510(k) clearance' }))
    fireEvent.click(screen.getByRole('button', { name: 'Add to the watch list (2)' }))
    expect(await screen.findByText('Added 2 feeds')).toBeInTheDocument()
    expect(seen).toEqual([[0, 1]])
    expect(service.calls).toContain('POST /agents/proposals/7/apply')
    expect(screen.queryByRole('button', { name: /Add to the watch list/ })).toBeNull()
    expect(screen.getByRole('button', { name: 'FDA press announcements' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'FDA medical device recalls' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByText('The feeds are in the list.')).toBeInTheDocument()
  })

  it('shows an already applied proposal locked with its applied steps and no button', async () => {
    withProposal({ applied: true, applied_steps: [aStep({ label: 'Added 1 feed', detail: 'FDA press announcements' })] })
    render(<PageAgentPanel page="sources" />)
    expect(await screen.findByText('Added 1 feed')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Add to the watch list/ })).toBeNull()
    for (const chip of within(screen.getByRole('group', { name: 'Feeds to read' })).getAllByRole('button')) expect(chip).toBeDisabled()
  })

  it('keeps the proposal open and shows the sentence when applying fails', async () => {
    serveAgents({ thread: aThread('sources', [aMessage({ proposal: aProposal() })]) })
    setFetchForTesting(async (url) => {
      if (url.endsWith('/thread')) return json(aThread('sources', [aMessage({ proposal: aProposal() })]))
      return json({ detail: 'That feed could not be added right now.' }, 422)
    })
    render(<PageAgentPanel page="sources" />)
    fireEvent.click(await screen.findByRole('button', { name: 'Add to the watch list (2)' }))
    expect(await screen.findByText('That feed could not be added right now.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add to the watch list (2)' })).toBeEnabled()
  })
})

describe('PageAgentPanel attachments', () => {
  const file = () => new File(['x'], 'report.pdf', { type: 'application/pdf' })
  const chooser = () => screen.getByLabelText('Choose a file to attach')

  it('uploads the file, shows its name as a pill, and sends its id with the message', async () => {
    const service = serveAgents({ thread: aThread('sources') })
    render(<PageAgentPanel page="sources" />)
    await screen.findByRole('button', { name: 'Attach a file' })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Attach a file' })).toBeEnabled())
    fireEvent.change(chooser(), { target: { files: [file()] } })
    expect(await screen.findByText('report.pdf')).toBeInTheDocument()
    expect(service.calls).toContain('POST /agents/threads/5/attachments')
    say('What should I watch from this?')
    await waitFor(() => expect(service.lastMessage()).toEqual({ content: 'What should I watch from this?', attachment_ids: [21] }))
    // The pill moved from above the composer into the message.
    expect(screen.getAllByText('report.pdf')).toHaveLength(1)
    expect(screen.getByText('report.pdf').closest('.r-msg--user')).not.toBeNull()
  })

  it('shows the sentence the service returned when it refuses the file', async () => {
    serveAgents({ thread: aThread('sources'), attach: () => json({ detail: 'That file is too large. The limit is 5 MB.' }, 413) })
    render(<PageAgentPanel page="sources" />)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Attach a file' })).toBeEnabled())
    fireEvent.change(chooser(), { target: { files: [file()] } })
    expect(await screen.findByRole('alert')).toHaveTextContent('That file is too large. The limit is 5 MB.')
    expect(screen.queryByText('report.pdf')).toBeNull()
  })
})

describe('PageAgentPanel and the page beside it', () => {
  it('announces the page changed after a step that writes, and after an applied proposal', async () => {
    const notify = vi.spyOn(signal, 'notifyPageChanged')
    serveAgents({
      thread: aThread('sources', [aMessage({ proposal: aProposal() })]),
      messages: () => sse([{ type: 'step', step: aStep() }, { type: 'done', message_id: 9 }]),
    })
    render(<PageAgentPanel page="sources" />)
    await screen.findByRole('button', { name: 'Add to the watch list (2)' })
    say('add it')
    await waitFor(() => expect(notify).toHaveBeenCalledWith('sources'))
    notify.mockClear()
    fireEvent.click(screen.getByRole('button', { name: 'Add to the watch list (2)' }))
    await waitFor(() => expect(notify).toHaveBeenCalledWith('sources'))
  })

  it('does not announce a change after a step that writes nothing', async () => {
    const notify = vi.spyOn(signal, 'notifyPageChanged')
    serveAgents({ messages: () => sse([{ type: 'step', step: aStep({ writes: false, label: 'Read your profile' }) }, { type: 'done', message_id: 9 }]) })
    render(<PageAgentPanel page="profile" />)
    await screen.findByLabelText('Message the assistant')
    say('hello')
    await screen.findByText('Read your profile')
    expect(notify).not.toHaveBeenCalled()
  })
})
