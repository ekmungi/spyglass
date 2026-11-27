// "How Spyglass works": how areas of interest and sources fit together. An area is a broad field you follow;
// a source is a place Spyglass reads, tied to areas, general or not yet assigned, with one of five kinds.
import type { HelpTopic } from './types'

export const AREAS_AND_SOURCES: HelpTopic = {
  id: 'how-areas-and-sources-fit',
  title: 'Areas of interest and sources',
  answer: 'You name the fields you follow, Spyglass reads sources for them, and every story is judged against all your areas.',
  flowLabel: 'How areas and sources fit together',
  flow: [
    {
      name: 'You name your areas',
      by: 'you',
      text: 'An area is a broad field, such as AI in healthcare, with a description of what you want to know. Details are optional.',
    },
    {
      name: 'Sources are proposed',
      by: 'ai',
      text: 'The Following assistant proposes two to five trusted sources for each area and checks that Spyglass can read each one.',
      alongside: { name: 'You add your own', by: 'you', text: 'You can add a source by hand and say which areas it is for.' },
    },
    { name: 'You choose', by: 'you', text: 'You switch chips off or on and press the button. Spyglass adds only the sources you left on.' },
    { name: 'Sources are read', by: 'spyglass', text: 'About every two hours by default, Spyglass reads each source and stores what is new, whichever area the source is for.' },
    { name: 'Every story is judged', by: 'ai', text: 'Each story is judged against all your areas, not only the areas of the source it came from.' },
    {
      name: 'The page shows the result',
      by: 'spyglass',
      text: 'Each area box counts its stories of 30 days. Each source shows its state and how many stories were judged good enough for a brief.',
    },
  ],
  description: [
    {
      kind: 'text',
      text: 'A source is a feed, or one of the two built-in sources, Hacker News and the community papers. It is tied to one or more areas, or it is general, which means it serves every area, or it is not yet assigned. A built-in source starts as general. A source you add by hand with no area is not yet assigned.',
    },
    {
      kind: 'text',
      text: 'What a source is for does not change how a story is judged: every story is judged against all your areas. It is used for the Following page, for the counts, and for the assistant when it proposes sources.',
    },
    {
      kind: 'table',
      caption: 'The five kinds of source: who is speaking',
      head: ['Kind', 'Who is speaking', 'For example'],
      rows: [
        ['Authorities', 'Bodies that make or enforce rules', 'A regulator or a standards body'],
        ['Organisations', 'Companies and other bodies speaking about themselves', 'The news page of a company or a lab'],
        ['Research', 'Journals, studies and reports', 'A journal or a preprint server'],
        ['News', 'Journalists and the trade press', 'A news site or a trade magazine'],
        ['Voices', 'Experts, practitioners and communities', 'The blog of an expert or a forum'],
      ],
    },
    {
      kind: 'text',
      text: 'The kind is a small tag. It says who is speaking, not the form of the material: a video or a paper is not a kind. The assistant gives every source it proposes a kind, and for an area it aims to cover the kinds that apply, usually four of the five. Spyglass suggests a kind for a source you add by hand, and you can change it or clear it.',
    },
    {
      kind: 'text',
      text: 'Details of an area are optional short subjects, such as Radiology AI. They are shown as chips inside the area and go to the judging with it. A new set-up never searches for them and runs no news search; a data folder upgraded from an earlier release still searches the news for each of its details, as a followed subject, until you stop it in the box Names and searches (the earlier way).',
    },
    {
      kind: 'text',
      text: 'A data folder made by an earlier release keeps working. The areas and details you had are still there, your feeds appear under Not yet assigned, and Hacker News and the community papers appear under General outlets. Each of its details is also a followed subject, and those still search the news.',
    },
  ],
  links: [
    { label: 'Open Following', target: { name: 'following' } },
    { label: 'Open Profile', target: { name: 'profile' } },
  ],
  related: ['how-a-story-reaches-your-brief', 'where-your-profile-is-used', 'how-the-watch-list-works'],
  keywords: ['area', 'areas', 'interest', 'source', 'sources', 'kind', 'general', 'unassigned', 'details', 'following', 'section', 'topic'],
}
