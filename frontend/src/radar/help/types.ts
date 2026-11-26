// Types for the How to page: a task, its steps and its group. The content lives in tasks*.ts.
import type { Route } from '../router'

/** One how-to task. Step text marks button and menu names as {{Name}}, shown in a distinct style. */
export interface HelpTask {
  /** Stable id, also used in the address (#/help/add-a-feed). Lowercase words joined by hyphens. */
  id: string
  title: string
  /** One sentence on what the task is for. */
  purpose: string
  /** Numbered steps naming buttons and menus exactly as the screen does. */
  steps: string[]
  /** One sentence on what Spyglass does next, stated as a mechanism. */
  next: string
  /** The screen (and state, where the router allows) the "Take me there" button opens. */
  target: Route
  /** Extra words the search also matches. */
  keywords?: string[]
  /**
   * The feature this task needs. A task that needs filing is left out of the page, and its address
   * says it is not set up, unless filing into a notes vault is set up on this Spyglass.
   */
  needs?: 'filing'
  /** Ids of "How Spyglass works" topics the open task points to ("Read more"). */
  readMore?: string[]
}

/** Who does a step of a flow: the reader, Spyglass itself, or an AI model. */
export type FlowDoer = 'you' | 'spyglass' | 'ai'

/** One step of a flow: a short name, one sentence and, where it helps, who does it. */
export interface FlowStep {
  /** Two to five words. */
  name: string
  /** One sentence, at most 25 words. */
  text: string
  by?: FlowDoer
}

/** A step, or (with `alongside`) two steps that happen at the same time and are drawn side by side. */
export interface FlowItem extends FlowStep {
  alongside?: FlowStep
}

/** One block of a topic's description: a paragraph or a small table. */
export type DescriptionBlock = { kind: 'text'; text: string } | { kind: 'table'; caption: string; head: string[]; rows: string[][] }

/** One "How Spyglass works" topic: the answer first, a flowchart, then the description. */
export interface HelpTopic {
  /** Stable id, also used in the address (#/help/<id>). Never the same as a task id. */
  id: string
  title: string
  /** One sentence that gives the answer. */
  answer: string
  /** Name of the flowchart for screen readers. */
  flowLabel: string
  flow: FlowItem[]
  description: DescriptionBlock[]
  /** Screens the topic offers a button for. */
  links?: { label: string; target: Route }[]
  /** Ids of other topics that explain a neighbouring flow. */
  related?: string[]
  /** Extra words the search also matches. */
  keywords?: string[]
}

/** The group "How Spyglass works": a heading, one line about it and the topics under it. */
export interface HelpTopicGroup {
  id: string
  heading: string
  intro: string
  topics: HelpTopic[]
}

/** A plain heading with the tasks under it. */
export interface HelpGroup {
  id: string
  heading: string
  tasks: HelpTask[]
}
