// Tests for the Settings part "Saved notes": the one folder with its Browse, Save and Forget button, the
// sentences about what Spyglass writes, and the example of a note.
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import { resetNotesFolder } from '../../state/notesFolder'
import { NotesSection } from './NotesSection'

const client = vi.hoisted(() => ({ getNotesFolder: vi.fn(), putNotesFolder: vi.fn(), pickFolder: vi.fn() }))
vi.mock('../../api/client', () => client)

const FOLDER = 'C:\\Notes\\Inbox'
const box = () => screen.getByLabelText('Folder for saved notes')

beforeEach(() => {
  vi.clearAllMocks()
  window.localStorage.clear()
  client.getNotesFolder.mockResolvedValue({ folder: null, found: false })
  client.putNotesFolder.mockImplementation(async (folder: string) => ({ folder: folder || null, found: Boolean(folder) }))
})

afterEach(() => resetNotesFolder())

describe('NotesSection', () => {
  it('says what Spyglass writes, and that Save note is switched off without a folder', async () => {
    render(<NotesSection />)
    expect(screen.getByText(/When you save a story or a paper, Spyglass writes one new note file into this folder\. It never changes or deletes a file of yours, and it writes only new notes, only into this folder\./)).toBeInTheDocument()
    expect(await screen.findByText('Until you choose a folder, the button "Save note" on a story is switched off.')).toBeInTheDocument()
    expect(box()).toHaveValue('')
    expect(screen.queryByText('See what a saved note looks like')).not.toBeInTheDocument()
  })

  it('stores the folder chosen in the window, and offers the example of a note', async () => {
    client.pickFolder.mockResolvedValue({ path: FOLDER })
    render(<NotesSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Browse' }))
    await waitFor(() => expect(client.putNotesFolder).toHaveBeenCalledWith(FOLDER))
    expect(client.pickFolder).toHaveBeenCalledWith('notes')
    expect(await screen.findByText('Folder saved.')).toBeInTheDocument()
    expect(box()).toHaveValue(FOLDER)
    expect(screen.getByText('See what a saved note looks like')).toBeInTheDocument()
    expect(screen.queryByText(/is switched off\.$/)).not.toBeInTheDocument()
  })

  it('changes nothing when the reader closes the window', async () => {
    client.pickFolder.mockResolvedValue({ path: null })
    render(<NotesSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Browse' }))
    await waitFor(() => expect(client.pickFolder).toHaveBeenCalled())
    expect(client.putNotesFolder).not.toHaveBeenCalled()
  })

  it('saves a typed path, and keeps what was typed when the service refuses it', async () => {
    client.putNotesFolder.mockRejectedValueOnce(new ApiError('Spyglass cannot find this folder.', { status: 422, kind: 'http', path: '/notes/folder' }))
    render(<NotesSection />)
    fireEvent.change(box(), { target: { value: 'C:\\nope' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Spyglass cannot find this folder.')).toBeInTheDocument()
    expect(box()).toHaveValue('C:\\nope')
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Folder saved.')).toBeInTheDocument()
  })

  it('forgets the folder when the box is emptied', async () => {
    client.getNotesFolder.mockResolvedValue({ folder: FOLDER, found: true })
    render(<NotesSection />)
    await waitFor(() => expect(box()).toHaveValue(FOLDER))
    fireEvent.change(box(), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Forget folder' }))
    await waitFor(() => expect(client.putNotesFolder).toHaveBeenCalledWith(''))
    expect(await screen.findByText('Folder forgotten. Save note is switched off.')).toBeInTheDocument()
  })

  it('says so when the stored folder cannot be found now', async () => {
    client.getNotesFolder.mockResolvedValue({ folder: FOLDER, found: false })
    render(<NotesSection />)
    expect(await screen.findByText(/Spyglass cannot find this folder now\./)).toBeInTheDocument()
  })

  it('reports that the window could not be opened', async () => {
    client.pickFolder.mockRejectedValue(new ApiError('Browse works on Windows only. Type the path in the box.', { status: 501, kind: 'http', path: '/desktop/pick-folder' }))
    render(<NotesSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'Browse' }))
    expect(await screen.findByText('Browse works on Windows only. Type the path in the box.')).toBeInTheDocument()
  })
})
