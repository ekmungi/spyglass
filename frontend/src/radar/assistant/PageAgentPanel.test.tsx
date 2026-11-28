// Tests for the page assistant's panel: its title and scope lines, the conversation with its steps,
// proposals as chips with a counted button, locked applied proposals, attached files, the no-engine
// block, and the signal that tells the page beside it to load again. The service is a fake.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import { aMessage, aProposal, aStep, aThread, json, openStream, serveAgents, sse } from './agentTestKit'
import { LOOKUP_SLOW_AFTER_MS, NO_AGENT_TEXT, PageAgentPanel } from './PageAgentPanel'
import { getPageAgentState, openPageAgentFresh, openPageAgentWith, resetPageAgentState } from './pageAgentStore'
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

/** The set-up state of a reader who has introduced themselves and chosen areas, but no sources yet. */
const WITH_AREAS = { assistant_engine: true, judging_engine: true, introduced: true, areas: true, profile: true, sources: false, ready: false, missing: ['sources'] }

describe('the opening of an empty panel', () => {
  it('offers a review, and never the introduction, on a profile that already has a text', async () => {
    serveAgents({ thread: aThread('profile'), setup: () => WITH_AREAS })
    window.history.replaceState(null, '', '/#/profile')
    render(<PageAgentPanel page="profile" />)
    expect(await screen.findByRole('button', { name: 'How would you improve my profile?' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Help me introduce myself.' })).toBeNull()
  })
})

describe('PageAgentPanel header', () => {
  it.each([
    ['profile', 'Profile', false],
    ['sources', 'Following', true],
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
    await screen.findByRole('button', { name: 'Help me introduce myself.' })
    box().focus()
    say('I run a small company.')
    expect(await screen.findByText('I wrote it. Tell me what to correct.')).toBeInTheDocument()
    expect(screen.getByText('I run a small company.')).toBeInTheDocument()
    expect(screen.getByText('Wrote the text about you')).toBeInTheDocument()
    expect(service.lastMessage()).toEqual({ content: 'I run a small company.', attachment_ids: [] })
    expect(box()).toHaveFocus()
    expect(box()).toHaveValue('')
  })

  it('ignores a malformed step and proposal in the stream and still shows the words', async () => {
    const broken = { ...aProposal(), groups: [{ label: 'Feeds', items: [{ label: 'No index here', selected: true }] }] }
    serveAgents({
      messages: () =>
        sse([{ type: 'step', step: { ok: true } }, { type: 'delta', text: 'Here is what I found.' }, { type: 'proposal', proposal: broken }, { type: 'done', message_id: 9 }]),
    })
    render(<PageAgentPanel page="sources" />)
    await screen.findByLabelText('Message the assistant')
    say('hello')
    expect(await screen.findByText('Here is what I found.')).toBeInTheDocument()
    expect(screen.queryByText('No index here')).toBeNull()
    expect(screen.queryByRole('list', { name: 'What the assistant did' })).toBeNull()
  })

  it('ignores a malformed proposal and step in a stored conversation', async () => {
    const stored = aMessage({ content: 'Stored words.' }) as unknown as Record<string, unknown>
    stored.proposal = { id: 3, groups: 'nope' }
    stored.steps = [{ detail: 'no label' }, { label: 'A good step' }]
    serveAgents({ thread: aThread('sources', [stored as never]) })
    render(<PageAgentPanel page="sources" />)
    expect(await screen.findByText('Stored words.')).toBeInTheDocument()
    expect(screen.getByText('A good step')).toBeInTheDocument()
    expect(screen.queryByText('no label')).toBeNull()
    expect(screen.queryByRole('button', { name: /\(\d+\)/ })).toBeNull()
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
    act(() => openPageAgentWith('profile', 'Help me introduce myself.'))
    render(<PageAgentPanel page="profile" />)
    expect(await screen.findByText('Help me introduce myself.', { selector: 'p' })).toBeInTheDocument()
    expect(service.lastMessage()).toEqual({ content: 'Help me introduce myself.', attachment_ids: [] })
    expect(service.calls.filter((call) => call.endsWith('/messages'))).toHaveLength(1)
  })

  it('starts a new conversation first when the queued message asks for one, then sends it there', async () => {
    const service = serveAgents({
      thread: aThread('sources', [aMessage({ id: 1, role: 'user', content: 'Earlier talk.' })]),
      fresh: { ...aThread('sources'), id: 8 },
    })
    act(() => openPageAgentWith('sources', 'Find sources for the area "Medical imaging".', { fresh: true }))
    render(<PageAgentPanel page="sources" />)
    await waitFor(() => expect(service.lastMessage()).toEqual({ content: 'Find sources for the area "Medical imaging".', attachment_ids: [] }))
    // The request for a new thread came before the message, and the message went to the new thread.
    const order = service.calls.filter((call) => call.endsWith('/thread') || call.endsWith('/messages'))
    expect(order).toEqual(['POST /agents/sources/thread', 'POST /agents/sources/thread', 'POST /agents/threads/8/messages'])
    // The earlier conversation is not on screen any more.
    expect(screen.queryByText('Earlier talk.')).toBeNull()
    expect(service.calls.filter((call) => call.endsWith('/messages'))).toHaveLength(1)
  })

  it('starts a new conversation and sends nothing when a fresh start is asked for without a message', async () => {
    const service = serveAgents({
      thread: aThread('sources', [aMessage({ id: 1, role: 'user', content: 'Earlier talk.' })]),
      fresh: { ...aThread('sources'), id: 8 },
    })
    act(() => openPageAgentFresh('sources'))
    render(<PageAgentPanel page="sources" />)
    expect(await screen.findByText('Name the areas you want to follow, or ask me to suggest some.')).toBeInTheDocument()
    expect(screen.queryByText('Earlier talk.')).toBeNull()
    expect(service.calls.filter((call) => call.endsWith('/thread'))).toHaveLength(2)
    expect(service.calls.filter((call) => call.endsWith('/messages'))).toHaveLength(0)
    expect(getPageAgentState().queued).toBeNull()
  })

  it('says in one sentence that looking sources up can take a few minutes, once the Following assistant has been answering for a while', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      serveAgents({ thread: aThread('sources'), messages: () => openStream(), setup: () => WITH_AREAS })
      window.history.replaceState(null, '', '/#/following')
      render(<PageAgentPanel page="sources" />)
      expect(screen.queryByText('Looking the sources up can take a few minutes.')).toBeNull()
      fireEvent.click(await screen.findByRole('button', { name: 'Find sources for my areas.' }))
      await screen.findByText(/Working/)
      // A quick answer (an area added, a switch changed) never shows the sentence.
      expect(screen.queryByText('Looking the sources up can take a few minutes.')).toBeNull()
      await act(async () => {
        vi.advanceTimersByTime(LOOKUP_SLOW_AFTER_MS + 100)
      })
      expect(screen.getByText('Looking the sources up can take a few minutes.')).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  it('does not say it on the Profile assistant', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      serveAgents({ thread: aThread('profile'), messages: () => openStream() })
      render(<PageAgentPanel page="profile" />)
      fireEvent.click(await screen.findByRole('button', { name: 'Help me introduce myself.' }))
      await screen.findByText(/Working/)
      await act(async () => {
        vi.advanceTimersByTime(LOOKUP_SLOW_AFTER_MS + 100)
      })
    } finally {
      vi.useRealTimers()
    }
    expect(screen.queryByText('Looking the sources up can take a few minutes.')).toBeNull()
  })

  it('sends a queued message at once, with no new conversation, when the conversation is still empty', async () => {
    const service = serveAgents({ thread: aThread('sources'), fresh: { ...aThread('sources'), id: 8 } })
    act(() => openPageAgentWith('sources', 'Find sources for the area "Medical imaging".', { fresh: true }))
    render(<PageAgentPanel page="sources" />)
    await waitFor(() => expect(service.lastMessage()).not.toBeNull())
    expect(service.calls.filter((call) => call.endsWith('/thread'))).toHaveLength(1)
    expect(service.calls.filter((call) => call.endsWith('/messages'))).toEqual(['POST /agents/threads/5/messages'])
  })

  it('drops the queued first message when the conversation cannot be loaded, and never sends it later', async () => {
    let failing = true
    const calls: string[] = []
    setFetchForTesting(async (url, init) => {
      calls.push(`${init?.method ?? 'GET'} ${url}`)
      if (url.endsWith('/thread')) return failing ? json({ detail: 'The conversation could not be opened.' }, 500) : json(aThread('profile'))
      return sse([{ type: 'done', message_id: 9 }])
    })
    act(() => openPageAgentWith('profile', 'Help me introduce myself.'))
    render(<PageAgentPanel page="profile" />)
    await screen.findByRole('button', { name: 'Try again' })
    expect(getPageAgentState().queued).toBeNull()
    failing = false
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    await screen.findByLabelText('Message the assistant')
    await waitFor(() => expect(screen.getByLabelText('Message the assistant')).toBeEnabled())
    expect(calls.filter((call) => call.endsWith('/messages'))).toHaveLength(0)
  })

  it('does not send a queued message that nobody picked up for a minute', async () => {
    const service = serveAgents()
    const now = Date.now()
    const clock = vi.spyOn(Date, 'now').mockReturnValue(now)
    act(() => openPageAgentWith('profile', 'Help me introduce myself.'))
    clock.mockReturnValue(now + 61_000)
    render(<PageAgentPanel page="profile" />)
    // The empty conversation shows its starter; had the old message been sent, it would show a message instead.
    await screen.findByRole('button', { name: 'Help me introduce myself.' })
    await act(async () => undefined)
    expect(service.lastMessage()).toBeNull()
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

describe('PageAgentPanel new conversation', () => {
  const startNew = () => {
    fireEvent.click(screen.getByRole('button', { name: 'Assistant options' }))
    fireEvent.click(screen.getByRole('menuitem', { name: 'New conversation' }))
  }

  it('stops a running answer, frees the composer at once and sends the next message to the new thread', async () => {
    let answers = 0
    const service = serveAgents({
      thread: aThread('profile'),
      fresh: { id: 6, agent: 'profile', messages: [] },
      messages: () => (++answers === 1 ? openStream() : sse([{ type: 'done', message_id: 10 }])),
    })
    render(<PageAgentPanel page="profile" />)
    await screen.findByLabelText('Message the assistant')
    say('first question')
    await screen.findByText('Working')
    startNew()
    await waitFor(() => expect(screen.queryByText('Working')).toBeNull())
    await waitFor(() => expect(box()).toBeEnabled())
    say('second question')
    await waitFor(() => expect(service.calls).toContain('POST /agents/threads/6/messages'))
    expect(service.lastMessage()).toEqual({ content: 'second question', attachment_ids: [] })
    expect(screen.getByRole('button', { name: 'Send' })).toBeInTheDocument()
  })

  it('forgets the files attached in the old conversation', async () => {
    const service = serveAgents({ thread: aThread('sources', [aMessage({ id: 1, role: 'user', content: 'earlier' })]), fresh: { id: 6, agent: 'sources', messages: [] } })
    render(<PageAgentPanel page="sources" />)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Attach a file' })).toBeEnabled())
    fireEvent.change(screen.getByLabelText('Choose a file to attach'), { target: { files: [new File(['x'], 'report.pdf')] } })
    await screen.findByText('report.pdf')
    startNew()
    await waitFor(() => expect(screen.queryByText('report.pdf')).toBeNull())
    await waitFor(() => expect(box()).toBeEnabled())
    say('a fresh start')
    await waitFor(() => expect(service.lastMessage()).toEqual({ content: 'a fresh start', attachment_ids: [] }))
  })
})

describe('PageAgentPanel limits', () => {
  const TOO_LONG = 'A message can hold at most 20,000 characters. Shorten it, or send it in parts.'

  it('does not send a message over 20,000 characters, keeps the text, and says why in a plain sentence', async () => {
    const service = serveAgents({ thread: aThread('sources') })
    render(<PageAgentPanel page="sources" />)
    await screen.findByLabelText('Message the assistant')
    say('x'.repeat(20001))
    expect(await screen.findByRole('alert')).toHaveTextContent(TOO_LONG)
    expect(service.calls.some((call) => call.endsWith('/messages'))).toBe(false)
    expect((box() as HTMLTextAreaElement).value).toHaveLength(20001)
  })

  it('sends a message of exactly 20,000 characters', async () => {
    const service = serveAgents({ thread: aThread('sources') })
    render(<PageAgentPanel page="sources" />)
    await screen.findByLabelText('Message the assistant')
    say('x'.repeat(20000))
    await waitFor(() => expect(service.lastMessage()?.content).toHaveLength(20000))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('takes ten files and refuses the eleventh with a plain sentence, without uploading it', async () => {
    let count = 0
    const service = serveAgents({ thread: aThread('sources'), attach: () => json({ id: 100 + ++count, filename: `file${count}.pdf`, size: 1 }) })
    render(<PageAgentPanel page="sources" />)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Attach a file' })).toBeEnabled())
    for (let index = 1; index <= 10; index += 1) {
      fireEvent.change(screen.getByLabelText('Choose a file to attach'), { target: { files: [new File(['x'], `file${index}.pdf`)] } })
      await screen.findByText(`file${index}.pdf`)
    }
    fireEvent.change(screen.getByLabelText('Choose a file to attach'), { target: { files: [new File(['x'], 'one-more.pdf')] } })
    expect(await screen.findByRole('alert')).toHaveTextContent('You can attach at most 10 files to one message.')
    expect(service.calls.filter((call) => call.endsWith('/attachments'))).toHaveLength(10)
    expect(screen.queryByText('one-more.pdf')).toBeNull()
  })

  it('shows a plain sentence, not the validation text, when the service refuses the message', async () => {
    serveAgents({
      thread: aThread('sources'),
      messages: () => json({ detail: [{ type: 'string_too_long', loc: ['body', 'content'], msg: 'String should have at most 20000 characters' }] }, 422),
    })
    render(<PageAgentPanel page="sources" />)
    await screen.findByLabelText('Message the assistant')
    say('hello')
    expect(await screen.findByText(TOO_LONG)).toBeInTheDocument()
    expect(screen.queryByText(/String should have/)).toBeNull()
  })
})

describe('PageAgentPanel without an AI engine', () => {
  const refuse = () => json({ detail: 'No AI engine is set up. Add one in Settings.' }, 409)

  it('removes the block once a message is accepted, and keeps the composer to try again', async () => {
    let accepted = false
    serveAgents({ messages: () => (accepted ? sse([{ type: 'delta', text: 'Now I can.' }, { type: 'done', message_id: 9 }]) : refuse()) })
    render(<PageAgentPanel page="profile" />)
    await screen.findByLabelText('Message the assistant')
    say('hello')
    expect(await screen.findByText('No assistant is set up yet')).toBeInTheDocument()
    expect(box()).toBeEnabled()
    accepted = true
    say('hello again')
    expect(await screen.findByText('Now I can.')).toBeInTheDocument()
    expect(screen.queryByText('No assistant is set up yet')).toBeNull()
  })

  it('asks again when the window is focused again and removes the block when an engine is there', async () => {
    let ready = false
    serveAgents({ messages: refuse, setup: () => ({ assistant_engine: ready, judging_engine: ready, profile: false, sources: false, ready: false, missing: [] }) })
    render(<PageAgentPanel page="profile" />)
    await screen.findByLabelText('Message the assistant')
    say('hello')
    await screen.findByText('No assistant is set up yet')
    act(() => {
      window.dispatchEvent(new Event('focus'))
    })
    await act(async () => undefined)
    expect(screen.getByText('No assistant is set up yet')).toBeInTheDocument()
    ready = true
    act(() => {
      window.dispatchEvent(new Event('focus'))
    })
    await waitFor(() => expect(screen.queryByText('No assistant is set up yet')).toBeNull())
  })

  it('says "Open Settings" on another page and "Open AI engines" on the Settings page', async () => {
    serveAgents({ messages: refuse })
    const first = render(<PageAgentPanel page="sources" />)
    await screen.findByLabelText('Message the assistant')
    say('hello')
    expect(await screen.findByRole('button', { name: 'Open Settings' })).toBeInTheDocument()
    first.unmount()
    render(<PageAgentPanel page="settings" />)
    await screen.findByLabelText('Message the assistant')
    say('hello')
    expect(await screen.findByRole('button', { name: 'Open AI engines' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Open Settings' })).toBeNull()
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
    expect(screen.getByRole('button', { name: 'Add to watch list (2)' })).toBeEnabled()
  })

  it('switches a chip on and off and the count follows', async () => {
    withProposal()
    render(<PageAgentPanel page="sources" />)
    const chip = await screen.findByRole('button', { name: 'FDA medical device recalls' })
    fireEvent.click(chip)
    expect(chip).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Add to watch list (3)' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'FDA press announcements' }))
    fireEvent.click(screen.getByRole('button', { name: '510(k) clearance' }))
    fireEvent.click(chip)
    expect(screen.getByRole('button', { name: 'Add to watch list (0)' })).toBeDisabled()
  })

  it('sends how the open proposal stands with the next message, and nothing when it is as offered', async () => {
    const service = withProposal()
    render(<PageAgentPanel page="sources" />)
    const chip = await screen.findByRole('button', { name: 'FDA medical device recalls' })
    say('Anything on software too?')
    await waitFor(() => expect(service.lastMessage()?.content).toBe('Anything on software too?'))
    expect(service.lastMessage()).not.toHaveProperty('open_proposal')
    fireEvent.click(chip)
    say('And recalls in Europe?')
    await waitFor(() => expect(service.lastMessage()?.content).toBe('And recalls in Europe?'))
    expect(service.lastMessage()?.open_proposal).toEqual({ id: 7, selected: [0, 1, 2], edits: {}, added: [] })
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
    fireEvent.click(screen.getByRole('button', { name: 'Add to watch list (2)' }))
    expect(await screen.findByText('Added 2 feeds')).toBeInTheDocument()
    expect(seen).toEqual([[0, 1]])
    expect(service.calls).toContain('POST /agents/proposals/7/apply')
    expect(screen.queryByRole('button', { name: /Add to watch list/ })).toBeNull()
    expect(screen.getByRole('button', { name: 'FDA press announcements' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'FDA medical device recalls' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByText('The feeds are in the list.')).toBeInTheDocument()
  })

  it('keeps the proposal open when the service wrote nothing, and applies it on the second press', async () => {
    let presses = 0
    serveAgents({
      thread: aThread('sources', [aMessage({ proposal: aProposal() })]),
      apply: () => {
        presses += 1
        return presses === 1
          ? { applied: false, steps: [aStep({ label: 'Did not add the feed', detail: 'Give the address of a site or feed first.', ok: false, refused: true })], message: 'Nothing was written.' }
          : { applied: true, steps: [aStep({ label: 'Added 2 feeds' })], message: 'The feeds are in the list.' }
      },
    })
    render(<PageAgentPanel page="sources" />)
    fireEvent.click(await screen.findByRole('button', { name: 'Add to watch list (2)' }))
    expect(await screen.findByText('Give the address of a site or feed first.')).toBeInTheDocument()
    const button = screen.getByRole('button', { name: 'Add to watch list (2)' })
    expect(button).toBeEnabled()
    fireEvent.click(button)
    expect(await screen.findByText('Added 2 feeds')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Add to watch list/ })).toBeNull()
  })

  it('shows an already applied proposal locked with its applied steps and no button', async () => {
    withProposal({ applied: true, applied_steps: [aStep({ label: 'Added 1 feed', detail: 'FDA press announcements' })] })
    render(<PageAgentPanel page="sources" />)
    expect(await screen.findByText('Added 1 feed')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Add to watch list/ })).toBeNull()
    for (const chip of within(screen.getByRole('group', { name: 'Feeds to read' })).getAllByRole('button')) expect(chip).toBeDisabled()
  })

  it('sends exactly one apply request when the button is pressed twice within one tick', async () => {
    const service = serveAgents({ thread: aThread('sources', [aMessage({ proposal: aProposal() })]) })
    render(<PageAgentPanel page="sources" />)
    const button = await screen.findByRole('button', { name: 'Add to watch list (2)' })
    act(() => {
      button.click()
      button.click()
    })
    await screen.findByText('Added the feed')
    expect(service.calls.filter((call) => call.endsWith('/apply'))).toHaveLength(1)
  })

  it('keeps the proposal open and shows the sentence when applying fails', async () => {
    serveAgents({ thread: aThread('sources', [aMessage({ proposal: aProposal() })]) })
    setFetchForTesting(async (url) => {
      if (url.endsWith('/thread')) return json(aThread('sources', [aMessage({ proposal: aProposal() })]))
      return json({ detail: 'That feed could not be added right now.' }, 422)
    })
    render(<PageAgentPanel page="sources" />)
    fireEvent.click(await screen.findByRole('button', { name: 'Add to watch list (2)' }))
    expect(await screen.findByText('That feed could not be added right now.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add to watch list (2)' })).toBeEnabled()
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
    await screen.findByRole('button', { name: 'Add to watch list (2)' })
    say('add it')
    await waitFor(() => expect(notify).toHaveBeenCalledWith('sources'))
    notify.mockClear()
    fireEvent.click(screen.getByRole('button', { name: 'Add to watch list (2)' }))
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
