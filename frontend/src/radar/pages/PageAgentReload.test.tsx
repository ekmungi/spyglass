// Tests that the page beside the page assistant shows the new state without a reload after a step that
// writes: the Profile text, and a source added on Following. Edits the reader has not saved are kept.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setFetchForTesting } from '../api/transport'
import { aMessage, aProposal, aStep, aThread, serveAgents, sse } from '../assistant/agentTestKit'
import { PageAgentPanel } from '../assistant/PageAgentPanel'
import { resetPageAgentState } from '../assistant/pageAgentStore'
import ProfilePage from './ProfilePage'
import FollowingPage from './FollowingPage'
import { aSource, aView } from './following/testKit'
import type { StatusView } from './sources/api'
import { forgetDraft } from './profile/draftMemory'
import type { ProfileReply } from './profile/api'
import { clearLoadCache } from './sources/useLoad'

const profileApi = vi.hoisted(() => ({ loadProfile: vi.fn(), saveProfile: vi.fn(), loadProjects: vi.fn(), saveProjects: vi.fn() }))
vi.mock('./profile/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./profile/api')>()), ...profileApi }))
const sourcesApi = vi.hoisted(() => ({ loadSources: vi.fn(), loadStatus: vi.fn() }))
const followingApi = vi.hoisted(() => ({ loadFollowing: vi.fn() }))
vi.mock('./following/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./following/api')>()), ...followingApi }))
vi.mock('./sources/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./sources/api')>()), ...sourcesApi }))
const watchApi = vi.hoisted(() => ({ getWatch: vi.fn(), getTracks: vi.fn() }))
vi.mock('./watch/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./watch/api')>()), ...watchApi }))

const profileWith = (statement: string): ProfileReply => ({
  profile: { version: 1, statement, sections: [{ key: 'a', label: 'Recycling', description: 'Recycling news.' }], topics: [], avoid: [] },
  examples: { liked: [], disliked: [] },
})

const recent = new Date(Date.now() - 3600_000).toISOString()
const idle: StatusView = { lastCollectAt: recent, nextBriefAt: new Date(Date.now() + 8 * 3600_000).toISOString(), running: false }

beforeEach(() => {
  vi.clearAllMocks()
  resetPageAgentState()
  clearLoadCache()
  forgetDraft()
  profileApi.loadProjects.mockResolvedValue(null)
  sourcesApi.loadStatus.mockResolvedValue(idle)
  sourcesApi.loadSources.mockResolvedValue({ feeds: [], collectors: [] })
  watchApi.getWatch.mockResolvedValue({ groups: [], entities: [] })
  watchApi.getTracks.mockResolvedValue([])
})

afterEach(() => {
  cleanup()
  setFetchForTesting(null)
})

const writes = () => sse([{ type: 'step', step: aStep({ label: 'Wrote the text about you', detail: null }) }, { type: 'done', message_id: 9 }])
const statementBox = () => screen.getByLabelText('Who you are and what you need to know')
const send = (text: string) => {
  const box = screen.getByLabelText('Message the assistant')
  fireEvent.change(box, { target: { value: text } })
  fireEvent.keyDown(box, { key: 'Enter' })
}

describe('the Profile page beside its assistant', () => {
  it('shows the text the assistant wrote without a reload', async () => {
    profileApi.loadProfile.mockResolvedValue(profileWith(''))
    serveAgents({ thread: aThread('profile'), messages: writes })
    render(
      <>
        <ProfilePage />
        <PageAgentPanel page="profile" />
      </>,
    )
    await waitFor(() => expect(statementBox()).toHaveValue(''))
    await screen.findByRole('button', { name: 'Help me set up my profile.' })
    profileApi.loadProfile.mockResolvedValue(profileWith('I run a small battery recycling company.'))
    send('I run a small battery recycling company.')
    await waitFor(() => expect(statementBox()).toHaveValue('I run a small battery recycling company.'))
  })

  it('keeps what the reader typed and says quietly that the page changed', async () => {
    profileApi.loadProfile.mockResolvedValue(profileWith('Old text.'))
    serveAgents({ thread: aThread('profile'), messages: writes })
    render(
      <>
        <ProfilePage />
        <PageAgentPanel page="profile" />
      </>,
    )
    await waitFor(() => expect(statementBox()).toHaveValue('Old text.'))
    fireEvent.change(statementBox(), { target: { value: 'My own unsaved words.' } })
    profileApi.loadProfile.mockResolvedValue(profileWith('The assistant wrote this.'))
    await screen.findByRole('button', { name: 'Help me set up my profile.' })
    send('Please write it.')
    expect(await screen.findByText('The assistant changed this page. Your unsaved edits are kept.')).toBeInTheDocument()
    expect(statementBox()).toHaveValue('My own unsaved words.')
  })
})

describe('the Following page beside its assistant', () => {
  it('shows a source added by an applied proposal without a reload', async () => {
    followingApi.loadFollowing.mockResolvedValue(aView())
    serveAgents({ thread: aThread('sources', [aMessage({ content: 'Select what to follow.', proposal: aProposal() })]) })
    window.history.replaceState(null, '', '/#/following')
    render(
      <>
        <FollowingPage />
        <PageAgentPanel page="sources" />
      </>,
    )
    expect(await screen.findByText('2 areas · 4 sources')).toBeInTheDocument()
    const more = aView()
    more.unassigned = [...more.unassigned, aSource({ id: 20, name: 'Environment | The Guardian' })]
    followingApi.loadFollowing.mockResolvedValue(more)
    fireEvent.click(await screen.findByRole('button', { name: 'Add to the watch list (2)' }))
    expect(await screen.findByText('2 areas · 5 sources')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'Not yet assigned' })).getByText('Environment | The Guardian')).toBeInTheDocument()
  })
})
