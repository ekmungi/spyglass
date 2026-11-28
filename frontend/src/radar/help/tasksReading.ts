// How-to content: Reading, Tuning (telling Spyglass what you like) and Settings and safety.
// These groups are shorter than the others; the list of gaps is in the hand-over report.
import type { HelpGroup } from './types'

export const READING_GROUP: HelpGroup = {
  id: 'reading',
  heading: 'Reading',
  tasks: [
    {
      id: 'read-todays-brief',
      title: "Read today's brief, or an earlier day's",
      purpose: 'Go through the short, finite list of what matters today.',
      steps: [
        'Open {{Today}}. Click an item to open it in the reader.',
        'For an earlier day, press {{Earlier briefs}} and choose a date. {{Go to latest}} returns to today.',
      ],
      next: 'Spyglass composes one brief per publishing day from what passed your filters; the brief ends at "You are caught up."',
      target: { name: 'today' },
      keywords: ['brief', 'today', 'earlier', 'day'],
    },
    {
      id: 'open-an-item',
      title: 'Open an item in the reader',
      purpose: 'Read an item as clean text, with its summary on top.',
      steps: [
        'Click an item on {{Today}} or in the {{Feed}}.',
        'The first time you open an item, the reader shows a short message while it prepares a clean copy and a summary; then the article appears.',
      ],
      next: 'Spyglass fetches the article and writes its summary the first time the item is opened, and keeps that copy, so later opens are immediate.',
      target: { name: 'today' },
      keywords: ['open', 'reader', 'wait', 'slow', 'loading', 'summary', 'first time'],
    },
    {
      id: 'use-the-feed-filters',
      title: 'Use the Feed and its filters',
      purpose: 'Find older items, or items the brief left out.',
      steps: [
        'Open {{Feed}}. Type in the search box; it looks in titles, summaries and full text.',
        'In the first row of tabs press {{Everything}}, {{Missed}}, {{Saved}}, {{From you}} or {{To file}} (shown only when filing is set up).',
        'In the second row of tabs press {{All areas}}, or one area to see only that area.',
        'Press the filter icon {{Filters}} at the right of the search box for the kind of item, {{Show filtered-out items}} and {{Filed}}.',
      ],
      next: 'The address changes with each filter, so the same view can be bookmarked or opened again.',
      target: { name: 'feed', params: {} },
      keywords: ['search', 'missed', 'saved', 'filter', 'area', 'areas', 'section', 'tabs'],
    },
    {
      id: 'reading-width-and-font',
      title: 'Change the reading width and font',
      purpose: 'Make the text easier on your eyes.',
      steps: [
        'In the reader, press {{Narrower text}} or {{Wider text}} in the bar at the top.',
        'For fonts, open {{Settings}}, then the {{Appearance}} tab, and pick one under {{Reading font}}.',
      ],
      next: 'The change applies at once and is remembered on this device.',
      target: { name: 'settings' },
      keywords: ['font', 'width', 'size', 'theme', 'dark'],
    },
  ],
}

export const TUNING_GROUP: HelpGroup = {
  id: 'tuning',
  heading: 'Tuning what you see',
  tasks: [
    {
      id: 'more-or-less-like-this',
      title: 'More like this and Less like this',
      purpose: 'Teach Spyglass what you want more or less of.',
      steps: ['Open an item in the reader.', 'Press {{More like this}} or {{Less like this}}, the thumbs up and down in the bar at the top.'],
      next: 'Spyglass counts your vote with what you open, save and ask about, and uses it in the next judging.',
      target: { name: 'feed', params: {} },
      keywords: ['vote', 'learn', 'like'],
    },
    {
      id: 'save-a-story-as-a-note',
      title: 'Save a story as a note',
      purpose: 'Keep a story in your own notes folder as a plain note file, without any other program.',
      steps: [
        'Open {{Settings}}, choose the {{Saved notes}} tab, press {{Browse}} and choose the folder for saved notes. You do this once.',
        'Open a story and press {{Save note}} in the bar above it.',
        'Choose the {{Related project}}, or leave it on {{None}}, and press {{Save note}}.',
      ],
      next: 'Spyglass writes one new file into that folder, named with the date and the title. It never changes or deletes a file of yours, and saving the same story again writes a second file.',
      target: { name: 'settings', section: 'notes' },
      keywords: ['note', 'save note', 'notes folder', 'obsidian', 'markdown'],
    },
    {
      id: 'follow-from-an-article',
      title: 'Follow subjects from an article',
      purpose: 'Turn an article into subjects Spyglass keeps searching for.',
      steps: ['Open the article, open {{More}} and choose {{Follow subjects from this article}}.', 'Tick the subjects in {{Follow more like this}} and confirm.'],
      next: 'Spyglass reads the article, lists the subjects it found, and searches the news for each one you keep.',
      target: { name: 'following' },
      keywords: ['subjects', 'follow'],
    },
    {
      id: 'edit-your-profile',
      title: 'Edit your profile and projects',
      purpose: 'Say who you are and what you need to know, so everything is judged against it.',
      steps: [
        'Open {{Profile}}.',
        'Open the {{About you}} tab and write who you are and what you need to know, or press {{Assistant for this page}}, tell it about yourself once, and change the text it drafts before you save it.',
        'Open the {{Leave out}} tab and list the kinds of material you never want in your brief.',
        'Open the {{Your projects}} tab. Press {{Browse}} and choose the folder that holds your projects, or press {{Add a project}} and type a name and a description.',
        'On the screen {{Which of these are projects?}}, tick the folders that are projects, say what each is about, and press the {{Keep}} button. Spyglass read only names there, and a project note where a folder has one.',
        'Press {{Save profile}}, on any tab. It saves the changes you made in the list of projects too, together with the rest of the profile.',
        'Your areas of interest and their details are not on this page: add and change them on the Following page.',
      ],
      next: 'Changes to the profile take effect from the next collection onward. If the profile was changed elsewhere since you opened the page, Spyglass takes the stored profile in and keeps what you typed on top of it, so Save works; {{Discard and reload}} drops what you typed, on purpose.',
      target: { name: 'profile' },
      keywords: ['interests', 'about you', 'projects', 'leave out'],
    },
  ],
}

export const SETTINGS_GROUP: HelpGroup = {
  id: 'settings',
  heading: 'Settings and safety',
  tasks: [
    {
      id: 'privacy-brief-time-and-appearance',
      title: 'Privacy switches, brief time and appearance',
      purpose: 'Control what leaves your computer, when the brief is made, and how the app looks.',
      steps: [
        'Open {{Settings}}.',
        'On the {{Privacy and usage}} tab, under {{Privacy}}, switch off what you do not want sent to AI or outside services.',
        'On the {{General}} tab, under {{Daily brief}}, set {{Brief time}} and press {{Save brief settings}}.',
        'On the {{Appearance}} tab choose {{Theme}}, text size and width.',
      ],
      next: 'Privacy and brief settings are saved in Spyglass; appearance is saved on this device only.',
      target: { name: 'settings' },
      keywords: ['privacy', 'theme', 'dark', 'time', 'usage', 'backup'],
    },
    {
      id: 'reset-my-data',
      title: 'Delete my data and start again',
      purpose: 'Empty Spyglass of your stories and set-up, keeping the AI, or bring it back to the state of its first start.',
      steps: [
        'Open {{Settings}}, then the {{Danger zone}} tab.',
        'Choose {{Reset my data}} to keep your AI engines, keys and settings, or {{Reset everything}} to delete those too.',
        'A red box repeats what will be deleted. Press {{Delete}}, or {{Cancel}} to stop.',
        'When it is done, note the backup file named on the screen, then press {{Go to Today}}.',
      ],
      next: 'Spyglass first copies its database into the backups folder under a name that starts with before-reset, then deletes inside one step; if the copy fails, nothing is deleted.',
      target: { name: 'settings', section: 'danger' },
      keywords: ['reset', 'delete', 'clear', 'start over', 'wipe', 'clean', 'backup'],
    },
  ],
}
