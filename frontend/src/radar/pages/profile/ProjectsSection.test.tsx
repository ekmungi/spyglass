// Tests for "Your projects" on the Profile page: the list of kept projects with projects typed by hand, the
// optional folder with its Browse, Read and Forget button, the lines about what was found, and the review
// screen in its three results (several projects, one project, unclear) with the check by the assistant.
import { useState } from 'react'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import type { ProjectRow, ProjectsResponse, ProjectsReview, ReviewRow } from '../../api/types'
import { ProjectsSection } from './ProjectsSection'
import { MAX_DESCRIPTION, projectsProblem, sameProjects } from './projectsDraft'
import { useProjectsDraft } from './useProjectsDraft'

const api = vi.hoisted(() => ({ loadProjectsOverview: vi.fn(), saveProjects: vi.fn() }))
vi.mock('./api', () => api)
const client = vi.hoisted(() => ({ readProjectsFolder: vi.fn(), putProjectsReview: vi.fn(), askAboutFolder: vi.fn(), pickFolder: vi.fn() }))
vi.mock('../../api/client', () => client)

/** A stand-in for the Profile page: it holds the projects, and has a Save and a Discard of its own. */
function Page() {
  const projects = useProjectsDraft()
  const [failure, setFailure] = useState<string | null>(null)
  const save = async () => {
    try {
      await projects.save()
      setFailure(null)
    } catch (cause) {
      setFailure((cause as Error).message)
    }
  }
  return (
    <>
      <ProjectsSection projects={projects} />
      <p>{projects.dirty ? 'Changed' : 'Unchanged'}</p>
      {failure && <p>{failure}</p>}
      <button onClick={() => void save()}>Save</button>
      <button onClick={projects.discard}>Discard</button>
    </>
  )
}

const byHand = (name: string, description = ''): ProjectRow => ({ name, description, in_vault: true, from_folder: false, has_note: false, missing: false })
const fromFolder = (name: string, description = '', missing = false): ProjectRow => ({ name, description, in_vault: true, from_folder: true, has_note: true, missing })

/** What the service answers: the kept projects, and the folder when one is chosen. */
const overview = (projects: ProjectRow[], extra: Partial<ProjectsResponse> = {}): ProjectsResponse => ({
  projects,
  folder: null,
  holds: null,
  folder_found: false,
  inside: null,
  ignored: 0,
  new: [],
  ...extra,
})

const FOLDER = 'C:\\Notes\\Projects'
const row = (name: string, description: string, extra: Partial<ReviewRow> = {}): ReviewRow => ({
  name,
  description,
  files: 12,
  has_note: Boolean(description),
  from_note: Boolean(description),
  ticked: true,
  new: false,
  ...extra,
})

/** The review screen of a folder of three folders, two of which hold their own note. */
const review = (extra: Partial<ProjectsReview> = {}): ProjectsReview => ({
  folder: FOLDER,
  name: 'Projects',
  holds: 'several',
  signs: 'several',
  reason: '2 of the 3 folders inside hold their own project note.',
  first_time: true,
  several: [row('Garden', 'A new plan for the beds.'), row('Kitchen', 'Plans for the kitchen.'), row('Templates', '', { files: 1 })],
  one: row('Projects', ''),
  truncated: false,
  can_ask: false,
  ...extra,
})

beforeEach(() => {
  vi.clearAllMocks()
  api.loadProjectsOverview.mockResolvedValue(overview([byHand('Imaging AI', 'Notes on AI methods for medical imaging.'), byHand('Agent harness')]))
  api.saveProjects.mockImplementation(async (list: ProjectRow[]) => overview(list))
})

const about = (name: string) => screen.getByLabelText(`About ${name}`)
const folderBox = () => screen.getByLabelText('Folder that holds your projects (optional)')
const dialog = () => screen.getByRole('dialog', { name: 'Which of these are projects?' })

describe('ProjectsSection: the list', () => {
  it('explains what the AI sees and lists each kept project with its description', async () => {
    render(<Page />)
    expect(await screen.findByRole('heading', { name: /Your projects/ })).toBeInTheDocument()
    expect(screen.getByText(/Let Spyglass read a folder, add projects by hand, or do both\. The AI sees the name and the description of the projects listed here, and nothing else\./)).toBeInTheDocument()
    expect(await screen.findByText('2 projects')).toBeInTheDocument()
    expect(about('Imaging AI')).toHaveValue('Notes on AI methods for medical imaging.')
    expect(about('Agent harness')).toHaveValue('')
    expect(about('Agent harness')).toHaveAttribute('maxlength', String(MAX_DESCRIPTION))
    expect(MAX_DESCRIPTION).toBe(600)
    expect(screen.getAllByText(/No description yet, so Spyglass can match stories to this project by its name only\./)).toHaveLength(1)
    expect(screen.queryByText(/vault/i)).not.toBeInTheDocument()
  })

  it('lets the reader rename a project typed by hand, but not one from the folder', async () => {
    api.loadProjectsOverview.mockResolvedValue(overview([byHand('Side idea'), fromFolder('Garden', 'Beds.')], { folder: FOLDER, holds: 'several', folder_found: true, inside: 3 }))
    render(<Page />)
    await screen.findByText('2 projects')
    expect(screen.getAllByLabelText('Name of the project')).toHaveLength(1)
    expect(screen.getByLabelText('Name of the project')).toHaveValue('Side idea')
    expect(screen.getByText('Garden')).toBeInTheDocument()
  })

  it('adds a project by hand and saves it through the page', async () => {
    render(<Page />)
    fireEvent.click(await screen.findByRole('button', { name: 'Add a project' }))
    const names = screen.getAllByLabelText('Name of the project')
    fireEvent.change(names[names.length - 1], { target: { value: 'Balcony solar' } })
    fireEvent.change(about('Balcony solar'), { target: { value: 'Two panels on the balcony.' } })
    expect(screen.getByText('Changed')).toBeInTheDocument()
    // The count says what the assistant sees now, so it waits for the save.
    expect(screen.getByText('2 projects')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.saveProjects).toHaveBeenCalledTimes(1))
    expect(api.saveProjects.mock.calls[0][0]).toContainEqual(expect.objectContaining({ name: 'Balcony solar', description: 'Two panels on the balcony.' }))
    expect(await screen.findByText('3 projects')).toBeInTheDocument()
    expect(screen.getByText('Unchanged')).toBeInTheDocument()
  })

  it('refuses to save a row without a name or a name used twice, with a sentence', async () => {
    render(<Page />)
    fireEvent.click(await screen.findByRole('button', { name: 'Add a project' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Give every project a name, or take the empty row off the list.')).toBeInTheDocument()
    const names = screen.getAllByLabelText('Name of the project')
    fireEvent.change(names[names.length - 1], { target: { value: 'imaging ai' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('The project imaging ai is listed twice.')).toBeInTheDocument()
    expect(api.saveProjects).not.toHaveBeenCalled()
  })

  it('takes a project off the list, and Discard brings it back', async () => {
    render(<Page />)
    fireEvent.click(await screen.findByRole('button', { name: 'Take Agent harness off your projects' }))
    expect(screen.queryByLabelText('About Agent harness')).not.toBeInTheDocument()
    expect(screen.getByText('Changed')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Discard' }))
    expect(about('Agent harness')).toBeInTheDocument()
  })

  it('says so when a kept project lost its folder', async () => {
    api.loadProjectsOverview.mockResolvedValue(overview([fromFolder('Gone', 'Was here.', true)], { folder: FOLDER, holds: 'several', folder_found: true, inside: 2 }))
    render(<Page />)
    expect(await screen.findByText('Its folder was not found in your projects folder.')).toBeInTheDocument()
  })

  it('invites a first project when there are none', async () => {
    api.loadProjectsOverview.mockResolvedValue(overview([]))
    render(<Page />)
    expect(await screen.findByText(/No projects yet\. Choose a folder, and Spyglass shows the folders inside it for you to tick\. Or add your projects by hand, without sharing any folder\./)).toBeInTheDocument()
    expect(screen.getByText('Optional')).toBeInTheDocument()
  })

  it('shows a failed load with a way to try again, and a copy without projects', async () => {
    api.loadProjectsOverview.mockRejectedValueOnce(new ApiError('The service did not answer.', { status: 0, kind: 'network', path: '/projects' }))
    const first = render(<Page />)
    expect(await screen.findByText('The service did not answer.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
    first.unmount()
    api.loadProjectsOverview.mockResolvedValue(null)
    render(<Page />)
    expect(await screen.findByText('Projects are not available in this copy of Spyglass yet.')).toBeInTheDocument()
  })
})

describe('ProjectsSection: the folder', () => {
  it('opens the window to choose a folder on Browse, and the review screen for what was chosen', async () => {
    client.pickFolder.mockResolvedValue({ path: FOLDER })
    client.readProjectsFolder.mockResolvedValue(review())
    render(<Page />)
    fireEvent.click(await screen.findByRole('button', { name: 'Browse' }))
    expect(await screen.findByRole('dialog', { name: 'Which of these are projects?' })).toBeInTheDocument()
    expect(client.pickFolder).toHaveBeenCalledWith('projects')
    expect(client.readProjectsFolder).toHaveBeenCalledWith(FOLDER)
  })

  it('changes nothing when the reader closes the window', async () => {
    client.pickFolder.mockResolvedValue({ path: null })
    render(<Page />)
    fireEvent.click(await screen.findByRole('button', { name: 'Browse' }))
    await waitFor(() => expect(client.pickFolder).toHaveBeenCalled())
    expect(client.readProjectsFolder).not.toHaveBeenCalled()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('reads a typed path, and shows the sentence of the service when the folder cannot be read', async () => {
    client.readProjectsFolder.mockRejectedValue(new ApiError('Spyglass cannot find this folder.', { status: 422, kind: 'http', path: '/projects/read' }))
    render(<Page />)
    fireEvent.change(await screen.findByLabelText('Folder that holds your projects (optional)'), { target: { value: 'C:\\nope' } })
    fireEvent.click(screen.getByRole('button', { name: 'Read folder' }))
    expect(await screen.findByText('Spyglass cannot find this folder.')).toBeInTheDocument()
    expect(client.readProjectsFolder).toHaveBeenCalledWith('C:\\nope')
  })

  it('says what was found in the stored folder and offers the review again', async () => {
    api.loadProjectsOverview.mockResolvedValue(
      overview([fromFolder('Garden', 'Beds.'), byHand('Side idea')], { folder: FOLDER, holds: 'several', folder_found: true, inside: 4, ignored: 2, new: ['Balcony'] }),
    )
    client.readProjectsFolder.mockResolvedValue(review({ first_time: false }))
    render(<Page />)
    expect(await screen.findByText('4 folders inside. 1 is your project, 2 are ignored, 1 is new.')).toBeInTheDocument()
    expect(folderBox()).toHaveValue(FOLDER)
    expect(screen.getByText(/1 new folder since you last looked:/)).toBeInTheDocument()
    expect(screen.getByText('Balcony')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Review the list' }))
    expect(await screen.findByRole('dialog', { name: 'Which of these are projects?' })).toBeInTheDocument()
  })

  it('says that a folder kept as one project is not searched, and that a folder is gone', async () => {
    api.loadProjectsOverview.mockResolvedValue(overview([fromFolder('Thesis')], { folder: 'C:\\Thesis', holds: 'one', folder_found: true, inside: 3 }))
    const first = render(<Page />)
    expect(await screen.findByText('This folder counts as one project. The 3 folders inside it are not searched.')).toBeInTheDocument()
    first.unmount()
    api.loadProjectsOverview.mockResolvedValue(overview([fromFolder('Thesis')], { folder: 'C:\\Thesis', holds: 'one', folder_found: false }))
    render(<Page />)
    expect(await screen.findByText('Spyglass cannot find this folder now. Your projects are kept.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Review the list' })).not.toBeInTheDocument()
  })

  it('forgets the folder when the box is emptied, and keeps the projects', async () => {
    api.loadProjectsOverview.mockResolvedValue(overview([fromFolder('Garden')], { folder: FOLDER, holds: 'several', folder_found: true, inside: 1 }))
    api.saveProjects.mockResolvedValue(overview([byHand('Garden')]))
    render(<Page />)
    await screen.findByText('1 project')
    fireEvent.change(folderBox(), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Forget folder' }))
    await waitFor(() => expect(api.saveProjects).toHaveBeenCalledWith(expect.any(Array), true))
    await waitFor(() => expect(folderBox()).toHaveValue(''))
    expect(screen.getByRole('button', { name: 'Browse' })).toBeInTheDocument()
  })

  it('does not read a folder while the list has unsaved changes', async () => {
    render(<Page />)
    fireEvent.change(await screen.findByLabelText('About Agent harness'), { target: { value: 'Tools.' } })
    expect(screen.getByRole('button', { name: 'Browse' })).toBeDisabled()
    expect(screen.getByText('Save or discard your changes to the list first. Then you can read a folder.')).toBeInTheDocument()
  })
})

describe('ProjectsSection: the review screen', () => {
  /** Open the review screen for the given result. */
  async function open(result: ProjectsReview) {
    client.pickFolder.mockResolvedValue({ path: result.folder })
    client.readProjectsFolder.mockResolvedValue(result)
    render(<Page />)
    fireEvent.click(await screen.findByRole('button', { name: 'Browse' }))
    return within(await screen.findByRole('dialog', { name: 'Which of these are projects?' }))
  }

  it('says what Spyglass concluded and why, and proposes every folder ticked the first time', async () => {
    const screenOf = await open(review())
    expect(screenOf.getByText(/Spyglass thinks this folder holds several projects\. 2 of the 3 folders inside hold their own project note\./)).toBeInTheDocument()
    expect(screenOf.getByText(/its project note: a note named like the folder, or named README, index, about, overview or project\. It opened none of your other documents\./)).toBeInTheDocument()
    expect(screenOf.getByRole('button', { name: 'Several projects' })).toHaveAttribute('aria-pressed', 'true')
    expect(screenOf.getAllByRole('checkbox').every((box) => (box as HTMLInputElement).checked)).toBe(true)
    expect(screenOf.getByLabelText('About Garden')).toHaveValue('A new plan for the beds.')
    expect(screenOf.getByText('From the note Garden.md in this folder')).toBeInTheDocument()
    expect(screenOf.getByText('1 file')).toBeInTheDocument()
    expect(screenOf.getByText('3 of 3 ticked. The others are ignored.')).toBeInTheDocument()
    expect(screenOf.getByRole('button', { name: 'Keep 3 projects' })).toBeInTheDocument()
  })

  it('keeps the ticked folders with their descriptions and ignores the rest', async () => {
    const kept = overview([fromFolder('Garden', 'My beds.'), fromFolder('Kitchen', 'Plans for the kitchen.')], { folder: FOLDER, holds: 'several', folder_found: true, inside: 3, ignored: 1 })
    client.putProjectsReview.mockResolvedValue(kept)
    const screenOf = await open(review())
    fireEvent.click(screenOf.getByLabelText('Templates is a project'))
    fireEvent.change(screenOf.getByLabelText('About Garden'), { target: { value: 'My beds.' } })
    expect(screenOf.queryByText('From the note Garden.md in this folder')).not.toBeInTheDocument()
    fireEvent.click(screenOf.getByRole('button', { name: 'Keep 2 projects' }))
    await waitFor(() =>
      expect(client.putProjectsReview).toHaveBeenCalledWith({
        folder: FOLDER,
        holds: 'several',
        kept: [
          { name: 'Garden', description: 'My beds.' },
          { name: 'Kitchen', description: 'Plans for the kitchen.' },
        ],
        ignored: ['Templates'],
      }),
    )
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(folderBox()).toHaveValue(FOLDER)
    expect(screen.getByText('3 folders inside. 2 are your projects, 1 is ignored.')).toBeInTheDocument()
  })

  it('has Select all and Select none, and stores nothing on Cancel', async () => {
    const screenOf = await open(review())
    fireEvent.click(screenOf.getByRole('button', { name: 'Select none' }))
    expect(screenOf.getByRole('button', { name: 'Keep 0 projects' })).toBeInTheDocument()
    fireEvent.click(screenOf.getByRole('button', { name: 'Select all' }))
    expect(screenOf.getByRole('button', { name: 'Keep 3 projects' })).toBeInTheDocument()
    fireEvent.click(screenOf.getByRole('button', { name: 'Cancel' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(client.putProjectsReview).not.toHaveBeenCalled()
  })

  it('switches to one project with one press and keeps the folder itself', async () => {
    client.putProjectsReview.mockResolvedValue(overview([fromFolder('Projects')], { folder: FOLDER, holds: 'one', folder_found: true, inside: 3 }))
    const screenOf = await open(review())
    fireEvent.click(screenOf.getByRole('button', { name: 'One project' }))
    expect(screenOf.getByText(/counts as one project\. Spyglass does not search the folders inside it\./)).toBeInTheDocument()
    expect(screenOf.queryByRole('checkbox')).not.toBeInTheDocument()
    fireEvent.change(screenOf.getByLabelText('About Projects'), { target: { value: 'All of it.' } })
    fireEvent.click(screenOf.getByRole('button', { name: 'Keep 1 project' }))
    await waitFor(() => expect(client.putProjectsReview).toHaveBeenCalledWith({ folder: FOLDER, holds: 'one', kept: [{ name: 'Projects', description: 'All of it.' }], ignored: [] }))
  })

  it('opens on one project when the signs say so', async () => {
    const screenOf = await open(review({ holds: 'one', signs: 'one', reason: 'This folder holds its own project note, Thesis.md.', name: 'Thesis', one: row('Thesis', 'Water use in small farms.') }))
    expect(screenOf.getByText(/Spyglass thinks this folder is one project\. This folder holds its own project note, Thesis\.md\./)).toBeInTheDocument()
    expect(screenOf.getByRole('button', { name: 'One project' })).toHaveAttribute('aria-pressed', 'true')
    expect(screenOf.getByLabelText('About Thesis')).toHaveValue('Water use in small farms.')
    expect(screenOf.getByText('From the note Thesis.md in this folder')).toBeInTheDocument()
  })

  it('keeps earlier choices later and marks a new folder, unticked', async () => {
    const later = review({ first_time: false, several: [row('Balcony', '', { ticked: false, new: true }), row('Garden', 'Reworded', { from_note: false }), row('Templates', '', { ticked: false })] })
    const screenOf = await open(later)
    expect(screenOf.getByText('Your earlier choices are kept. A new folder is not a project until you tick it.')).toBeInTheDocument()
    expect(screenOf.getByText('New')).toBeInTheDocument()
    expect(screenOf.getByLabelText('Balcony is a project')).not.toBeChecked()
    expect(screenOf.getByLabelText('Garden is a project')).toBeChecked()
    expect(screenOf.getByRole('button', { name: 'Keep 1 project' })).toBeInTheDocument()
  })

  it('asks the reader in the unclear case, and keeps nothing until they answer', async () => {
    const unclear = review({ holds: 'unclear', signs: 'unclear', reason: 'None of the 3 folders inside holds its own project note.' })
    const screenOf = await open(unclear)
    expect(screenOf.getByText(/Spyglass could not tell whether this folder is one project or holds several\./)).toBeInTheDocument()
    expect(screenOf.getByText('Is this folder one project, or does it hold several?')).toBeInTheDocument()
    expect(screenOf.getByRole('button', { name: 'Keep 3 projects' })).toBeDisabled()
    expect(screenOf.queryByRole('checkbox')).not.toBeInTheDocument()
    // Without an AI engine there is no button for the assistant.
    expect(screenOf.queryByRole('button', { name: 'Ask the assistant' })).not.toBeInTheDocument()
    fireEvent.click(screenOf.getByRole('button', { name: 'Several projects' }))
    expect(screenOf.getAllByRole('checkbox')).toHaveLength(3)
    expect(screenOf.getByRole('button', { name: 'Keep 3 projects' })).toBeEnabled()
  })

  it('asks the assistant on request, says what is sent, and lets the reader change the answer', async () => {
    client.askAboutFolder.mockResolvedValue({ holds: 'one', reason: 'Chapters and figures are parts of one thesis.' })
    const screenOf = await open(review({ holds: 'unclear', signs: 'unclear', reason: 'None of the 3 folders inside holds its own project note.', can_ask: true }))
    expect(screenOf.getByText('This sends the names of the files and folders in this folder to your AI engine. No file is opened.')).toBeInTheDocument()
    expect(client.askAboutFolder).not.toHaveBeenCalled()
    fireEvent.click(screenOf.getByRole('button', { name: 'Ask the assistant' }))
    expect(await screenOf.findByText(/The assistant thinks this folder is one project: Chapters and figures are parts of one thesis\. You can still change it above\./)).toBeInTheDocument()
    expect(client.askAboutFolder).toHaveBeenCalledWith(FOLDER)
    expect(screenOf.getByRole('button', { name: 'One project' })).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(screenOf.getByRole('button', { name: 'Several projects' }))
    expect(screenOf.getAllByRole('checkbox')).toHaveLength(3)
  })

  it('shows the sentence of the service when the assistant gives no answer or the keep is refused', async () => {
    client.askAboutFolder.mockRejectedValue(new ApiError('The assistant gave no usable answer.', { status: 502, kind: 'http', path: '/projects/ask' }))
    client.putProjectsReview.mockRejectedValue(new ApiError('At most 100 projects can be kept.', { status: 422, kind: 'http', path: '/projects/review' }))
    const screenOf = await open(review({ holds: 'unclear', signs: 'unclear', can_ask: true }))
    fireEvent.click(screenOf.getByRole('button', { name: 'Ask the assistant' }))
    expect(await screenOf.findByText('The assistant gave no usable answer.')).toBeInTheDocument()
    expect(screenOf.getByText('Is this folder one project, or does it hold several?')).toBeInTheDocument()
    fireEvent.click(screenOf.getByRole('button', { name: 'Several projects' }))
    fireEvent.click(screenOf.getByRole('button', { name: 'Keep 3 projects' }))
    expect(await screenOf.findByText('At most 100 projects can be kept.')).toBeInTheDocument()
    expect(dialog()).toBeInTheDocument()
  })

  it('names the note a description came from when it is not named like the folder', async () => {
    const screenOf = await open(review({ several: [row('Parser', 'Turns text into a tree.', { note: 'README.md', has_note: false })] }))
    expect(screenOf.getByText('From the note README.md in this folder')).toBeInTheDocument()
  })

  it('says when the folder holds more folders than are listed', async () => {
    const screenOf = await open(review({ truncated: true }))
    expect(screenOf.getByText('This folder holds more folders than Spyglass lists. Only the first 3 are shown.')).toBeInTheDocument()
  })
})

describe('projects helpers', () => {
  it('compares two lists by name and description', () => {
    expect(sameProjects([byHand('A', 'x')], [byHand('A', 'x')])).toBe(true)
    expect(sameProjects([byHand('A', 'x')], [byHand('A', 'y')])).toBe(false)
    expect(sameProjects([byHand('A')], [byHand('A'), byHand('B')])).toBe(false)
  })

  it('names the first problem of a list', () => {
    expect(projectsProblem([byHand('A'), byHand('B')])).toBeNull()
    expect(projectsProblem([byHand('A'), byHand('  ')])).toBe('Give every project a name, or take the empty row off the list.')
    expect(projectsProblem([byHand('A'), byHand('a')])).toBe('The project a is listed twice.')
  })
})
