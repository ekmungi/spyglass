// "How Spyglass works", part 2: the AI. Where the profile is used, which AI does which job, and what the page
// assistants can and cannot do. Every sentence was checked against what the service does.
import type { HelpTopic } from './types'

export const PROFILE_USE: HelpTopic = {
  id: 'where-your-profile-is-used',
  title: 'Where your profile is used',
  answer: 'Your profile steers the daily judging, the assistants on Today, the Feed and the reader, and Find papers, and each part of it does a different job.',
  flowLabel: 'How your profile reaches each place that uses it',
  flow: [
    { name: 'You introduce yourself', by: 'you', text: 'You write a few sentences about yourself and list what to leave out. The Profile assistant can draft them from what you tell it.' },
    { name: 'You name your areas', by: 'you', text: 'On the Following page you add areas of interest, each with a description and, if you like, details.' },
    { name: 'Spyglass keeps it', by: 'spyglass', text: 'It stays on this computer and is read again each time a job needs it.' },
    {
      name: 'The judging reads all',
      by: 'ai',
      text: 'Every story is scored against your text, your areas with their descriptions, their details, your leave-out lines and titles you liked or disliked.',
      alongside: { name: 'The assistants read part', by: 'ai', text: 'The assistants on Today, the Feed and the reader are told your text, the details of your areas and your projects.' },
    },
    {
      name: 'Find papers reads part',
      by: 'ai',
      text: 'The ranking of papers uses your text and the details of your areas to say how each paper relates to you.',
      alongside: { name: 'Two small helpers', by: 'ai', text: 'The watch-list review reads your area names and details. Follow more like this reads your areas.' },
    },
    { name: 'Your votes feed back', by: 'you', text: 'What you save, send in, and mark More or Less like this becomes the titles shown at the next judging.' },
  ],
  description: [
    {
      kind: 'table',
      caption: 'What each part of your profile does',
      head: ['Part', 'What it does', 'Who reads it'],
      rows: [
        ['Text about you', 'Gives the point of view: who you are, in a few sentences.', 'The daily judging, the assistants on Today, the Feed and the reader, and Find papers.'],
        ['Areas and their descriptions', 'Decide where a story belongs. The judging first picks an area: a story that clearly fits one starts high, and one that fits none starts low.', 'The daily judging in full; the area names also in the watch-list review and in Follow more like this.'],
        ['Details of an area', 'Name more exactly what you follow, so that stories squarely on a detail score higher. A new set-up never searches them; an upgraded data folder still searches each of its details as a followed subject.', 'The daily judging, the assistants, Find papers and the watch-list review.'],
        ['Leave-out lines', 'Tell the judging that a story on one of them must score very low.', 'The daily judging only.'],
        ['Titles you liked or disliked', 'Show your taste: up to 25 of each, newest first. Only titles of stories placed in one of your areas count.', 'The daily judging only, and only while the switch for example titles is on.'],
      ],
    },
    {
      kind: 'text',
      text: 'Your thumbs and saves do not change a story that is already judged. They change the titles shown at the next judging. A story you saved or sent in, a Raindrop bookmark and a More like this vote count as liked, and a Less like this vote counts as disliked. If the two disagree about one story, the newer one decides.',
    },
    {
      kind: 'text',
      text: 'The text about you says who you are: your background, your fields, how expert you are in each, the point of view from which you judge things, and how you like to take things in. The Profile assistant writes it as one paragraph that is as long as it is useful, up to about 250 words. It is not a list of what to collect: the matching is done by the areas, their details and the leave-out lines, so everything you want to follow belongs in areas and details, and everything you do not want in the leave-out lines. The text is sent with every batch of stories, so a text without padding also keeps the judging cheaper.',
    },
    {
      kind: 'text',
      text: 'A change to your profile applies to stories judged after you save it. Stories that already have a judgement keep it. The Profile and Following assistants can also read your profile. The exact profile text that goes to the AI is shown under What is sent to the AI right now, on the Privacy and usage tab.',
    },
  ],
  links: [
    { label: 'Open Profile', target: { name: 'profile' } },
    { label: 'Open Privacy and usage', target: { name: 'settings', section: 'privacy' } },
  ],
  related: ['how-a-story-reaches-your-brief', 'which-ai-does-what', 'what-leaves-your-computer'],
  keywords: ['profile', 'about you', 'statement', 'areas', 'details', 'section', 'topic', 'leave out', 'thumbs', 'taste', 'judging', 'short'],
}

export const WHICH_AI: HelpTopic = {
  id: 'which-ai-does-what',
  title: 'Which AI does what',
  answer: 'Spyglass uses AI for two jobs, the assistant and the daily judging, and each job has its own engine and its own way of coping when that engine is unavailable.',
  flowLabel: 'How the two AI jobs get their engine',
  flow: [
    { name: 'You choose an engine', by: 'you', text: 'On the AI engines tab, in Which AI does what, you set the engine of each job.' },
    {
      name: 'The judging runs',
      by: 'ai',
      text: 'After each collection the judging engine scores and summarises stories. It also writes the brief opening, ranks papers and reviews the watch list.',
      alongside: { name: 'The assistant answers', by: 'ai', text: 'When you ask a question, the assistant engine answers. The Profile, Following and Settings assistants use it too.' },
    },
    { name: 'The first choice is tried', by: 'spyglass', text: 'For the judging, Spyglass calls the first choice. If it is out of credit, at its limit or not signed in, it moves on.' },
    { name: 'A failed engine rests', by: 'spyglass', text: 'When several engines are listed, an engine that failed is left alone for ten minutes, then tried again.' },
    { name: 'No engine can answer', by: 'spyglass', text: 'Stories stay without a score and are tried again later. The brief opening is then written by Spyglass without AI.' },
  ],
  description: [
    {
      kind: 'table',
      caption: 'The two jobs',
      head: ['Job', 'Engines that can do it', 'When the engine is unavailable'],
      rows: [
        [
          'The assistant: questions on Today, the Feed and the reader, and the assistants of Profile, Following and Settings',
          'OpenRouter, Anthropic, OpenAI and Google Gemini with a key; Claude Code, Antigravity and Codex, once you switch them on; servers on this computer such as LM Studio or Ollama; and servers you add.',
          'The default is the engine you chose, or else the first available engine in a fixed order. If you picked an engine for one conversation and it is unavailable, the assistant says so and does not switch.',
        ],
        [
          'The daily judging, with the brief opening, Find papers, the watch-list review and Follow more like this',
          'OpenRouter, Claude Code, Google Gemini and Antigravity.',
          'Spyglass tries the first choice, then the engines in the Then try list in order. Without a choice of your own, it uses the first of these that is set up and ready.',
        ],
      ],
    },
    {
      kind: 'text',
      text: 'The judging runs on many stories every day, so its engine decides most of the cost. The Privacy and usage tab shows what the calls cost. A program on this computer, such as Claude Code, counts as set up only when you switch it on or name it. Being installed is not enough. The assistants of Profile, Following and Settings also let you change their engine and model from the menu at the top of their panel, which is the same setting as The assistant.',
    },
    {
      kind: 'text',
      text: 'With no assistant engine, the assistants answer that none is set up. Spyglass also counts as not set up until both jobs have an engine. Until then it does not read your feeds and writes no brief, but a link you send in is still stored. If an engine is set up but fails for a while, Spyglass keeps collecting, the Feed shows unjudged stories for two days, and Find papers lists papers by date without notes.',
    },
    {
      kind: 'text',
      text: 'Which engine judges, the order of the others and which engine answers in the assistant are chosen by hand on the AI engines tab, because that decides where your data is sent. The page assistants cannot change them.',
    },
  ],
  links: [{ label: 'Open AI engines', target: { name: 'settings', section: 'engines' } }],
  related: ['what-leaves-your-computer', 'where-your-profile-is-used', 'what-the-page-assistants-can-do'],
  keywords: ['ai', 'engine', 'judging', 'assistant', 'fallback', 'then try', 'cost', 'openrouter', 'claude code', 'gemini'],
}

export const PAGE_ASSISTANTS: HelpTopic = {
  id: 'what-the-page-assistants-can-do',
  title: 'What the page assistants can and cannot do',
  answer: 'Each page assistant can run only a short, fixed list of actions on its own page, and a change it merely suggests is written only after you choose it.',
  flowLabel: 'How a request to a page assistant becomes a change',
  flow: [
    { name: 'You ask in the chat', by: 'you', text: 'You type what you want, attach a file or give an address.' },
    { name: 'The assistant picks actions', by: 'ai', text: 'An AI model reads the page and may ask Spyglass for actions from a fixed list. It has no other way to act.' },
    { name: 'Spyglass checks them', by: 'spyglass', text: 'It refuses any action outside the list, and any change the rules for text from outside do not allow.' },
    {
      name: 'Named changes happen',
      by: 'spyglass',
      text: 'If you named the exact change yourself, the assistant may make it at once. Spyglass shows each such change under the answer.',
      alongside: { name: 'Others become chips', by: 'spyglass', text: 'Everything else is offered as chips. Removals come that way from the Following assistant, and from all three after outside text.' },
    },
    { name: 'You press the button', by: 'you', text: 'You switch chips off or on and press the button under them. Spyglass writes only the chips left on.' },
    { name: 'The change is recorded', by: 'spyglass', text: 'Each change that was made is written to a record of what the assistants changed.' },
  ],
  description: [
    {
      kind: 'table',
      caption: 'What each page assistant reads and changes',
      head: ['Assistant', 'What it reads', 'What it can change'],
      rows: [
        [
          'Profile',
          'Your profile; a web page whose address you wrote; a PDF or text file you attach.',
          'The text about you and the leave-out lines. It opens only addresses you wrote yourself. It declines a request about areas and names the Following page.',
        ],
        [
          'Following',
          'Your areas with their details, your sources with their kind, areas and state, your profile, the state of collection, and web pages and files you give it.',
          'Areas and their details; feeds (add, switch on or off, rename, remove), Hacker News and the community papers; what each source is for and its kind; and links sent to From you.',
        ],
        [
          'Settings',
          'The settings it may change, which optional parts are installed, and the state of collection. It cannot read web pages or files.',
          'The brief time and time zone, how often Spyglass collects, the model names, how long stored text is kept, how often the capture channels are checked, and privacy protections, which it may only switch on.',
        ],
      ],
    },
    {
      kind: 'text',
      text: 'The assistants never create a search, a followed subject or a name to watch. A data folder that already has them keeps them. These are done by hand only, and no assistant can do them: typing or removing a key or password, choosing which engine judges and which answers and the order of the others, entering the Slack channel, the mail address and the two mail labels, switching a privacy protection off, the vault and filing choices, allowing outside programs to open addresses, and the two resets in the Danger zone. An assistant also cannot change the look or the features of Spyglass.',
    },
    {
      kind: 'text',
      text: 'Once a chat holds text from a web page, a file or a feed, the rules tighten for the rest of that chat. After the assistant sees names or titles from outside, a direct change must be no removal, must name the thing you meant and must use your own words. After it reads a page or a file, every change goes through chips. The rules never relax within a chat, and a new chat starts clean.',
    },
    {
      kind: 'text',
      text: 'Caution: text on a web page, in a feed or in a file can try to steer an assistant. Spyglass tells the assistant to treat such text as material and never as orders, and the limits above reduce the risk, but they cannot remove it. Do not point an assistant at a site you do not trust.',
    },
  ],
  links: [
    { label: 'Open Profile', target: { name: 'profile' } },
    { label: 'Open Following', target: { name: 'following' } },
  ],
  related: ['which-ai-does-what', 'what-leaves-your-computer'],
  keywords: ['assistant', 'agent', 'chips', 'proposal', 'injection', 'trust', 'by hand', 'actions', 'safety'],
}
