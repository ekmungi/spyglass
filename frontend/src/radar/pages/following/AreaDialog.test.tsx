// Tests for the dialog that adds and edits an area: the two fields, the two ways to add (with or without
// asking for sources), the details as chips that can be added and removed, and a refusal shown in place.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../api/errors'
import { AreaDialog } from './AreaDialog'
import { anArea, aView } from './testKit'

const api = vi.hoisted(() => ({ addArea: vi.fn(), updateArea: vi.fn(), setAreaDetails: vi.fn(), loadFollowing: vi.fn() }))
vi.mock('./api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./api')>()), ...api }))

const onDone = vi.fn()
const onPartial = vi.fn()
const onClose = vi.fn()

const imaging = anArea({ key: 'imaging', label: 'Medical imaging', description: 'Imaging AI.', details: ['Radiology AI', 'Endoscopy'] })

function openWith(area = null as ReturnType<typeof anArea> | null) {
  render(<AreaDialog open area={area} onClose={onClose} onDone={onDone} onPartial={onPartial} />)
  return screen.getByRole('dialog')
}

beforeEach(() => {
  vi.clearAllMocks()
  api.addArea.mockImplementation(async (label: string, description: string) => anArea({ key: 'new', label, description }))
  api.updateArea.mockImplementation(async (key: string, patch: { label?: string; description?: string }) => anArea({ ...imaging, key, ...patch }))
  api.setAreaDetails.mockImplementation(async (key: string, details: string[]) => anArea({ ...imaging, key, details }))
  // The details the service holds now: the same as when the dialog opened, unless a test says otherwise.
  api.loadFollowing.mockImplementation(async () => aView({ areas: [imaging] }))
})

describe('adding an area', () => {
  it('has a name, "What you want to know about it", and the two buttons that add', () => {
    const dialog = openWith()
    expect(within(dialog).getByRole('heading', { name: 'Add an area' })).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Name')).toHaveValue('')
    expect(within(dialog).getByLabelText('What you want to know about it')).toHaveValue('')
    expect(within(dialog).getByRole('button', { name: 'Add' })).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Add and find sources' })).toBeInTheDocument()
    // Details belong to an area that exists; a new one has none to edit yet.
    expect(within(dialog).queryByLabelText('Add a detail')).not.toBeInTheDocument()
  })

  it('adds the area with its trimmed name and description, and reports that no sources were asked for', async () => {
    const dialog = openWith()
    fireEvent.change(within(dialog).getByLabelText('Name'), { target: { value: '  Space policy ' } })
    fireEvent.change(within(dialog).getByLabelText('What you want to know about it'), { target: { value: ' Rules for space. ' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(api.addArea).toHaveBeenCalledWith('Space policy', 'Rules for space.'))
    await waitFor(() => expect(onDone).toHaveBeenCalledWith(expect.objectContaining({ label: 'Space policy' }), false))
  })

  it('reports that the reader wants sources found when "Add and find sources" is pressed', async () => {
    const dialog = openWith()
    fireEvent.change(within(dialog).getByLabelText('Name'), { target: { value: 'Space policy' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add and find sources' }))
    await waitFor(() => expect(onDone).toHaveBeenCalledWith(expect.objectContaining({ label: 'Space policy' }), true))
  })

  it('asks for a name and sends nothing while there is none', () => {
    const dialog = openWith()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add' }))
    expect(within(dialog).getByText('Give the area a name.')).toBeInTheDocument()
    expect(api.addArea).not.toHaveBeenCalled()
  })

  it('shows the sentence of the service when it refuses, and keeps what was typed', async () => {
    api.addArea.mockRejectedValue(new ApiError('There is already an area with this name.', { status: 422, kind: 'http', path: '/following/areas' }))
    const dialog = openWith()
    fireEvent.change(within(dialog).getByLabelText('Name'), { target: { value: 'Medical imaging' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add' }))
    expect(await within(dialog).findByText('There is already an area with this name.')).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Name')).toHaveValue('Medical imaging')
    expect(onDone).not.toHaveBeenCalled()
  })
})

describe('editing an area', () => {
  it('starts from the area, shows its details as chips, and has Save instead of the two add buttons', () => {
    const dialog = openWith(imaging)
    expect(within(dialog).getByRole('heading', { name: 'Edit Medical imaging' })).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Name')).toHaveValue('Medical imaging')
    expect(within(dialog).getByLabelText('What you want to know about it')).toHaveValue('Imaging AI.')
    const details = within(dialog).getByRole('list', { name: 'Details' })
    expect(within(details).getAllByRole('listitem').map((item) => item.querySelector('.r-pill')?.textContent)).toEqual(['Radiology AI', 'Endoscopy'])
    expect(within(dialog).getByRole('button', { name: 'Save' })).toBeInTheDocument()
    expect(within(dialog).queryByRole('button', { name: 'Add and find sources' })).not.toBeInTheDocument()
  })

  it('removes a detail with its button and adds one with Enter, then saves the whole list', async () => {
    const dialog = openWith(imaging)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Remove detail Endoscopy' }))
    const field = within(dialog).getByLabelText('Add a detail')
    fireEvent.change(field, { target: { value: 'Surgical robots' } })
    fireEvent.keyDown(field, { key: 'Enter' })
    expect(field).toHaveValue('')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.setAreaDetails).toHaveBeenCalledWith('imaging', ['Radiology AI', 'Surgical robots']))
    // The name and description did not change, so they are not sent again.
    expect(api.updateArea).not.toHaveBeenCalled()
    await waitFor(() => expect(onDone).toHaveBeenCalled())
  })

  it('saves a new name and description in one call and sends no details when they did not change', async () => {
    const dialog = openWith(imaging)
    fireEvent.change(within(dialog).getByLabelText('Name'), { target: { value: 'Imaging and robots' } })
    fireEvent.change(within(dialog).getByLabelText('What you want to know about it'), { target: { value: 'New words.' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.updateArea).toHaveBeenCalledWith('imaging', { label: 'Imaging and robots', description: 'New words.' }))
    expect(api.setAreaDetails).not.toHaveBeenCalled()
  })

  it('refuses a detail that is already there, ignoring capital letters', () => {
    const dialog = openWith(imaging)
    const field = within(dialog).getByLabelText('Add a detail')
    fireEvent.change(field, { target: { value: 'radiology ai' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Add detail' }))
    expect(within(dialog).getByText('This detail is already there.')).toBeInTheDocument()
    expect(within(dialog).getAllByRole('listitem')).toHaveLength(2)
  })

  it('closes without saving anything when the reader cancels', () => {
    const dialog = openWith(imaging)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(onClose).toHaveBeenCalled()
    expect(api.updateArea).not.toHaveBeenCalled()
    expect(api.setAreaDetails).not.toHaveBeenCalled()
  })
})

describe('saving an area in one step', () => {
  it('saves a new name and new details with one press of Save', async () => {
    const dialog = openWith(imaging)
    fireEvent.change(within(dialog).getByLabelText('Name'), { target: { value: 'Imaging and robots' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Remove detail Endoscopy' }))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1))
    expect(api.updateArea).toHaveBeenCalledWith('imaging', { label: 'Imaging and robots', description: 'Imaging AI.' })
    expect(api.setAreaDetails).toHaveBeenCalledWith('imaging', ['Radiology AI'])
    expect(onPartial).not.toHaveBeenCalled()
  })

  it('says what was saved when the second call fails, loads the page again, and sends only the missing part on a second try', async () => {
    api.setAreaDetails.mockRejectedValueOnce(new ApiError('The details could not be saved.', { status: 500, kind: 'http', path: '/x' }))
    const dialog = openWith(imaging)
    fireEvent.change(within(dialog).getByLabelText('Name'), { target: { value: 'Imaging and robots' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Remove detail Endoscopy' }))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    expect(await within(dialog).findByText('The name and description were saved, but the details were not: The details could not be saved.')).toBeInTheDocument()
    expect(onPartial).toHaveBeenCalledTimes(1)
    expect(onDone).not.toHaveBeenCalled()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1))
    // The name was saved the first time and is not sent again.
    expect(api.updateArea).toHaveBeenCalledTimes(1)
    expect(api.setAreaDetails).toHaveBeenCalledTimes(2)
  })

  it('keeps a detail that was added elsewhere while the dialog was open, instead of overwriting the whole list', async () => {
    api.loadFollowing.mockImplementation(async () => aView({ areas: [{ ...imaging, details: ['Radiology AI', 'Endoscopy', 'Added by the assistant'] }] }))
    const dialog = openWith(imaging)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Remove detail Endoscopy' }))
    const field = within(dialog).getByLabelText('Add a detail')
    fireEvent.change(field, { target: { value: 'Surgical robots' } })
    fireEvent.keyDown(field, { key: 'Enter' })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.setAreaDetails).toHaveBeenCalledWith('imaging', ['Radiology AI', 'Added by the assistant', 'Surgical robots']))
  })
})
