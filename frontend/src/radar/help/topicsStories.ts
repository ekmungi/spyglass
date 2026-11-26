// "How Spyglass works", part 1: how a story travels. From a source to the brief, what you send in yourself, the
// watch list, and reading an item. Every sentence was checked against what the service does; the list of what
// was traced is in the hand-over report.
import type { HelpTopic } from './types'

export const STORY_TO_BRIEF: HelpTopic = {
  id: 'how-a-story-reaches-your-brief',
  title: 'From a source to your brief',
  answer: 'Spyglass collects stories from your sources, an AI model scores each one against your profile, and once a day it writes a brief from the best.',
  flowLabel: 'How a story travels from a source to the brief',
  flow: [
    {
      name: 'Sources supply stories',
      by: 'spyglass',
      text: 'About every two hours it reads your feeds and followed subjects, and about once a day your watch list.',
      alongside: { name: 'You send things in', by: 'you', text: 'A link or file you add yourself is stored at once and judged straight away.' },
    },
    { name: 'New stories are stored', by: 'spyglass', text: 'Each new story is stored once. Stories from a feed you switched off are dropped.' },
    { name: 'A quick first score', by: 'ai', text: 'An AI model reads the title and first lines of up to twenty stories at a time and scores each against your profile.' },
    { name: 'A closer reading', by: 'ai', text: 'Stories with a high enough score, and all you sent in, are fetched in full, summarised and scored again.' },
    { name: 'Spyglass sorts each story', by: 'spyglass', text: 'The final score sets its tier. Stories judged not relevant stay out of the Feed unless you ask to see them.' },
    {
      name: 'The brief is written',
      by: 'spyglass',
      text: 'At the brief time, 06:30 unless you changed it, it picks the best stories of the last four days into fixed sections.',
      alongside: { name: 'The opening is written', by: 'ai', text: 'An AI model writes two opening sentences. Without a working engine, Spyglass writes a plain opening itself.' },
    },
    { name: 'You read Today', by: 'you', text: 'Today shows the brief in sections and ends with "You are caught up". The Feed shows every story that passed.' },
  ],
  description: [
    {
      kind: 'text',
      text: 'Stories come from four places. Your feeds are read about every two hours while Spyglass runs, and so are Hacker News and the community papers when you have added them. Your followed subjects are searched in the news at the same rate. The names on your watch list are searched about once a day. Links, files and pages that you send in arrive when you send them.',
    },
    {
      kind: 'text',
      text: 'Spyglass judges nothing until it is set up. It needs an AI engine, a profile with text about you and at least one section, and at least one source. Until then it does not read your feeds and writes no brief, but a link you send in is stored.',
    },
    {
      kind: 'text',
      text: 'The brief draws only on stories published in the last four days. A story that was in one of the last fourteen briefs is not shown again, and a story you voted "less like this" is left out. Each section has a fixed ceiling, so a quiet day gives a short brief.',
    },
    {
      kind: 'table',
      caption: 'The sections of the brief, in the order Today shows them',
      head: ['Section', 'What it holds'],
      rows: [
        ['Top stories', 'The few stories most worth knowing today, with no more than three from one section of your profile.'],
        ['On your watch list', 'Stories that name a company or regulator you watch.'],
        ['Worth knowing', 'The next best stories after the top ones.'],
        ['Papers', 'A small section for papers that match a section of your profile and score high.'],
        ['From you', 'What you sent in since the previous brief.'],
        ['Skim', 'Headlines only, the next best stories after Worth knowing.'],
      ],
    },
    {
      kind: 'text',
      text: 'If the computer was asleep at the brief time, Spyglass checks every half hour and writes the missing brief as soon as it can. If no engine can judge, new stories wait without a score. The Feed still shows them for two days, Today says that some stories were not judged yet, and Spyglass tries them again at the next collection.',
    },
  ],
  links: [
    { label: 'Open Today', target: { name: 'today' } },
    { label: 'Open Sources', target: { name: 'sources' } },
  ],
  related: ['where-your-profile-is-used', 'which-ai-does-what'],
  keywords: ['collect', 'judge', 'score', 'brief', 'feed', 'tier', 'sources', 'flow'],
}

export const SEND_IN: HelpTopic = {
  id: 'what-you-send-in-yourself',
  title: 'What you send in yourself',
  answer: 'Whatever you send in becomes an item under From you, is read in full and judged, and appears in the next brief.',
  flowLabel: 'How something you send in becomes an item',
  flow: [
    { name: 'You send something in', by: 'you', text: 'You press Add link, use the browser extension, post in your Slack channel, mail yourself, or bookmark in Raindrop.' },
    { name: 'Spyglass checks the address', by: 'spyglass', text: 'It removes tracking parts and refuses addresses on this computer or a private network.' },
    { name: 'The item is stored', by: 'spyglass', text: 'The item exists at once, marked as from you, with the page title if a quick look finds one.' },
    { name: 'Spyglass reads the page', by: 'spyglass', text: 'It fetches the page text. If you pasted text, added a file or used the extension, it takes your copy instead.' },
    { name: 'An AI model judges it', by: 'ai', text: 'Everything you send in is read and scored, and is never placed lower than notable.' },
    { name: 'It shows under From you', by: 'spyglass', text: 'The item appears in the Feed under From you, and in the next brief in its From you section.' },
  ],
  description: [
    {
      kind: 'table',
      caption: 'The ways to send something in, and when it arrives',
      head: ['Way', 'How it arrives'],
      rows: [
        ['Add link', 'You paste an address, with a note if you like. The item is stored at once and judged straight away.'],
        ['Paste text or add a file', 'Your copy replaces fetching the page. An earlier judgement is cleared, so the item is judged again on your text.'],
        ['Browser extension', 'The extension reads the page in your own browser, even behind a paywall or a bot check, and hands the text to Spyglass.'],
        ['Slack, where set up', 'You post a link, a picture or a file in one channel. Spyglass reads each new message once, within seconds with a live connection and otherwise on a timer of one minute by default.'],
        ['Mail, where set up', 'You mail a link to yourself under the label named in Settings. The mailbox is opened read-only and checked on the same timer.'],
        ['Raindrop, where set up', 'Every bookmark is collected and marked as from you at the next collection, about every two hours.'],
      ],
    },
    {
      kind: 'text',
      text: 'Spyglass never signs in anywhere and never sends cookies, so it cannot read a page that needs your login. For such a page, send the text from your own browser with the extension, or paste it.',
    },
    {
      kind: 'text',
      text: 'Sending in a story that was judged not relevant makes Spyglass judge it again, because you sending it counts as new evidence. The titles of what you send in also count as titles you liked at later judging, if the switch for example titles is on.',
    },
  ],
  links: [
    { label: 'Open From you', target: { name: 'feed', params: { from_user: 'true' } } },
    { label: 'Open Bringing things in', target: { name: 'settings', section: 'bring-in' } },
  ],
  related: ['how-a-story-reaches-your-brief', 'where-your-profile-is-used'],
  keywords: ['link', 'slack', 'mail', 'raindrop', 'extension', 'paste', 'file', 'from you'],
}

export const WATCH_LIST: HelpTopic = {
  id: 'how-the-watch-list-works',
  title: 'The watch list',
  answer: 'The watch list follows organisations by name and subjects by search text, and gathers what the news says about them.',
  flowLabel: 'How the watch list finds and shows stories',
  flow: [
    { name: 'You add names and subjects', by: 'you', text: 'You add names, which are organisations, people or publications, and subjects, which are search text. You can also accept suggestions.' },
    {
      name: 'Subjects are searched',
      by: 'spyglass',
      text: 'About every two hours, Google News is searched for each subject you follow.',
      alongside: { name: 'Names are searched', by: 'spyglass', text: 'About once a day, Google News is searched for each name that is not paused.' },
    },
    { name: 'New stories are stored', by: 'spyglass', text: 'What the searches find is stored like any other story and judged against your profile.' },
    { name: 'Stories are linked', by: 'spyglass', text: 'A story is linked to a name when its search found it, or when the judged story names that organisation.' },
    { name: 'Finds appear in three places', by: 'spyglass', text: 'The Watch page counts the week, the Feed can show one group, and companies and regulators fill a section of the brief.' },
    {
      name: 'Suggestions are refreshed',
      by: 'ai',
      text: 'Each collection, Spyglass suggests organisations that keep appearing in your news. You accept or dismiss each one.',
      alongside: { name: 'A review on request', by: 'ai', text: 'When you ask, an AI model reviews the list for names that stay quiet and organisations that are missing.' },
    },
  ],
  description: [
    {
      kind: 'text',
      text: 'A name is searched by its own name. A subject has search text of its own and belongs to one section of your profile. The topics of your profile are not searched. Only subjects you follow and names you added are.',
    },
    {
      kind: 'text',
      text: 'A name that you paused is kept but not searched. A new name is searched for the first time at the next daily search.',
    },
    {
      kind: 'text',
      text: 'Only stories that name a watched company or regulator fill the brief section On your watch list. Labs and publications you watch are searched too, but their stories go to the ordinary sections. Every find is also judged by the same profile as any other story, so a find that is not relevant is not promoted.',
    },
    {
      kind: 'text',
      text: 'An AI model helps Spyglass tell organisations from products and people when it chooses suggestions. A suggested name is never added to the watch list until you accept it.',
    },
  ],
  links: [{ label: 'Open the Watch tab', target: { name: 'sources', tab: 'watch' } }],
  related: ['how-a-story-reaches-your-brief', 'what-the-page-assistants-can-do'],
  keywords: ['watch', 'names', 'subjects', 'follow', 'organisations', 'companies', 'regulator', 'search', 'news'],
}

export const READING_ITEM: HelpTopic = {
  id: 'how-reading-an-item-works',
  title: 'Reading an item',
  answer: 'Opening an item makes Spyglass build a clean copy of the article once, show it with its summary, and keep it for later.',
  flowLabel: 'What happens when you open an item',
  flow: [
    { name: 'You open an item', by: 'you', text: 'You click an item on Today or in the Feed.' },
    { name: 'Spyglass chooses a method', by: 'spyglass', text: 'An arXiv paper, a YouTube video, a GitHub repository, a PDF and an ordinary article are each read in their own way.' },
    { name: 'The page is fetched', by: 'spyglass', text: 'It asks the site for the page, then retries as a browser would if refused, then with the built-in browser.' },
    { name: 'A clean copy is built', by: 'spyglass', text: 'Menus and other page furniture are removed. A page behind a paywall shows only what the site gives, with a notice.' },
    { name: 'The copy is kept', by: 'spyglass', text: 'The copy and its text are stored, so later opens are immediate. A failed fetch is tried again after an hour.' },
    {
      name: 'You ask the assistant',
      by: 'ai',
      text: 'The assistant gets the title, summary and stored text, with your text about you and your topics, and answers.',
      alongside: { name: 'You save or file it', by: 'you', text: 'Saving keeps it in Spyglass only. Filing queues it for your notes folder, where that is set up.' },
    },
  ],
  description: [
    {
      kind: 'text',
      text: 'The reader shows the clean article with its summary on top and a link to the original. While the copy is built, the reader shows a short message. An outside page reader is tried only if you switched it on. Pictures in an article are loaded through Spyglass, so the sites that host them do not see your browser, unless you switch that off.',
    },
    {
      kind: 'text',
      text: 'The assistant answers from the text that is stored. For a long article it receives the beginning, and passages from the rest that are closest to your question. If only the feed\'s own summary is stored, it says so instead of guessing.',
    },
    {
      kind: 'text',
      text: 'Saving marks the item as saved on this computer. Opening, saving, voting, writing a note or asking about an item also protects its stored text from the weekly clean-up. A vote of More like this or Less like this feeds back into later judging.',
    },
    {
      kind: 'text',
      text: 'Where filing is set up, File in vault puts the item in a queue and writes nothing yet. A filing run then starts a Claude Code session on this computer, in your notes folder, with the note-writing skills you configured. File now opens it in view and waits for your yes. A background mode chosen in Settings, under Vault and filing, runs a hidden session instead, either filing first and asking afterwards or proposing a plan first.',
    },
  ],
  links: [{ label: 'Open the Feed', target: { name: 'feed', params: {} } }],
  related: ['where-your-data-is-kept', 'which-ai-does-what'],
  keywords: ['reader', 'fetch', 'paywall', 'save', 'file', 'vault', 'ask', 'article'],
}
