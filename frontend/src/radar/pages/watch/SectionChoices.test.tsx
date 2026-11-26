// Tests for where the Watch forms get their section choices: only from the sections stored in the
// profile. With none stored they say a section is added on the Profile page, and link to it.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Track } from '../../api/types'
import { setFetchForTesting } from '../../api/transport'
import { FollowPane } from './FollowPane'
import { serveProfile, TEST_SECTIONS } from './testFixtures'
import { TrackEditDialog } from './TrackEditDialog'

const NO_SECTIONS_SENTENCE = /A section is added on the Profile page/

afterEach(() => {
  cleanup()
  setFetchForTesting(null)
})

describe('FollowPane section choices', () => {
  beforeEach(() => serveProfile())

  it('offers exactly the sections stored in the profile and follows into the chosen one', async () => {
    const onFollow = vi.fn().mockResolvedValue(undefined)
    render(<FollowPane onFollow={onFollow} onBack={() => {}} />)
    const select = await screen.findByLabelText('Section')
    const labels = Array.from((select as HTMLSelectElement).options).map((option) => option.textContent)
    expect(labels).toEqual(TEST_SECTIONS.map((section) => section.label))
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Battery passports' } })
    fireEvent.change(select, { target: { value: 'industry' } })
    fireEvent.click(screen.getByRole('button', { name: 'Follow' }))
    await waitFor(() => expect(onFollow).toHaveBeenCalledWith({ label: 'Battery passports', query: 'Battery passports', section: 'industry' }))
  })

  it('starts on the first stored section', async () => {
    const onFollow = vi.fn().mockResolvedValue(undefined)
    render(<FollowPane onFollow={onFollow} onBack={() => {}} />)
    await screen.findByLabelText('Section')
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Recycling' } })
    fireEvent.click(screen.getByRole('button', { name: 'Follow' }))
    await waitFor(() => expect(onFollow).toHaveBeenCalledWith(expect.objectContaining({ section: 'models' })))
  })
})

describe('FollowPane with no section stored', () => {
  beforeEach(() => serveProfile([]))

  it('says a section is added on the Profile page, links to it, and cannot follow', async () => {
    const onFollow = vi.fn()
    render(<FollowPane onFollow={onFollow} onBack={() => {}} />)
    expect(await screen.findByText(NO_SECTIONS_SENTENCE)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open the Profile page' })).toHaveAttribute('href', '#/profile')
    expect(screen.queryByLabelText('Section')).toBeNull()
    expect(screen.getByRole('button', { name: 'Follow' })).toBeDisabled()
    expect(onFollow).not.toHaveBeenCalled()
  })
})

const track: Track = {
  id: 7,
  label: 'Polyp detection',
  query: 'polyp detection AI',
  section: 'health',
  section_label: 'Healthcare and devices',
  kind: 'topic',
  active: true,
  created_at: '2026-11-01T08:00:00Z',
  from_item_id: null,
  last_run_at: null,
  last_new: 0,
  recent: [],
}

describe('TrackEditDialog section choices', () => {
  it('offers exactly the stored sections', async () => {
    serveProfile()
    render(<TrackEditDialog track={track} onClose={() => {}} onSave={async () => {}} />)
    const select = await screen.findByLabelText('Section')
    expect(Array.from((select as HTMLSelectElement).options).map((option) => option.value)).toEqual(['models', 'health', 'industry'])
  })

  it('keeps a section the profile no longer lists selectable, so saving does not move the topic', async () => {
    serveProfile([TEST_SECTIONS[0]])
    const onSave = vi.fn().mockResolvedValue(undefined)
    render(<TrackEditDialog track={track} onClose={() => {}} onSave={onSave} />)
    const select = await screen.findByLabelText('Section')
    expect(Array.from((select as HTMLSelectElement).options).map((option) => option.value)).toEqual(['health', 'models'])
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    await waitFor(() => expect(onSave).toHaveBeenCalledWith({ label: 'Polyp detection', query: 'polyp detection AI', section: 'health' }))
  })

  it('says a section is added on the Profile page when none is stored, and still saves the topic where it is', async () => {
    serveProfile([])
    const onSave = vi.fn().mockResolvedValue(undefined)
    render(<TrackEditDialog track={{ ...track, section: '' }} onClose={() => {}} onSave={onSave} />)
    expect(await screen.findByText(NO_SECTIONS_SENTENCE)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open the Profile page' })).toHaveAttribute('href', '#/profile')
    expect(screen.queryByLabelText('Section')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    await waitFor(() => expect(onSave).toHaveBeenCalledWith({ label: 'Polyp detection', query: 'polyp detection AI', section: '' }))
  })
})
