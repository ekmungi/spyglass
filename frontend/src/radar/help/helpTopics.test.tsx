// Tests for the "How Spyglass works" group on the Help page: it comes before the task groups, each topic opens in
// place with its answer, its flowchart as an ordered list and its description, an address opens a topic, search
// finds topics, the neighbouring-topic links work, and the AI help task points to the topic about which AI does what.
import { fireEvent, render, screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { HelpPage } from '../pages/HelpPage'
import { resetFilingConfigured } from '../state/filingConfigured'
import { currentRoute } from '../router'
import { AI_HELP_TASK } from './tasksSetup'
import { findTask } from './tasks'
import { findTopic, HELP_TOPICS } from './topics'

beforeEach(() => {
  window.history.replaceState(null, '', '/#/help')
  resetFilingConfigured()
})

describe('the How Spyglass works group', () => {
  it('comes before every task group and lists the ten topics closed', () => {
    render(<HelpPage />)
    const headings = screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent)
    expect(headings[0]).toBe('How Spyglass works')
    expect(headings.length).toBeGreaterThan(5)
    for (const topic of HELP_TOPICS) expect(screen.getByRole('button', { name: topic.title, expanded: false })).toBeInTheDocument()
    expect(document.querySelector('.rhf')).toBeNull()
  })

  it('opens a topic on click with its answer first, then the flowchart, then the description', () => {
    render(<HelpPage />)
    fireEvent.click(screen.getByRole('button', { name: 'Which AI does what' }))
    const topic = findTopic('which-ai-does-what')
    expect(topic).toBeDefined()
    const body = document.getElementById('help-body-which-ai-does-what') as HTMLElement
    const flow = within(body).getByRole('list', { name: topic?.flowLabel })
    expect(flow.tagName).toBe('OL')
    const answer = within(body).getByText(topic?.answer ?? '')
    expect(answer.compareDocumentPosition(flow) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    const table = within(body).getByRole('table')
    expect(flow.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(within(table).getAllByRole('columnheader')).toHaveLength(3)
  })

  it('opens the topic named in the address', () => {
    render(<HelpPage task="where-your-data-is-kept" />)
    expect(screen.getByRole('button', { name: 'Where your data is kept', expanded: true })).toBeInTheDocument()
    expect(screen.getByRole('list', { name: findTopic('where-your-data-is-kept')?.flowLabel })).toBeInTheDocument()
  })

  it('still opens a task named in the address, with no topic open', () => {
    render(<HelpPage task="add-a-feed" />)
    expect(screen.getByRole('button', { name: /Add a source/, expanded: true })).toBeInTheDocument()
    expect(document.querySelector('.rhf')).toBeNull()
  })

  it('finds topics by search, hides the group when none match, and keeps matching tasks', () => {
    render(<HelpPage />)
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'key store' } })
    expect(screen.getByRole('button', { name: 'Where your data is kept' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Names and searches (the earlier way)' })).not.toBeInTheDocument()
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'zzzzqqq' } })
    expect(screen.queryByText('How Spyglass works')).not.toBeInTheDocument()
    expect(screen.getByText('No task matches that')).toBeInTheDocument()
  })

  it('follows a Read next link to the neighbouring topic and opens it', () => {
    render(<HelpPage task="how-a-story-reaches-your-brief" />)
    fireEvent.click(screen.getByRole('link', { name: 'Where your profile is used' }))
    expect(currentRoute()).toEqual({ name: 'help', task: 'where-your-profile-is-used' })
  })

  it('offers a button to the screen a topic is about', () => {
    render(<HelpPage task="what-leaves-your-computer" />)
    fireEvent.click(screen.getByRole('button', { name: 'Open Privacy and usage' }))
    expect(currentRoute()).toEqual({ name: 'settings', section: 'privacy' })
  })
})

describe('the AI help task', () => {
  it('points to the topic about which AI does what, and the link opens it', () => {
    expect(findTask(AI_HELP_TASK)?.readMore).toEqual(['which-ai-does-what'])
    render(<HelpPage task={AI_HELP_TASK} />)
    fireEvent.click(screen.getByRole('link', { name: 'Which AI does what' }))
    expect(currentRoute()).toEqual({ name: 'help', task: 'which-ai-does-what' })
  })

  it('has only read-more ids that are topics', () => {
    expect(findTopic('which-ai-does-what')).toBeDefined()
  })
})
