// Tests for the Profile page: rendering, editing, the unsaved-changes guard, validation, saving and errors.
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import { notifyPageChanged } from '../../assistant/pageSignal'
import { currentRoute } from '../../router'
import ProfilePage from '../ProfilePage'
import { parseProfileReply, type ProfileReply } from './api'
import { forgetDraft } from './draftMemory'
import { countErrors, validateProfile } from './validate'

const api = vi.hoisted(() => ({ loadProfile: vi.fn(), saveProfile: vi.fn(), loadProjectsOverview: vi.fn(), saveProjects: vi.fn() }))
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...api }))

function reply(version = 3): ProfileReply {
  return {
    profile: {
      version,
      statement: 'Someone who follows AI closely and builds with AI agents, and wants a short daily picture of AI and the fields they care about.',
      sections: [
        { key: 'models', label: 'Models', description: 'New model releases.' },
        { key: 'health', label: 'Health', description: 'Healthcare AI.' },
      ],
      topics: [
        { name: 'AI in medical imaging', section: 'health' },
        { name: 'Open-weight models', section: 'models' },
      ],
      avoid: ['Sports', 'Celebrity news'],
    },
    examples: { liked: ['A paper about polyp detection'], disliked: ['Ten gadget deals this week'] },
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  forgetDraft()
  api.loadProfile.mockResolvedValue(reply())
  api.loadProjectsOverview.mockResolvedValue(null)
})

const tab = (name: string | RegExp) => screen.getByRole('tab', { name })
const statementBox = () => screen.getByLabelText('Who you are and what you need to know')

describe('ProfilePage', () => {
  it('explains the profile and shows every part of it, with what Spyglass has learned', async () => {
    render(<ProfilePage />)
    expect(await screen.findByText(/Spyglass judges every item it collects against this profile/)).toBeInTheDocument()
    expect(statementBox()).toHaveValue('Someone who follows AI closely and builds with AI agents, and wants a short daily picture of AI and the fields they care about.')
    expect(screen.queryByText(/key: models/)).not.toBeInTheDocument()
    // Areas and their details are changed on the Following page; the Profile page has no tab for them.
    expect(screen.queryByRole('tab', { name: /^Sections|^Topics|^Areas/ })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Topic 1')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Leave out 2')).toHaveValue('Celebrity news')
    expect(screen.getByText('A paper about polyp detection')).toBeInTheDocument()
    expect(screen.getByText('Ten gadget deals this week')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeDisabled()
  })

  it('shows empty fields and a one-line hint when no profile is stored', async () => {
    api.loadProfile.mockResolvedValue(parseProfileReply({ profile: null, examples: { liked: [], disliked: [] } }))
    render(<ProfilePage />)
    expect(await screen.findByText(/Your profile is empty/)).toBeInTheDocument()
    expect(statementBox()).toHaveValue('')
    expect(statementBox()).toHaveAttribute('placeholder', expect.stringMatching(/Empty\./))
  })

  it('says what a partly filled profile still lacks, and nothing for a complete one', async () => {
    api.loadProfile.mockResolvedValue({ ...reply(), profile: { ...reply().profile, sections: [] } })
    render(<ProfilePage />)
    expect(await screen.findByText('Still missing: at least one area of interest. Add one on the Following page.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Open Following' }))
    expect(currentRoute()).toEqual({ name: 'following' })
    cleanup()
    api.loadProfile.mockResolvedValue(reply())
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    expect(screen.queryByText(/Still missing|Your profile is empty/)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Open Following' })).toBeNull()
  })

  it('enables saving once something changes, and discards back to the saved profile', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'Changed.' } })
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeEnabled()
    expect(screen.getByText(/You have unsaved changes/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Discard changes' }))
    expect(statementBox()).toHaveValue('Someone who follows AI closely and builds with AI agents, and wants a short daily picture of AI and the fields they care about.')
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeDisabled()
  })

  it('refuses a statement over the limit', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'x'.repeat(2001) } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText(/Keep this under 2000 characters/)).toBeInTheDocument()
    expect(api.saveProfile).not.toHaveBeenCalled()
  })

  it('saves a profile that has areas and no statement, and sends the areas and details back as they were', async () => {
    api.saveProfile.mockResolvedValue(reply(4))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    expect(api.saveProfile.mock.calls[0][0].statement).toBe('')
    expect(api.saveProfile.mock.calls[0][0].sections).toHaveLength(2)
    expect(api.saveProfile.mock.calls[0][0].topics).toEqual(reply().profile.topics)
  })

  it('saves a profile that has a statement and no areas, and still says an area is missing', async () => {
    const noSections = { ...reply(), profile: { ...reply().profile, sections: [], topics: [] } }
    api.loadProfile.mockResolvedValue(noSections)
    api.saveProfile.mockResolvedValue({ ...noSections, profile: { ...noSections.profile, version: 4, statement: 'Changed.' } })
    render(<ProfilePage />)
    await screen.findByText('Still missing: at least one area of interest. Add one on the Following page.')
    fireEvent.change(statementBox(), { target: { value: 'Changed.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    expect(api.saveProfile.mock.calls[0][0].sections).toEqual([])
    expect(await screen.findByText('Still missing: at least one area of interest. Add one on the Following page.')).toBeInTheDocument()
  })

  it('saves the edited profile and confirms it', async () => {
    api.saveProfile.mockResolvedValue({ ...reply(4), profile: { ...reply(4).profile, statement: 'New statement.' } })
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: '  New statement.  ' } })
    fireEvent.click(tab(/^Leave out/))
    fireEvent.change(screen.getByLabelText('Leave out 1'), { target: { value: 'Sports news' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    const sent = api.saveProfile.mock.calls[0][0]
    expect(sent.statement).toBe('New statement.')
    expect(sent.avoid[0]).toBe('Sports news')
    // Areas are not edited here: they go back as they were.
    expect(sent.sections[0]).toMatchObject({ key: 'models', label: 'Models' })
    expect(sent.version).toBe(3)
    expect(await screen.findByText('Saved. Changes apply to items collected from now on.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeDisabled()
  })

  it('adds a leave-out line, refuses duplicates, and removes entries', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Leave out/))
    fireEvent.change(screen.getByLabelText('New subject to leave out'), { target: { value: 'Crypto prices' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add' }))
    expect(screen.getByLabelText('Leave out 3')).toHaveValue('Crypto prices')
    fireEvent.change(screen.getByLabelText('Leave out 3'), { target: { value: 'sports' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText('This is already in the list.')).toBeInTheDocument()
    expect(api.saveProfile).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Remove Sports from the leave-out list' }))
    expect(screen.queryByDisplayValue('Sports')).not.toBeInTheDocument()
  })

  it('shows the server message when saving fails and keeps the edits', async () => {
    api.saveProfile.mockRejectedValue(new ApiError('topics.0.name: String should have at most 200 characters', { status: 422, kind: 'http', path: '/profile' }))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'Edited.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText(/String should have at most 200 characters/)).toBeInTheDocument()
    expect(statementBox()).toHaveValue('Edited.')
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeEnabled()
  })

  it('keeps unsaved edits when the reader leaves the page and returns', async () => {
    const first = render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'Half-finished edit' } })
    first.unmount()
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    expect(statementBox()).toHaveValue('Half-finished edit')
    expect(screen.getByText(/Your unsaved edits from earlier are back/)).toBeInTheDocument()
  })

  it('shows an error with a retry when the profile cannot be loaded', async () => {
    api.loadProfile.mockRejectedValueOnce(new ApiError('Spyglass is not reachable. Check that the service is running, then try again.', { status: 0, kind: 'network', path: '/profile' }))
    render(<ProfilePage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Spyglass is not reachable')
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText(/Spyglass judges/)).toBeInTheDocument()
  })

  it('does not show the internal key of a section, and offers no way to edit it', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    expect(screen.queryByText(/key:/)).not.toBeInTheDocument()
    expect(screen.queryByDisplayValue('health')).not.toBeInTheDocument()
  })
})

const FIVE_PROJECTS = [
  { name: 'Imaging AI', description: 'Notes on AI methods for medical imaging.', in_vault: true, from_folder: false },
  { name: 'Agent harness', description: 'Tools for coding agents.', in_vault: true, from_folder: false },
  { name: 'Garden', description: '', in_vault: true, from_folder: false },
  { name: 'Taxes', description: '', in_vault: true, from_folder: false },
  { name: 'Reading list', description: '', in_vault: true, from_folder: false },
]

/** What the service answers for a list of kept projects with no folder chosen. */
const overview = (projects: unknown[]) => ({ projects, folder: null, holds: null, folder_found: false, inside: null, ignored: 0, new: [] })

describe('ProfilePage tabs', () => {
  it('shows one strip with a tab for each part of the profile, with a count on Your projects', async () => {
    api.loadProjectsOverview.mockResolvedValue(overview(FIVE_PROJECTS))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    await waitFor(() => expect(tab(/^Your projects/)).toHaveTextContent('5'))
    const strip = screen.getByRole('tablist', { name: 'Profile' })
    const labels = within(strip)
      .getAllByRole('tab')
      .map((entry) => entry.textContent)
    expect(labels).toEqual(['About you', 'Your projects 5', 'Leave out', 'Learned'])
    expect(tab('About you')).toHaveAttribute('aria-selected', 'true')
  })

  it('shows no open-all icon on any tab, because each tab holds one section', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    for (const name of ['About you', 'Your projects', 'Leave out', 'Learned']) {
      fireEvent.click(tab(new RegExp(`^${name}`)))
      // Hidden tabs included: no tab draws the icon, shown or not.
      expect(screen.queryAllByRole('button', { name: /^(Open|Close) all sections$/, hidden: true })).toHaveLength(0)
    }
  })

  it('shows only the selected part, and keeps the page-wide Save bar on every tab', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    expect(statementBox()).toBeVisible()
    expect(screen.getByLabelText('Leave out 1')).not.toBeVisible()
    for (const name of ['About you', 'Your projects', 'Leave out', 'Learned']) {
      fireEvent.click(tab(new RegExp(`^${name}`)))
      expect(screen.getByRole('button', { name: 'Save profile' })).toBeVisible()
      expect(screen.getByRole('button', { name: 'Discard changes' })).toBeVisible()
    }
    expect(screen.getByText('A paper about polyp detection')).toBeVisible()
    expect(statementBox()).not.toBeVisible()
  })

  it('keeps text typed under About you when the reader visits another tab, and saves it from there', async () => {
    api.saveProfile.mockResolvedValue(reply(4))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'Typed under About you.' } })
    fireEvent.click(tab(/^Leave out/))
    fireEvent.change(screen.getByLabelText('Leave out 1'), { target: { value: 'Sports, renamed' } })
    fireEvent.click(tab('About you'))
    expect(statementBox()).toHaveValue('Typed under About you.')
    fireEvent.click(tab(/^Leave out/))
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    expect(api.saveProfile.mock.calls[0][0].statement).toBe('Typed under About you.')
    expect(api.saveProfile.mock.calls[0][0].avoid[0]).toBe('Sports, renamed')
  })

  it('opens the first tab that holds a problem when a save is refused', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'x'.repeat(2001) } })
    fireEvent.click(tab(/^Leave out/))
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText(/Keep this under 2000 characters/)).toBeVisible()
    expect(tab('About you')).toHaveAttribute('aria-selected', 'true')
    expect(api.saveProfile).not.toHaveBeenCalled()
  })

  it('keeps the unsaved edits to the projects when the reader moves between tabs, and counts only the saved ones', async () => {
    api.loadProjectsOverview.mockResolvedValue(overview(FIVE_PROJECTS))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Your projects/))
    fireEvent.change(await screen.findByLabelText('About Garden'), { target: { value: 'My vegetable beds.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add a project' }))
    fireEvent.click(tab(/^Leave out/))
    fireEvent.click(tab(/^Your projects/))
    expect(screen.getByLabelText('About Garden')).toHaveValue('My vegetable beds.')
    // The assistant still sees five projects until the new one is saved.
    expect(tab(/^Your projects/)).toHaveTextContent('5')
    expect(screen.getByText('5 projects')).toBeVisible()
  })

  it('lists every kept project, and says that one without a description is matched by its name', async () => {
    api.loadProjectsOverview.mockResolvedValue(overview(FIVE_PROJECTS))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Your projects/))
    expect(await screen.findByText('5 projects')).toBeVisible()
    expect(screen.getByLabelText('About Imaging AI')).toBeVisible()
    expect(screen.getByLabelText('About Reading list')).toBeVisible()
    expect(screen.getAllByText(/No description yet, so Spyglass can match stories to this project by its name only\./)).toHaveLength(3)
  })

  it('says so when there are no projects yet', async () => {
    api.loadProjectsOverview.mockResolvedValue(overview([]))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Your projects/))
    expect(await screen.findByText(/No projects yet\. Choose a folder/)).toBeVisible()
    expect(screen.getByText('Optional')).toBeVisible()
  })
})

describe('ProfilePage projects and the one Save bar', () => {
  /** Open Your projects and say what Garden is about. */
  async function writeGardenLine() {
    fireEvent.click(tab(/^Your projects/))
    fireEvent.change(await screen.findByLabelText('About Garden'), { target: { value: 'My vegetable beds.' } })
  }

  beforeEach(() => {
    api.loadProjectsOverview.mockResolvedValue(overview(FIVE_PROJECTS))
    api.saveProjects.mockImplementation(async (rows: unknown[]) => overview(rows))
  })

  it('has one Save bar on the Your projects tab, with no separate Save for the projects', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Your projects/))
    await screen.findByText('5 projects')
    expect(screen.queryByRole('button', { name: 'Save projects' })).not.toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Discard changes' })).toHaveLength(1)
  })

  it('saves a description typed on the projects tab when Save profile is pressed on another tab', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    await writeGardenLine()
    fireEvent.click(tab(/^Leave out/))
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeEnabled()
    expect(screen.getByText(/You have unsaved changes/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProjects).toHaveBeenCalledTimes(1))
    expect(api.saveProjects.mock.calls[0][0]).toContainEqual(expect.objectContaining({ name: 'Garden', description: 'My vegetable beds.' }))
    // The profile itself did not change, so it is not sent again.
    expect(api.saveProfile).not.toHaveBeenCalled()
    expect(await screen.findByText(/^Saved\./)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeDisabled()
  })

  it('changes the counts only after the save, not while the reader types', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Your projects/))
    fireEvent.click(await screen.findByRole('button', { name: 'Add a project' }))
    const names = screen.getAllByLabelText('Name of the project')
    fireEvent.change(names[names.length - 1], { target: { value: 'Balcony solar' } })
    expect(tab(/^Your projects/)).toHaveTextContent('5')
    expect(screen.getByText('5 projects')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(tab(/^Your projects/)).toHaveTextContent('6'))
    expect(screen.getByText('6 projects')).toBeVisible()
  })

  it('does not save a project without a name, and says why', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Your projects/))
    fireEvent.click(await screen.findByRole('button', { name: 'Add a project' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText(/Your projects were not saved\. Give every project a name/)).toBeInTheDocument()
    expect(api.saveProjects).not.toHaveBeenCalled()
  })

  it('discards the edits to the projects together with the profile edits', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'Changed.' } })
    await writeGardenLine()
    fireEvent.click(screen.getByRole('button', { name: 'Discard changes' }))
    expect(screen.getByLabelText('About Garden')).toHaveValue('')
    fireEvent.click(tab('About you'))
    expect(statementBox()).toHaveValue('Someone who follows AI closely and builds with AI agents, and wants a short daily picture of AI and the fields they care about.')
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeDisabled()
  })

  it('says the projects were not saved when only their save fails, and keeps them changed', async () => {
    api.saveProfile.mockResolvedValue({ ...reply(4), profile: { ...reply(4).profile, statement: 'New statement.' } })
    api.saveProjects.mockRejectedValue(new ApiError('Could not read the vault.', { status: 422, kind: 'http', path: '/projects' }))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'New statement.' } })
    await writeGardenLine()
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText(/Your projects were not saved\. Could not read the vault\./)).toBeInTheDocument()
    expect(screen.getByText(/Your profile was saved\./)).toBeInTheDocument()
    expect(api.saveProfile).toHaveBeenCalledTimes(1)
    expect(screen.getByLabelText('About Garden')).toHaveValue('My vegetable beds.')
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeEnabled()
  })

  it('says the profile was not saved when only its save fails, and keeps it changed', async () => {
    api.saveProfile.mockRejectedValue(new ApiError('The profile could not be stored.', { status: 500, kind: 'http', path: '/profile' }))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'Kept.' } })
    await writeGardenLine()
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText(/Your profile was not saved\. The profile could not be stored\./)).toBeInTheDocument()
    expect(screen.getByText(/Your projects were saved\./)).toBeInTheDocument()
    await waitFor(() => expect(api.saveProjects).toHaveBeenCalledTimes(1))
    fireEvent.click(tab('About you'))
    expect(statementBox()).toHaveValue('Kept.')
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeEnabled()
  })

  it('sends the version of the profile it loaded when it saves', async () => {
    api.saveProfile.mockResolvedValue(reply(4))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'Changed.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    expect(api.saveProfile.mock.calls[0][0].version).toBe(3)
  })

  /** The stored profile as another writer left it: a new version, other leave-out lines and one more area. */
  function changedElsewhere() {
    const stored = reply(4)
    return {
      ...stored,
      profile: {
        ...stored.profile,
        statement: 'Written elsewhere.',
        avoid: ['Sports', 'Gossip'],
        sections: [...stored.profile.sections, { key: 'tools', label: 'Tools', description: 'Developer tools.' }],
      },
    }
  }

  it('keeps what the reader typed on top of the new stored profile when an assistant changed it, and Save then works', async () => {
    api.saveProfile.mockResolvedValue(reply(5))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'My typed text.' } })
    api.loadProfile.mockResolvedValue(changedElsewhere())
    act(() => notifyPageChanged('profile'))
    // The leave-out lines the reader did not touch take the stored value; the statement stays the reader's.
    await waitFor(() => expect(screen.getByLabelText('Leave out 2')).toHaveValue('Gossip'))
    expect(statementBox()).toHaveValue('My typed text.')
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeEnabled()
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    const sent = api.saveProfile.mock.calls[0][0]
    expect(sent.version).toBe(4)
    expect(sent.statement).toBe('My typed text.')
    expect(sent.avoid).toEqual(['Sports', 'Gossip'])
    expect(sent.sections.map((section: { key: string }) => section.key)).toEqual(['models', 'health', 'tools'])
  })

  it('keeps a field the reader changed even when the stored profile changed the same field', async () => {
    api.saveProfile.mockResolvedValue(reply(5))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(screen.getByLabelText('Leave out 2'), { target: { value: 'Mine' } })
    api.loadProfile.mockResolvedValue(changedElsewhere())
    act(() => notifyPageChanged('profile'))
    await waitFor(() => expect(statementBox()).toHaveValue('Written elsewhere.'))
    expect(screen.getByLabelText('Leave out 2')).toHaveValue('Mine')
  })

  it('on a 409, reads the stored profile again, keeps what was typed, and a second Save succeeds', async () => {
    const sentence = 'The profile was changed elsewhere. Reload the page and make your change again.'
    api.saveProfile.mockRejectedValueOnce(new ApiError(sentence, { status: 409, kind: 'http', path: '/profile', detail: sentence }))
    api.saveProfile.mockResolvedValue(reply(5))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'My typed text.' } })
    api.loadProfile.mockResolvedValue(changedElsewhere())
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText(/changed elsewhere, so it was not saved/)).toBeInTheDocument()
    await waitFor(() => expect(api.loadProfile).toHaveBeenCalledTimes(2))
    expect(statementBox()).toHaveValue('My typed text.')
    await waitFor(() => expect(screen.getByLabelText('Leave out 2')).toHaveValue('Gossip'))
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(2))
    const sent = api.saveProfile.mock.calls[1][0]
    expect(sent.version).toBe(4)
    expect(sent.statement).toBe('My typed text.')
    await waitFor(() => expect(screen.getByText(/Saved\. Changes apply/)).toBeInTheDocument())
  })

  it('drops the edits of the reader only when asked, with a button that says so', async () => {
    const sentence = 'The profile was changed elsewhere. Reload the page and make your change again.'
    api.saveProfile.mockRejectedValue(new ApiError(sentence, { status: 409, kind: 'http', path: '/profile', detail: sentence }))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'My typed text.' } })
    api.loadProfile.mockResolvedValue(changedElsewhere())
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await screen.findByText(/changed elsewhere, so it was not saved/)
    await waitFor(() => expect(statementBox()).toHaveValue('My typed text.'))
    fireEvent.click(screen.getByRole('button', { name: 'Discard and reload' }))
    await waitFor(() => expect(statementBox()).toHaveValue('Written elsewhere.'))
    expect(screen.queryByRole('button', { name: 'Discard and reload' })).toBeNull()
    expect(screen.queryByText(/not saved/)).toBeNull()
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeDisabled()
  })

  it('offers no reload for an error that is not a stale profile', async () => {
    api.saveProfile.mockRejectedValue(new ApiError('The profile could not be stored.', { status: 500, kind: 'http', path: '/profile' }))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'Kept.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await screen.findByText(/Your profile was not saved/)
    expect(screen.queryByRole('button', { name: 'Discard and reload' })).toBeNull()
  })

  it('warns before the tab is closed while only a project is unsaved', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    await screen.findByText('5 projects')
    const clean = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(clean)
    expect(clean.defaultPrevented).toBe(false)
    await writeGardenLine()
    const dirty = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(dirty)
    expect(dirty.defaultPrevented).toBe(true)
  })
})

describe('profile helpers', () => {
  it('reads a bare profile and a wrapped one', () => {
    const bare = parseProfileReply({ version: 2, statement: 's', sections: [], topics: [], avoid: [] })
    expect(bare.profile.version).toBe(2)
    expect(bare.examples).toEqual({ liked: [], disliked: [] })
    const wrapped = parseProfileReply({ profile: { version: 5, statement: 'x' }, examples: { liked: ['a', 7], disliked: ['b'] } })
    expect(wrapped.profile).toMatchObject({ version: 5, sections: [], topics: [], avoid: [] })
    expect(wrapped.examples).toEqual({ liked: ['a'], disliked: ['b'] })
  })

  it('counts validation problems in the statement and the leave-out list, and none in areas it does not edit', () => {
    const good = reply().profile
    expect(countErrors(validateProfile(good))).toBe(0)
    // An area that this page cannot edit is never a reason to refuse saving the rest.
    expect(countErrors(validateProfile({ ...good, sections: [{ key: 'x', label: '', description: '' }], topics: [{ name: '', section: 'nope' }] }))).toBe(0)
    const bad = validateProfile({ ...good, statement: 'x'.repeat(2001), avoid: ['x', 'X', ''] })
    expect(bad.statement).toMatch(/Keep this under 2000 characters/)
    expect(bad.avoid[1]).toBeDefined()
    expect(bad.avoid[2]).toBeDefined()
  })
})

describe('ProfilePage parts as rows that open', () => {
  it('draws every part as a row, each open on a first visit because each is the only row of its tab', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    const names: Array<[string, string]> = [
      ['About you', 'About you'],
      ['Leave out', 'Leave out'],
      ['Learned', 'What Spyglass has learned'],
    ]
    for (const [tabName, rowName] of names) {
      fireEvent.click(tab(new RegExp(`^${tabName}`)))
      expect(screen.getByRole('button', { name: rowName })).toHaveAttribute('aria-expanded', 'true')
    }
  })

  it('holds a row open while its part has unsaved edits, and lets it close after they are discarded', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'Changed.' } })
    const row = screen.getByRole('button', { name: 'About you' })
    fireEvent.click(row)
    expect(row).toHaveAttribute('aria-expanded', 'true')
    expect(row).toHaveAttribute('aria-disabled', 'true')
    fireEvent.click(screen.getByRole('button', { name: 'Discard changes' }))
    fireEvent.click(row)
    expect(row).toHaveAttribute('aria-expanded', 'false')
    expect(statementBox()).not.toBeVisible()
  })

  it('holds the Leave out row open while a line has a problem the reader has to fix', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Leave out/))
    fireEvent.change(screen.getByLabelText('Leave out 2'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText('Write what to leave out, or remove this line.')).toBeVisible()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Leave out' })).toHaveAttribute('aria-disabled', 'true'))
  })

  it('points the About you text to the help topic on where the profile is used', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(screen.getByRole('button', { name: 'Where this text is used' }))
    expect(currentRoute()).toEqual({ name: 'help', task: 'where-your-profile-is-used' })
  })
})
