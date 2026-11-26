// Tests for the Profile page: rendering, editing, the unsaved-changes guard, validation, saving and errors.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import { currentRoute } from '../../router'
import ProfilePage from '../ProfilePage'
import { parseProfileReply, type ProfileReply } from './api'
import { forgetDraft } from './draftMemory'
import { countErrors, validateProfile } from './validate'

const api = vi.hoisted(() => ({ loadProfile: vi.fn(), saveProfile: vi.fn(), loadProjects: vi.fn(), saveProjects: vi.fn() }))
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
  api.loadProjects.mockResolvedValue(null)
})

const tab = (name: string | RegExp) => screen.getByRole('tab', { name })
const statementBox = () => screen.getByLabelText('Who you are and what you need to know')

describe('ProfilePage', () => {
  it('explains the profile and shows every part of it, with what Spyglass has learned', async () => {
    render(<ProfilePage />)
    expect(await screen.findByText(/Spyglass judges every item it collects against this profile/)).toBeInTheDocument()
    expect(statementBox()).toHaveValue('Someone who follows AI closely and builds with AI agents, and wants a short daily picture of AI and the fields they care about.')
    expect(screen.queryByText(/key: models/)).not.toBeInTheDocument()
    expect(screen.getByLabelText('Topic 1')).toHaveValue('AI in medical imaging')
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
    expect(screen.queryAllByLabelText(/Section name/)).toHaveLength(0)
  })

  it('says what a partly filled profile still lacks, and nothing for a complete one', async () => {
    api.loadProfile.mockResolvedValue({ ...reply(), profile: { ...reply().profile, sections: [] } })
    render(<ProfilePage />)
    expect(await screen.findByText('Still missing: at least one section for your brief.')).toBeInTheDocument()
    cleanup()
    api.loadProfile.mockResolvedValue(reply())
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    expect(screen.queryByText(/Still missing|Your profile is empty/)).toBeNull()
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

  it('refuses to save an empty topic and says what to fix, and an empty statement is not a problem', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: '   ' } })
    fireEvent.change(screen.getByLabelText('Topic 2'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText('Give this topic a name, or remove it.')).toBeInTheDocument()
    expect(screen.getByText('One thing needs fixing before you can save.')).toBeInTheDocument()
    expect(statementBox()).not.toHaveAttribute('aria-invalid')
    expect(api.saveProfile).not.toHaveBeenCalled()
  })

  it('refuses a statement over the limit', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'x'.repeat(2001) } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText(/Keep this under 2000 characters/)).toBeInTheDocument()
    expect(api.saveProfile).not.toHaveBeenCalled()
  })

  it('saves a profile that has sections and no statement', async () => {
    api.saveProfile.mockResolvedValue(reply(4))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    expect(api.saveProfile.mock.calls[0][0].statement).toBe('')
    expect(api.saveProfile.mock.calls[0][0].sections).toHaveLength(2)
  })

  it('saves a profile that has a statement and no sections, and still says a section is missing', async () => {
    const noSections = { ...reply(), profile: { ...reply().profile, sections: [], topics: [] } }
    api.loadProfile.mockResolvedValue(noSections)
    api.saveProfile.mockResolvedValue({ ...noSections, profile: { ...noSections.profile, version: 4, statement: 'Changed.' } })
    render(<ProfilePage />)
    await screen.findByText('Still missing: at least one section for your brief.')
    fireEvent.change(statementBox(), { target: { value: 'Changed.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    expect(api.saveProfile.mock.calls[0][0].sections).toEqual([])
    expect(await screen.findByText('Still missing: at least one section for your brief.')).toBeInTheDocument()
  })

  it('adds the first section by hand on an empty profile and saves it', async () => {
    api.loadProfile.mockResolvedValue(parseProfileReply({ profile: null, examples: { liked: [], disliked: [] } }))
    api.saveProfile.mockResolvedValue(reply(4))
    render(<ProfilePage />)
    await screen.findByText(/Your profile is empty/)
    fireEvent.click(tab(/^Sections/))
    fireEvent.change(screen.getByLabelText('New section name'), { target: { value: 'Battery recycling' } })
    fireEvent.change(screen.getByLabelText('What belongs in the new section'), { target: { value: 'Plants and processes.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add section' }))
    expect(screen.getAllByLabelText('Section name')[0]).toHaveValue('Battery recycling')
    expect(screen.getByLabelText('New section name')).toHaveValue('')
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    expect(api.saveProfile.mock.calls[0][0].sections).toEqual([{ key: 'battery-recycling', label: 'Battery recycling', description: 'Plants and processes.' }])
  })

  it('asks for a name before adding a section and refuses a name that is already a section', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Sections/))
    fireEvent.click(screen.getByRole('button', { name: 'Add section' }))
    expect(screen.getByText('Write a name for the section first.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('New section name'), { target: { value: ' health ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add section' }))
    expect(screen.getByText('There is already a section with this name.')).toBeInTheDocument()
    expect(screen.getAllByLabelText('Section name')).toHaveLength(2)
  })

  it('does not give a new topic the key of a section that was removed', async () => {
    api.saveProfile.mockResolvedValue(reply(4))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Topics/))
    fireEvent.change(screen.getByLabelText('Section for the new topic'), { target: { value: 'health' } })
    fireEvent.click(tab(/^Sections/))
    fireEvent.click(screen.getByRole('button', { name: 'Remove section Health' }))
    fireEvent.click(tab(/^Topics/))
    expect(screen.getByLabelText('Section for the new topic')).toHaveValue('')
    fireEvent.change(screen.getByLabelText('New topic'), { target: { value: 'Surgical robots' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add topic' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    expect(api.saveProfile.mock.calls[0][0].topics).toContainEqual({ name: 'Surgical robots', section: '' })
  })

  it('removes a section and takes it off the topics that used it', async () => {
    api.saveProfile.mockResolvedValue(reply(4))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Sections/))
    fireEvent.click(screen.getByRole('button', { name: 'Remove section Health' }))
    expect(screen.getAllByLabelText('Section name')).toHaveLength(1)
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    const sent = api.saveProfile.mock.calls[0][0]
    expect(sent.sections.map((section: { key: string }) => section.key)).toEqual(['models'])
    expect(sent.topics).toEqual([
      { name: 'AI in medical imaging', section: '' },
      { name: 'Open-weight models', section: 'models' },
    ])
  })

  it('saves the edited profile and confirms it', async () => {
    api.saveProfile.mockResolvedValue({ ...reply(4), profile: { ...reply(4).profile, statement: 'New statement.' } })
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: '  New statement.  ' } })
    fireEvent.change(screen.getAllByLabelText(/Section name/)[0], { target: { value: 'Model releases' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    const sent = api.saveProfile.mock.calls[0][0]
    expect(sent.statement).toBe('New statement.')
    expect(sent.sections[0]).toMatchObject({ key: 'models', label: 'Model releases' })
    expect(sent.version).toBe(3)
    expect(await screen.findByText('Saved. Changes apply to items collected from now on.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeDisabled()
  })

  it('adds a topic and an avoid line, refuses duplicates, and removes entries', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Topics/))
    fireEvent.change(screen.getByLabelText('New topic'), { target: { value: 'Surgical robots' } })
    fireEvent.change(screen.getByLabelText('Section for the new topic'), { target: { value: 'health' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add topic' }))
    expect(screen.getByLabelText('Topic 3')).toHaveValue('Surgical robots')

    fireEvent.change(screen.getByLabelText('New topic'), { target: { value: 'surgical robots' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add topic' }))
    expect(screen.getByText('This topic is already in the list.')).toBeInTheDocument()

    fireEvent.click(tab(/^Leave out/))
    fireEvent.change(screen.getByLabelText('New subject to leave out'), { target: { value: 'Crypto prices' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add' }))
    expect(screen.getByLabelText('Leave out 3')).toHaveValue('Crypto prices')

    fireEvent.click(tab(/^Topics/))
    fireEvent.click(screen.getByRole('button', { name: 'Remove topic AI in medical imaging' }))
    expect(screen.queryByDisplayValue('AI in medical imaging')).not.toBeInTheDocument()
    fireEvent.click(tab(/^Leave out/))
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
  { name: 'Imaging AI', description: 'Notes on AI methods for medical imaging.', in_vault: true },
  { name: 'Agent harness', description: 'Tools for coding agents.', in_vault: true },
  { name: 'Garden', description: '', in_vault: true },
  { name: 'Taxes', description: '', in_vault: true },
  { name: 'Reading list', description: '', in_vault: true },
]

describe('ProfilePage tabs', () => {
  it('shows one strip with a tab for each part of the profile, with counts on Topics and Your projects', async () => {
    api.loadProjects.mockResolvedValue(FIVE_PROJECTS)
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    await waitFor(() => expect(tab(/^Your projects/)).toHaveTextContent('2 shared'))
    const strip = screen.getByRole('tablist', { name: 'Profile' })
    const labels = within(strip)
      .getAllByRole('tab')
      .map((entry) => entry.textContent)
    expect(labels).toEqual(['About you', 'Sections', 'Topics 2', 'Your projects 2 shared', 'Leave out', 'Learned'])
    expect(tab('About you')).toHaveAttribute('aria-selected', 'true')
  })

  it('shows only the selected part, and keeps the page-wide Save bar on every tab', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    expect(statementBox()).toBeVisible()
    expect(screen.getByLabelText('Topic 1')).not.toBeVisible()
    for (const name of ['About you', 'Sections', 'Topics', 'Your projects', 'Leave out', 'Learned']) {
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
    fireEvent.click(tab(/^Topics/))
    fireEvent.change(screen.getByLabelText('Topic 1'), { target: { value: 'Imaging, renamed' } })
    fireEvent.click(tab('About you'))
    expect(statementBox()).toHaveValue('Typed under About you.')
    fireEvent.click(tab(/^Topics/))
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProfile).toHaveBeenCalledTimes(1))
    expect(api.saveProfile.mock.calls[0][0].statement).toBe('Typed under About you.')
    expect(api.saveProfile.mock.calls[0][0].topics[0].name).toBe('Imaging, renamed')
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

  it('keeps the unsaved projects lines when the reader moves between tabs, and counts only the saved ones', async () => {
    api.loadProjects.mockResolvedValue(FIVE_PROJECTS)
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Your projects/))
    fireEvent.click(await screen.findByRole('button', { name: 'Show the other 3 projects' }))
    fireEvent.change(screen.getByLabelText('One line about Garden'), { target: { value: 'My vegetable beds.' } })
    fireEvent.click(tab(/^Topics/))
    fireEvent.click(tab(/^Your projects/))
    expect(screen.getByLabelText('One line about Garden')).toHaveValue('My vegetable beds.')
    // The assistant still sees two projects until the line is saved.
    expect(tab(/^Your projects/)).toHaveTextContent('2 shared')
    expect(screen.getByText('2 of 5 shared with the AI')).toBeVisible()
  })

  it('lists only the projects that have a line, and offers the others on request', async () => {
    api.loadProjects.mockResolvedValue(FIVE_PROJECTS)
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Your projects/))
    expect(await screen.findByText('2 of 5 shared with the AI')).toBeVisible()
    expect(screen.getByLabelText('One line about Imaging AI')).toBeVisible()
    expect(screen.queryByLabelText('One line about Garden')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Show the other 3 projects' }))
    expect(screen.getByLabelText('One line about Garden')).toBeVisible()
    expect(screen.getByLabelText('One line about Reading list')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Show only the shared projects' }))
    expect(screen.queryByLabelText('One line about Garden')).not.toBeInTheDocument()
  })

  it('says so when no project has a line yet', async () => {
    api.loadProjects.mockResolvedValue(FIVE_PROJECTS.map((row) => ({ ...row, description: '' })))
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Your projects/))
    expect(await screen.findByText('No project has a line yet, so the AI sees none of them.')).toBeVisible()
    expect(screen.getByText('0 of 5 shared with the AI')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Show the other 5 projects' })).toBeVisible()
  })
})

describe('ProfilePage projects and the one Save bar', () => {
  /** Open Your projects, list every project and write a line about Garden. */
  async function writeGardenLine() {
    fireEvent.click(tab(/^Your projects/))
    fireEvent.click(await screen.findByRole('button', { name: 'Show the other 3 projects' }))
    fireEvent.change(screen.getByLabelText('One line about Garden'), { target: { value: 'My vegetable beds.' } })
  }

  beforeEach(() => {
    api.loadProjects.mockResolvedValue(FIVE_PROJECTS)
    api.saveProjects.mockImplementation(async (rows: unknown) => rows)
  })

  it('has one Save bar on the Your projects tab, with no separate Save for the projects', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Your projects/))
    await screen.findByText('2 of 5 shared with the AI')
    expect(screen.queryByRole('button', { name: 'Save projects' })).not.toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Discard changes' })).toHaveLength(1)
  })

  it('saves a projects line typed on its tab when Save profile is pressed on another tab', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    await writeGardenLine()
    fireEvent.click(tab(/^Topics/))
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeEnabled()
    expect(screen.getByText(/You have unsaved changes/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(api.saveProjects).toHaveBeenCalledTimes(1))
    expect(api.saveProjects.mock.calls[0][0]).toContainEqual({ name: 'Garden', description: 'My vegetable beds.', in_vault: true })
    // The profile itself did not change, so it is not sent again.
    expect(api.saveProfile).not.toHaveBeenCalled()
    expect(await screen.findByText(/^Saved\./)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeDisabled()
  })

  it('changes the counts only after the save, not while the reader types', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    await writeGardenLine()
    expect(tab(/^Your projects/)).toHaveTextContent('2 shared')
    expect(screen.getByText('2 of 5 shared with the AI')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(tab(/^Your projects/)).toHaveTextContent('3 shared'))
    expect(screen.getByText('3 of 5 shared with the AI')).toBeVisible()
  })

  it('discards the projects lines together with the profile edits', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.change(statementBox(), { target: { value: 'Changed.' } })
    await writeGardenLine()
    fireEvent.click(screen.getByRole('button', { name: 'Discard changes' }))
    expect(screen.getByLabelText('One line about Garden')).toHaveValue('')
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
    expect(screen.getByLabelText('One line about Garden')).toHaveValue('My vegetable beds.')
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
    await waitFor(() => expect(tab(/^Your projects/)).toHaveTextContent('3 shared'))
    fireEvent.click(tab('About you'))
    expect(statementBox()).toHaveValue('Kept.')
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeEnabled()
  })

  it('warns before the tab is closed while only a projects line is unsaved', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    await screen.findByText('2 of 5 shared with the AI')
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

  it('counts validation problems, including duplicates and unknown sections', () => {
    const good = reply().profile
    expect(countErrors(validateProfile(good))).toBe(0)
    const bad = validateProfile({
      ...good,
      topics: [{ name: 'A', section: 'nope' }, { name: 'a', section: '' }],
      avoid: ['x', 'X', ''],
    })
    // The sections are on their own tab, so the message names it.
    expect(bad.topics[0].section).toBe('Pick one of the sections on the Sections tab, or none.')
    expect(bad.topics[1].name).toBe('This topic is already in the list.')
    expect(bad.avoid[1]).toBeDefined()
    expect(bad.avoid[2]).toBeDefined()
  })
})

describe('ProfilePage sections as rows that open', () => {
  it('draws every section as a row, each open on a first visit because each is the only section of its tab', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    const names: Array<[string, string]> = [
      ['About you', 'About you'],
      ['Sections', 'Sections'],
      ['Topics', 'Topics'],
      ['Leave out', 'Leave out'],
      ['Learned', 'What Spyglass has learned'],
    ]
    for (const [tabName, rowName] of names) {
      fireEvent.click(tab(new RegExp(`^${tabName}`)))
      expect(screen.getByRole('button', { name: rowName })).toHaveAttribute('aria-expanded', 'true')
    }
    // The count of topics and the short note stay on the heading line, outside the row's name.
    fireEvent.click(tab(/^Topics/))
    expect(screen.getByRole('button', { name: 'Topics' })).toHaveTextContent('2')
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

  it('holds the Topics row open while a topic has a problem the reader has to fix', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(tab(/^Topics/))
    fireEvent.click(screen.getByRole('button', { name: 'Topics' }))
    fireEvent.change(screen.getByLabelText('Topic 2'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText('Give this topic a name, or remove it.')).toBeVisible()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Topics' })).toHaveAttribute('aria-disabled', 'true'))
  })

  it('points the About you text to the help topic on where the profile is used', async () => {
    render(<ProfilePage />)
    await screen.findByText(/Spyglass judges/)
    fireEvent.click(screen.getByRole('button', { name: 'Where this text is used' }))
    expect(currentRoute()).toEqual({ name: 'help', task: 'where-your-profile-is-used' })
  })
})
