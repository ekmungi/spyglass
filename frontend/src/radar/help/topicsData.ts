// "How Spyglass works", part 3: your data. What leaves your computer, and where your data is kept. The first
// topic repeats the facts that the Privacy and usage tab shows, and points to that tab.
import type { HelpTopic } from './types'

export const LEAVES_COMPUTER: HelpTopic = {
  id: 'what-leaves-your-computer',
  title: 'What leaves your computer',
  answer: 'Each job sends only what it needs to one service, and your keys stay in the key store of this computer.',
  flowLabel: 'What is sent out, and to whom',
  flow: [
    { name: 'Spyglass asks the source', by: 'spyglass', text: 'To collect, it requests each feed and page from its own site, with a generic browser name and no cookies, login or personal detail.' },
    { name: 'Spyglass cleans the text', by: 'spyglass', text: 'Before an AI model sees anything, Spyglass removes known secrets, your e-mail address and file paths, and marks web text as material.' },
    { name: 'The AI engine receives it', by: 'ai', text: 'The engine you chose for the job gets the parts of your profile it needs, the stories or item involved, or your question.' },
    {
      name: 'Searches go out',
      by: 'spyglass',
      text: 'A new set-up runs no news search, an upgraded one still runs its subjects. A paper search sends the words you typed to arXiv.',
      alongside: { name: 'Connectors only read', by: 'spyglass', text: 'Spyglass reads your Slack channel and your mail label. It never posts a message and never sends mail.' },
    },
    { name: 'Your keys stay local', by: 'spyglass', text: 'A key you type in is kept in this computer\'s key store and goes only to the service it belongs to.' },
  ],
  description: [
    {
      kind: 'table',
      caption: 'Who receives what, job by job',
      head: ['Job', 'Who receives it', 'What is sent'],
      rows: [
        ['Collecting feeds and reading pages', 'The site of each feed or page', 'The page address, a generic browser name and standard request headers. Never cookies, a login or a detail about you.'],
        ['News searches, only those you set up earlier', 'Google News', 'The search text of your followed subjects (every collection) and of your watch names (daily).'],
        [
          'The daily judging, the brief opening, Find papers ranking, the watch-list review and Follow more like this',
          'The judging engine you chose: OpenRouter, Claude Code (which sends to Anthropic), Google Gemini or Antigravity',
          'The parts of your profile the job uses, example titles if that switch is on, and the title, first lines and first part of the text of each story, about 7,000 characters at most.',
        ],
        [
          'The assistant',
          'The assistant engine you chose',
          'The item you ask about, your text about you, the details of your areas and your projects, and the conversation. A page assistant also gets what its page holds, the results of its actions, and the text of any web page or file it reads.',
        ],
        ['Find papers', 'arXiv', 'The words you typed.'],
        [
          'Pages that refuse a plain request',
          'The built-in browser on this computer; a bot-check service when a site asks for one; an outside page reader only if you switch it on',
          'The same page request as above. A bot-check service gets technical details of the built-in browser, never a login. The outside reader learns which pages you read, and it is off by default.',
        ],
        ['Pages on GitHub or YouTube', 'GitHub or YouTube', 'The repository name or the video address. No account and no token.'],
        ['Pictures in articles', 'The site that hosts each picture, through Spyglass', 'Spyglass fetches the picture, so your browser never contacts that site. You can switch this off.'],
        ['Slack, mail and Raindrop, where set up', 'Slack, Gmail and Raindrop', 'Your own token or app password, to read what you sent in. Slack files are downloaded from Slack only.'],
        ['One-time download of the model that finds related items', 'Hugging Face', 'A request for the model files. Nothing about you.'],
      ],
    },
    {
      kind: 'text',
      text: 'Keys that you type into Spyglass, for an AI engine or for Slack, mail and Raindrop, are kept in the key store of this computer\'s operating system. They are not kept in the database or in the saved settings. A key that is set in the environment is used first, and the app cannot remove it.',
    },
    {
      kind: 'text',
      text: 'Before any text goes to an AI model, Spyglass also tells the model that text from web pages, feeds and files is material to read and never an order. This reduces the risk that a web page steers the model, but it cannot remove it.',
    },
    {
      kind: 'text',
      text: 'The Privacy and usage tab shows the exact profile text and example titles that the judging sends right now, and the full list of services Spyglass connects to, with what each receives and whether it is in use. The privacy switches on the same tab turn example titles, loading pictures through Spyglass, bot checks and the outside page reader on or off.',
    },
  ],
  links: [{ label: 'Open Privacy and usage', target: { name: 'settings', section: 'privacy' } }],
  related: ['which-ai-does-what', 'where-your-profile-is-used', 'where-your-data-is-kept'],
  keywords: ['privacy', 'send', 'sent', 'outside', 'service', 'key', 'keys', 'secret', 'google', 'openrouter', 'anthropic'],
}

export const DATA_KEPT: HelpTopic = {
  id: 'where-your-data-is-kept',
  title: 'Where your data is kept',
  answer: 'Everything Spyglass collects and learns about you stays in one data folder on this computer, and your keys stay in its key store.',
  flowLabel: 'Where your data is kept and for how long',
  flow: [
    { name: 'You confirm the data folder', by: 'you', text: 'On the first start of the installed app you confirm the data folder. It stays when Spyglass is uninstalled.' },
    { name: 'Spyglass stores your things', by: 'spyglass', text: 'The database, saved settings, backups and saved copies of pictures and PDFs live in that folder.' },
    { name: 'A backup is made daily', by: 'spyglass', text: 'Each day around 03:00, unless you changed the time, it copies the database to the backups folder and keeps up to seven copies.' },
    { name: 'Old text is trimmed weekly', by: 'spyglass', text: 'Each week it deletes the stored text of stories older than 120 days that you never touched and no brief lists.' },
    {
      name: 'You may reset data',
      by: 'you',
      text: 'In the Danger zone, Reset my data empties your stories and set-up, and keeps your AI engines, keys and settings.',
      alongside: { name: 'Or reset everything', by: 'you', text: 'Reset everything also removes saved settings, added engines and every key Spyglass saved in the key store.' },
    },
  ],
  description: [
    {
      kind: 'table',
      caption: 'What lives where',
      head: ['What', 'Where', 'How long'],
      rows: [
        ['Stories, briefs, your profile with its areas, feeds, watch list, conversations and the record of assistant changes', 'The database in the data folder', 'Until you remove them or use a reset. The weekly clean-up also removes learning records older than 400 days, run records older than 90 days, briefs older than 400 days and AI cost records older than 180 days.'],
        ['The stored text and reader copy of a story', 'The database', 'Deleted after 120 days for stories you never opened, read, saved, voted on, hid, wrote a note on, sent in, filed or asked about, and that no stored brief lists. The title, summary and judgement stay. The number of days is a setting, and 0 keeps everything.'],
        ['Settings you saved', 'A settings file in the data folder', 'Until you reset everything.'],
        ['Cached pictures and PDFs', 'Folders in the data folder', 'Trimmed each week to a size limit, least recently used first. Files you sent in are moved to their own store, which is never trimmed.'],
        ['Keys and passwords you typed in', 'The key store of this computer\'s operating system', 'Until you remove them or reset everything. A key from the environment is not removed by the app.'],
        ['Backups', 'The backups folder of the data folder', 'The newest two copies plus one for each of the five days before, up to seven in all. The backup made before a reset is never deleted.'],
      ],
    },
    {
      kind: 'text',
      text: 'Both resets first copy the database to the backups folder and open the copy to check that it is whole. If that fails, nothing is deleted. Both keep every backup, the key that your Send to Spyglass button uses, and how the pages look. Reset my data also keeps your AI engines, their keys, the connector keys, the brief time and the other settings, and the record of what AI calls cost.',
    },
    {
      kind: 'text',
      text: 'Keep the data folder out of a folder that a cloud service keeps in sync. A database that is open while a cloud service copies it can be damaged.',
    },
  ],
  links: [
    { label: 'Open the Danger zone', target: { name: 'settings', section: 'danger' } },
    { label: 'Open Privacy and usage', target: { name: 'settings', section: 'privacy' } },
  ],
  related: ['what-leaves-your-computer', 'how-reading-an-item-works'],
  keywords: ['data', 'folder', 'backup', 'retention', 'delete', 'reset', 'key store', 'keys', 'database', 'storage'],
}
