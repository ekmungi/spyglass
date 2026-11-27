// Tests for the "How Spyglass works" group: every topic has a title, an answer sentence, a flow of at least three
// steps and a description; the wording rules hold (short names, short sentences, no internal terms); every link
// target and every related topic exists; and no topic id is also a task id.
import { describe, expect, it } from 'vitest'
import { buildHash, parseHash } from '../router'
import { AI_HELP_TASK } from './tasksSetup'
import { filterTopics, findTopic, HELP_TOPICS, TOPIC_GROUP } from './topics'
import { HELP_TASKS } from './tasks'
import type { DescriptionBlock, FlowItem, FlowStep } from './types'

const words = (text: string) => text.trim().split(/\s+/).filter(Boolean)

/** Every step of a flow, the second step of a pair included. */
const steps = (flow: FlowItem[]): FlowStep[] => flow.flatMap((item) => (item.alongside ? [item, item.alongside] : [item]))

/** All the visible words of a topic, for the checks on wording. */
function textOf(topic: (typeof HELP_TOPICS)[number]): string {
  const blocks = topic.description.map((block: DescriptionBlock) =>
    block.kind === 'text' ? block.text : [block.caption, ...block.head, ...block.rows.flat()].join(' '),
  )
  return [topic.title, topic.answer, ...steps(topic.flow).flatMap((step) => [step.name, step.text]), ...blocks].join(' ')
}

describe('the topics', () => {
  it('has the ten topics, in order, each with a stable address-safe id', () => {
    expect(HELP_TOPICS.map((topic) => topic.id)).toEqual([
      'how-a-story-reaches-your-brief',
      'how-areas-and-sources-fit',
      'where-your-profile-is-used',
      'which-ai-does-what',
      'what-the-page-assistants-can-do',
      'what-leaves-your-computer',
      'what-you-send-in-yourself',
      'how-the-watch-list-works',
      'how-reading-an-item-works',
      'where-your-data-is-kept',
    ])
    for (const topic of HELP_TOPICS) expect(parseHash(`#/help/${topic.id}`)).toEqual({ name: 'help', task: topic.id })
  })

  it('uses no id that a task already uses', () => {
    const taken = new Set(HELP_TASKS.map((task) => task.id))
    for (const topic of HELP_TOPICS) expect(taken.has(topic.id), topic.id).toBe(false)
  })

  it('gives every topic a title, one answer sentence, a flow of at least three steps and a description', () => {
    for (const topic of HELP_TOPICS) {
      expect(topic.title.length, topic.id).toBeGreaterThan(5)
      expect(topic.answer.trim().endsWith('.'), topic.id).toBe(true)
      expect((topic.answer.match(/[.!?](\s|$)/g) ?? []).length, `${topic.id}: the answer is one sentence`).toBe(1)
      expect(topic.flowLabel.length, topic.id).toBeGreaterThan(5)
      expect(topic.flow.length, topic.id).toBeGreaterThanOrEqual(3)
      expect(topic.description.length, topic.id).toBeGreaterThan(0)
    }
  })

  it('keeps each step name to two to five words and each step sentence to at most 25 words and two sentences', () => {
    const problems: string[] = []
    for (const topic of HELP_TOPICS) {
      for (const step of steps(topic.flow)) {
        const name = words(step.name).length
        const length = words(step.text).length
        if (name < 2 || name > 5) problems.push(`${topic.id}: name "${step.name}" has ${name} words`)
        if (length > 25) problems.push(`${topic.id}: "${step.name}" has ${length} words`)
        if (!step.text.trim().endsWith('.')) problems.push(`${topic.id}: "${step.name}" does not end with a full stop`)
        if ((step.text.match(/[.!?](\s|$)/g) ?? []).length > 2) problems.push(`${topic.id}: "${step.name}" has more than two sentences`)
      }
    }
    expect(problems).toEqual([])
  })

  it('names a doer on most steps and never repeats a step name inside a flow', () => {
    for (const topic of HELP_TOPICS) {
      const all = steps(topic.flow)
      expect(all.filter((step) => step.by).length, topic.id).toBeGreaterThanOrEqual(Math.ceil(all.length / 2))
      const names = topic.flow.map((item) => item.name)
      expect(new Set(names).size, topic.id).toBe(names.length)
    }
  })

  it('uses plain words: no code terms, no file names, no record numbers and no personal paths', () => {
    const banned = /\b(LLM|API|endpoint|JSON|SQLite|HTTP|OAuth|webhook|regex|\.py|\.tsx?|\.json)\b|SPEC-\d|DEC-\d|ISS-\d|F-\d{2,}|R-\d{3}|C:\\|\/Users\//i
    for (const topic of HELP_TOPICS) expect(textOf(topic), topic.id).not.toMatch(banned)
  })

  it('writes every table with as many cells in a row as it has heads', () => {
    for (const topic of HELP_TOPICS) {
      for (const block of topic.description) {
        if (block.kind !== 'table') continue
        expect(block.rows.length, topic.id).toBeGreaterThan(0)
        for (const row of block.rows) expect(row.length, `${topic.id}: ${row[0]}`).toBe(block.head.length)
      }
    }
  })

  it('points only at topics that exist and at screens the router can open', () => {
    for (const topic of HELP_TOPICS) {
      for (const id of topic.related ?? []) expect(findTopic(id), `${topic.id} -> ${id}`).toBeDefined()
      for (const link of topic.links ?? []) {
        expect(link.label.length, topic.id).toBeGreaterThan(3)
        expect(parseHash(buildHash(link.target)), `${topic.id}: ${link.label}`).toEqual(link.target)
      }
    }
  })

  it('is the first group of the page, with a heading of its own', () => {
    expect(TOPIC_GROUP.heading).toBe('How Spyglass works')
    expect(TOPIC_GROUP.topics).toBe(HELP_TOPICS)
  })
})

describe('the words of the topics', () => {
  it('never uses the old words section or topic for what the reader follows, and names the five kinds of source', () => {
    for (const topic of HELP_TOPICS) expect(textOf(topic), topic.id).not.toMatch(/\bsections?\b|\btopics?\b/i)
    const fit = textOf(findTopic('how-areas-and-sources-fit') as (typeof HELP_TOPICS)[number])
    for (const kind of ['Authorities', 'Organisations', 'Research', 'News', 'Voices']) expect(fit).toContain(kind)
    expect(fit).toMatch(/not yet assigned/i)
    expect(fit).toMatch(/every story is judged against all your areas/i)
  })

  it('never says that nothing is searched without saying, in the same topic, what an upgraded data folder still searches', () => {
    for (const topic of HELP_TOPICS) {
      const text = textOf(topic)
      if (/never search|not searched|runs no news search|no news search/i.test(text)) expect(text, topic.id).toMatch(/earlier release|upgraded/i)
    }
  })

  it('says that a default is a default, and names no Watch page that no longer exists', () => {
    for (const topic of HELP_TOPICS) {
      expect(textOf(topic), topic.id).not.toMatch(/every two hours(?! by default)/i)
      expect(textOf(topic), topic.id).not.toMatch(/Watch page/)
    }
  })

  it('says that the earlier way is shown only for a data folder that already has names or searches', () => {
    const earlier = findTopic('how-the-watch-list-works')
    expect(earlier?.title).toBe('Names and searches (the earlier way)')
    expect(textOf(earlier as (typeof HELP_TOPICS)[number])).toMatch(/already has/)
  })

  it('says that the Following assistant never creates a search', () => {
    expect(textOf(findTopic('what-the-page-assistants-can-do') as (typeof HELP_TOPICS)[number])).toMatch(/never create/)
  })
})

describe('the topic "Which AI does what"', () => {
  it('says that the assistants of Profile, Following and Settings change the engine from a menu', () => {
    const text = JSON.stringify(findTopic('which-ai-does-what')?.description)
    expect(text).toContain('from the menu at the top of their panel')
    expect(text).toContain('the same setting as The assistant')
  })
})

describe('finding topics', () => {
  it('finds a topic by id and returns undefined for an unknown id', () => {
    expect(findTopic('which-ai-does-what')?.title).toBe('Which AI does what')
    expect(findTopic('nope')).toBeUndefined()
    expect(findTopic(undefined)).toBeUndefined()
  })

  it('filters by every word of the query, across title, flow and description', () => {
    expect(filterTopics('')).toHaveLength(HELP_TOPICS.length)
    expect(filterTopics('zzzzqqq')).toHaveLength(0)
    expect(filterTopics('watch list').map((topic) => topic.id)).toContain('how-the-watch-list-works')
    expect(filterTopics('kind general').map((topic) => topic.id)).toContain('how-areas-and-sources-fit')
    expect(filterTopics('key store').map((topic) => topic.id)).toContain('where-your-data-is-kept')
  })

  it('names the AI-engines question mark target and the topic it now also points to', () => {
    expect(AI_HELP_TASK).toBe('what-the-ai-does')
    expect(findTopic('which-ai-does-what')).toBeDefined()
  })
})
