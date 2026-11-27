// Tests for the help item that explains the two jobs of the AI, which the question marks of the AI
// engines tab open, and for the help text that names the tab.
import { describe, expect, it } from 'vitest'
import { buildHash } from '../router'
import { findTask, HELP_GROUPS } from './tasks'
import { AI_HELP_TASK } from './tasksSetup'

/** Everything the reader sees of a task, without the marks around button names. */
const textOf = (id: string) => {
  const task = findTask(id)
  return [task?.title, task?.purpose, ...(task?.steps ?? []), task?.next].join(' ').replace(/\{\{|\}\}/g, '')
}

describe('the help item "What the AI does in Spyglass"', () => {
  it('exists under Setting up Spyglass, and the address the question marks open names it', () => {
    expect(AI_HELP_TASK).toBe('what-the-ai-does')
    const setup = HELP_GROUPS.find((group) => group.id === 'setup')
    expect(setup?.tasks.map((task) => task.id)).toContain(AI_HELP_TASK)
    expect(findTask(AI_HELP_TASK)?.title).toBe('What the AI does in Spyglass')
    expect(buildHash({ name: 'help', task: AI_HELP_TASK })).toBe('#/help/what-the-ai-does')
    expect(findTask(AI_HELP_TASK)?.target).toEqual({ name: 'settings', section: 'engines' })
  })

  it('explains the two jobs, the cost, and what "then try" means, in full sentences', () => {
    const text = textOf(AI_HELP_TASK)
    expect(text).toContain('Spyglass uses AI for two jobs.')
    expect(text).toContain('The assistant answers your questions about a story, a brief or your Feed')
    expect(text).toContain('on Profile, Following and Settings it carries out what you ask on that page')
    expect(text).toContain('The daily judging runs after each collection')
    expect(text).toContain('reads every new story against your profile')
    expect(text).toContain('from the stories that matter it writes your daily brief')
    expect(text).toContain('The two jobs can use different engines.')
    expect(text).toContain('its engine decides most of the cost')
    expect(text).toMatch(/Then try.*in order.*out of credit, at its limit or not signed in/)
    expect(text).toContain('The names and marks of the AI services belong to their owners and are shown only to identify each service.')
  })

  it('says that the assistants of Profile, Following and Settings can change the engine from a menu, which is the same setting', () => {
    const text = textOf(AI_HELP_TASK)
    expect(text).toContain('the menu at the top of its panel')
    expect(text).toContain('the same setting as the row The assistant')
    const choose = findTask('choose-engine-and-model')?.steps.join(' ') ?? ''
    expect(choose).toContain('the engine control at the top')
    expect(choose).not.toContain('named {{Engine}}')
  })

  it('names the block at the top of the AI engines tab, and the tab no longer has a fold for engines that are not set up', () => {
    expect(findTask(AI_HELP_TASK)?.steps.join(' ')).toContain('{{Which AI does what}}')
    const choose = findTask('choose-engine-and-model')?.steps.join(' ') ?? ''
    expect(choose).toContain('{{AI engines}} tab')
    expect(choose).not.toContain('{{Not set up}}')
    expect(choose).toContain('{{Which AI does what}}')
  })
})
