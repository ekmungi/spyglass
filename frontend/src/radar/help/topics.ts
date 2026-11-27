// The "How Spyglass works" group in reading order, with lookup and search helpers for the Help page. The content
// lives in topicsStories.ts, topicsAi.ts and topicsData.ts.
import { PAGE_ASSISTANTS, PROFILE_USE, WHICH_AI } from './topicsAi'
import { AREAS_AND_SOURCES } from './topicsAreas'
import { DATA_KEPT, LEAVES_COMPUTER } from './topicsData'
import { READING_ITEM, SEND_IN, STORY_TO_BRIEF, WATCH_LIST } from './topicsStories'
import type { DescriptionBlock, HelpTopic, HelpTopicGroup } from './types'

/** Every topic, in the order the page shows them: the path of a story first, then the AI, then your data. */
export const HELP_TOPICS: HelpTopic[] = [
  STORY_TO_BRIEF,
  AREAS_AND_SOURCES,
  PROFILE_USE,
  WHICH_AI,
  PAGE_ASSISTANTS,
  LEAVES_COMPUTER,
  SEND_IN,
  WATCH_LIST,
  READING_ITEM,
  DATA_KEPT,
]

/** The id of the topic about where the profile is used; the Profile page's About you part points to it. */
export const PROFILE_USE_TOPIC = PROFILE_USE.id

/** The id of the topic about which AI does what; the help item about the AI points to it too. */
export const WHICH_AI_TOPIC = WHICH_AI.id

/** The group shown before the task groups. */
export const TOPIC_GROUP: HelpTopicGroup = {
  id: 'how-it-works',
  heading: 'How Spyglass works',
  intro: 'How the parts connect: each one gives the answer first, then a chart of the steps and who does each one.',
  topics: HELP_TOPICS,
}

/** The topic with this id, or undefined. */
export function findTopic(id: string | undefined): HelpTopic | undefined {
  return id === undefined ? undefined : HELP_TOPICS.find((topic) => topic.id === id)
}

/** The words of a description block, for search. */
function blockText(block: DescriptionBlock): string {
  return block.kind === 'text' ? block.text : [block.caption, ...block.head, ...block.rows.flat()].join(' ')
}

/** The text a search looks in: title, answer, every step, the description and the keywords, lowercase. */
function haystack(topic: HelpTopic): string {
  const steps = topic.flow.flatMap((item) => [item, ...(item.alongside ? [item.alongside] : [])]).flatMap((step) => [step.name, step.text])
  return [topic.title, topic.answer, ...steps, ...topic.description.map(blockText), ...(topic.keywords ?? [])].join(' ').toLowerCase()
}

/** The topics that contain every word of the query; all of them for an empty query. */
export function filterTopics(query: string): HelpTopic[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  return HELP_TOPICS.filter((topic) => words.every((word) => haystack(topic).includes(word)))
}
