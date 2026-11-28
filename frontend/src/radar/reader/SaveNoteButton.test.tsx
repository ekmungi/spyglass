// Tests for "Save note" on a story: switched off without a folder, the small window with the file's name
// and the related project, the save, and what the reader is told.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../api/errors'
import { resetNotesFolder } from '../state/notesFolder'
import { SaveNoteButton } from './SaveNoteButton'

const client = vi.hoisted(() => ({ getNotesFolder: vi.fn(), getNotePreview: vi.fn(), saveNote: vi.fn() }))
vi.mock('../api/client', () => client)
const names = vi.hoisted(() => ({ useProjectNames: vi.fn() }))
vi.mock('../filing/useProjectNames', () => names)
const toasts = vi.hoisted(() => ({ toast: vi.fn() }))
vi.mock('../ui', async (importOriginal) => ({ ...(await importOriginal<typeof import('../ui')>()), ...toasts }))

const NAME = '2026-11-28 Soil sensors cut garden water use.md'
const preview = (extra: Record<string, unknown> = {}) => ({ folder: 'C:\\Notes\\Inbox', found: true, name: NAME, project_hint: null, saved: null, ...extra })

beforeEach(() => {
  vi.clearAllMocks()
  client.getNotesFolder.mockResolvedValue({ folder: 'C:\\Notes\\Inbox', found: true })
  client.getNotePreview.mockResolvedValue(preview())
  client.saveNote.mockResolvedValue({ name: NAME, path: `C:\\Notes\\Inbox\\${NAME}`, project: null })
  names.useProjectNames.mockReturnValue(['Garden redesign', 'Kitchen plans'])
})

afterEach(() => resetNotesFolder())

const button = (name = 'Save note') => screen.getByRole('button', { name })

describe('SaveNoteButton', () => {
  it('is switched off without a folder, and its tip says where to choose one', async () => {
    client.getNotesFolder.mockResolvedValue({ folder: null, found: false })
    render(<SaveNoteButton itemId={7} saved={null} />)
    await waitFor(() => expect(client.getNotesFolder).toHaveBeenCalled())
    expect(button()).toBeDisabled()
    expect(button().parentElement).toHaveAttribute('title', 'Choose a folder for saved notes first: Settings, then Saved notes.')
  })

  it('is switched off when the chosen folder is gone', async () => {
    client.getNotesFolder.mockResolvedValue({ folder: 'C:\\Gone', found: false })
    render(<SaveNoteButton itemId={7} saved={null} />)
    await waitFor(() => expect(client.getNotesFolder).toHaveBeenCalled())
    expect(button()).toBeDisabled()
  })

  it('names the file, asks for the related project, and writes the note', async () => {
    render(<SaveNoteButton itemId={7} saved={null} />)
    await waitFor(() => expect(button()).toBeEnabled())
    fireEvent.click(button())
    const window_ = within(await screen.findByRole('dialog', { name: 'Save note' }))
    expect(await window_.findByText(NAME)).toBeInTheDocument()
    expect(window_.getByText(/Spyglass writes one new file into your folder for saved notes\. It never changes or deletes a file of yours\./)).toBeInTheDocument()
    expect(client.getNotePreview).toHaveBeenCalledWith(7, expect.anything())
    fireEvent.click(window_.getByRole('button', { name: 'Save note' }))
    await waitFor(() => expect(client.saveNote).toHaveBeenCalledWith(7, undefined))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(toasts.toast).toHaveBeenCalledWith(`Saved as ${NAME}`)
    expect(button('Note saved')).toBeEnabled()
  })

  it('starts from the project the reader named in their own note, and sends it', async () => {
    client.getNotePreview.mockResolvedValue(preview({ project_hint: 'Garden redesign' }))
    render(<SaveNoteButton itemId={7} saved={null} />)
    await waitFor(() => expect(button()).toBeEnabled())
    fireEvent.click(button())
    const window_ = within(await screen.findByRole('dialog', { name: 'Save note' }))
    await window_.findByText(NAME)
    await waitFor(() => expect(window_.getByText('Garden redesign')).toBeInTheDocument())
    fireEvent.click(window_.getByRole('button', { name: 'Save note' }))
    await waitFor(() => expect(client.saveNote).toHaveBeenCalledWith(7, 'Garden redesign'))
  })

  it('says that a note was saved before, and that saving again writes a second file', async () => {
    client.getNotePreview.mockResolvedValue(preview({ saved: { name: NAME, project: null, at: '2026-11-28T10:00:00' } }))
    render(<SaveNoteButton itemId={7} saved={{ name: NAME, project: null, at: '2026-11-28T10:00:00' }} />)
    await waitFor(() => expect(button('Note saved')).toBeEnabled())
    fireEvent.click(button('Note saved'))
    const window_ = within(await screen.findByRole('dialog', { name: 'Save note' }))
    expect(await window_.findByText(`A note was already saved for this story: ${NAME}. This writes a second file.`)).toBeInTheDocument()
  })

  it('keeps the window open and shows the sentence of the service when the save fails', async () => {
    client.saveNote.mockRejectedValue(new ApiError('Spyglass could not write the note into the folder for saved notes.', { status: 409, kind: 'http', path: '/items/7/note' }))
    render(<SaveNoteButton itemId={7} saved={null} />)
    await waitFor(() => expect(button()).toBeEnabled())
    fireEvent.click(button())
    const window_ = within(await screen.findByRole('dialog', { name: 'Save note' }))
    await window_.findByText(NAME)
    fireEvent.click(window_.getByRole('button', { name: 'Save note' }))
    expect(await window_.findByText('Spyglass could not write the note into the folder for saved notes.')).toBeInTheDocument()
    expect(toasts.toast).not.toHaveBeenCalled()
  })

  it('says where to add projects when there are none', async () => {
    names.useProjectNames.mockReturnValue([])
    render(<SaveNoteButton itemId={7} saved={null} />)
    await waitFor(() => expect(button()).toBeEnabled())
    fireEvent.click(button())
    expect(await screen.findByText('You have no projects yet. You can add them on the Profile page, under Your projects.')).toBeInTheDocument()
  })
})
