// How-to content: Sources (feeds, built-in sources, link channels, and the Watch tab for organisations and
// subjects) and Find papers. Every step was checked against the screens' own labels.
import type { HelpGroup } from './types'

export const SOURCES_GROUP: HelpGroup = {
  id: 'sources',
  heading: 'Sources: where material comes from',
  tasks: [
    {
      id: 'add-a-feed',
      title: 'Add a feed',
      purpose: 'Make Spyglass read a blog, newsletter or journal for new items.',
      steps: [
        'Open {{Sources}} in the left rail, then the {{Feeds}} tab.',
        'Below the list of feeds, find the box labelled {{Add a feed}} and paste the address of the feed, or of a page that has one.',
        'Press {{Add feed}}. The address must start with http:// or https://.',
        'If the address was a web page, Spyglass lists the feeds it found. Press {{Follow}} beside the one you want.',
      ],
      next: 'Spyglass checks the new feed at every collection and puts what is new into your Feed.',
      target: { name: 'sources' },
      keywords: ['rss', 'subscribe', 'blog', 'newsletter', 'journal', 'source'],
    },
    {
      id: 'pause-or-remove-a-feed',
      title: 'Pause or remove a feed',
      purpose: 'Stop a feed that is noisy, either for a while or for good.',
      steps: [
        'Open {{Sources}}, then the {{Feeds}} tab. A feed that is failing, switched off or not fetched yet is listed at once; for a feed that works, press {{Show the working feeds}}.',
        'To pause it, switch off the toggle named "[feed name] on or off". Switch it on again later to resume.',
        'To remove it, open the menu named "Actions for [feed name]", choose {{Remove…}} and press {{Remove feed}}.',
      ],
      next: 'A paused feed is skipped at collection but keeps its items. Removing a feed deletes the feed and every item it collected, and cannot be undone. Removing Hacker News or the community papers removes only the source; the items it already collected stay.',
      target: { name: 'sources' },
      keywords: ['stop', 'delete', 'unsubscribe', 'mute'],
    },
    {
      id: 'check-a-feed-delivers',
      title: 'Check that a feed delivers',
      purpose: 'See whether a feed is working and when it last brought something.',
      steps: [
        'Open {{Sources}}. A red mark on the {{Feeds}} tab means a feed is failing; open that tab.',
        'A failing feed is listed at once. Feeds that work are folded into one line of counts; press {{Show the working feeds}} to list them.',
        'Read the status beside a feed name: it says Working, or shows {{Failing}} with the reason when the feed is not.',
        'Read the line below it: when it was last fetched and how many items it has brought.',
      ],
      next: 'Spyglass records the result of every fetch for each feed, and the row shows the newest result.',
      target: { name: 'sources' },
      keywords: ['working', 'failing', 'broken', 'status', 'last fetched'],
    },
    {
      id: 'add-hacker-news-or-community-papers',
      title: 'Add Hacker News or the community papers',
      purpose: 'Read the front page of Hacker News, or the papers a community picks each day, without pasting an address.',
      steps: [
        'Open {{Sources}}, then the {{Feeds}} tab.',
        'Beside {{Add a feed}}, find {{Add a source}} and press {{Choose a source}}.',
        'Choose {{Hacker News}} or {{Community papers (Hugging Face)}}. A source that is already in the list is not offered.',
      ],
      next: 'The source is a row of the feeds list from then on: switch it off with its toggle, or remove it from the menu named "Actions for [source name]". Spyglass reads it at every collection.',
      target: { name: 'sources' },
      keywords: ['hn', 'hacker', 'papers', 'hugging face', 'built-in', 'front page'],
    },
    {
      id: 'set-up-raindrop-slack-mail',
      title: 'Set up Raindrop, Slack and the mail label',
      purpose: 'Send links into Spyglass from your bookmarks, a Slack channel or a Gmail label.',
      steps: [
        'Open {{Sources}}, then the {{From you}} tab.',
        'Read the row for Raindrop, Slack or {{Gmail label}}: press {{Details}} and it says what that channel needs and shows a link that sets it up.',
        'Follow the link. It opens {{Settings}}, the {{Plugins and tools}} tab, at that connector, with the steps for getting its key. Type the key and the other fields, then press {{Save}} and {{Test}}.',
        'Reopen {{Sources}} and its {{From you}} tab. The row should say Configured. No restart is needed.',
      ],
      next: 'A configured channel is read on each collection, and every link it finds becomes an item marked as sent by you.',
      target: { name: 'sources', tab: 'from-you' },
      keywords: ['bookmark', 'gmail', 'email', 'token', 'channel', 'integration'],
    },
  ],
}

export const WATCH_GROUP: HelpGroup = {
  id: 'watch',
  heading: 'Watch: organisations and subjects',
  tasks: [
    {
      id: 'find-organisations-for-a-topic',
      title: 'Find the organisations for a subject',
      purpose: 'Get a list of companies, labs and regulators that matter for a subject.',
      steps: [
        'Open {{Sources}}, then the {{Watch}} tab, and press {{Add}}.',
        'Choose {{Find who matters for a subject}}.',
        'Type the subject (at least two letters) in {{Subject}} and press {{Find}}.',
        'Press the row {{Suggested this month}} to open it, click each name you want to watch, and press the cross on a name that is not of interest.',
      ],
      next: 'Spyglass asks the AI to propose organisations for the subject. A name you click joins the watch list; the others stay suggested for 30 days.',
      target: { name: 'sources', tab: 'watch' },
      keywords: ['company', 'lab', 'regulator', 'discover', 'who matters'],
    },
    {
      id: 'follow-a-topic',
      title: 'Follow a subject',
      purpose: 'Have Spyglass search the news for a subject every day.',
      steps: [
        'Open {{Sources}}, then the {{Watch}} tab, and press {{Add}}.',
        'Choose {{Follow a subject}}.',
        'Fill in {{Name}}, optionally a {{Search phrase}} (left empty, it searches for the name) and a {{Section}}.',
        'Press {{Follow}}. The subject appears in the row {{Subjects you follow}}; press the row to open it, and the menu of the subject has {{Edit}} and {{Stop following}}.',
      ],
      next: 'On every collection Spyglass searches the news for the subject and puts what it finds in your Feed.',
      target: { name: 'sources', tab: 'watch' },
      keywords: ['topic', 'search', 'news', 'stop following', 'subject'],
    },
    {
      id: 'add-one-organisation',
      title: 'Add one organisation',
      purpose: 'Put a company, lab or regulator you already know on the watch list.',
      steps: ['Open {{Sources}}, then the {{Watch}} tab, and press {{Add}}.', 'Choose {{Add one organisation}}.', 'Fill in the form and press {{Add}}.'],
      next: 'Spyglass checks that name every day and shows what it publishes in the brief.',
      target: { name: 'sources', tab: 'watch' },
      keywords: ['company', 'name', 'regulator'],
    },
    {
      id: 'accept-or-dismiss-a-suggestion',
      title: 'Watch or reject a suggested name',
      purpose: 'Decide whether a name Spyglass found belongs on your watch list.',
      steps: ['Open {{Sources}}, then the {{Watch}} tab, and press the row {{Suggested this month}} to open it.', 'Click a name to watch it, or press the cross beside it if it is not of interest.', 'To change your mind about a crossed-out name, press the row {{Not of interest}} below to open it, and press {{Take back}}.'],
      next: 'A name you click joins the watch list in the group the page names. A crossed-out name moves to Not of interest and is not suggested again.',
      target: { name: 'sources', tab: 'watch' },
      keywords: ['suggested', 'proposal'],
    },
    {
      id: 'manage-a-watch-group',
      title: 'Pause, rename, move or remove a group',
      purpose: 'Tidy a group of watched names.',
      steps: [
        'Open {{Sources}}, then the {{Watch}} tab, and open the menu named "Actions for the group [name]" on the group heading.',
        'Choose {{Pause this group}}, {{Rename group…}}, {{Move all to another group…}} or {{Remove this group…}}.',
        'A paused group stays where it is with its names grey, and the message offers {{Undo}}; {{Watch this group again}} in the same menu brings them back.',
        'For a single name, click its chip to pause it or watch it again. The menu named "More actions for [name]" beside the chip has {{Details}}, where you edit it, {{Move to another group…}}, {{See its items in the Feed}} and {{Remove…}}.',
      ],
      next: 'A paused group is skipped at collection but keeps its names. Removing a name stops the checks and forgets which items mention it; the items stay in your Feed.',
      target: { name: 'sources', tab: 'watch' },
      keywords: ['rename', 'delete', 'mute', 'category'],
    },
    {
      id: 'review-the-watch-list-with-ai',
      title: 'Review the watch list with AI',
      purpose: 'Get suggested clean-ups of the whole list in one pass.',
      steps: ['Open {{Sources}}, then the {{Watch}} tab, and press {{Review with AI}}.', 'Tick the changes you agree with.', 'Press {{Apply selected}}, or {{Cancel}} to change nothing.'],
      next: 'The AI reads the list and proposes changes; only the changes you tick are applied.',
      target: { name: 'sources', tab: 'watch' },
      keywords: ['clean up', 'tidy', 'merge', 'duplicates'],
    },
    {
      id: 'see-a-groups-items-in-the-feed',
      title: "See a group's items in the Feed",
      purpose: 'Read everything the names in one group brought this week.',
      steps: [
        'Open {{Sources}}, then the {{Watch}} tab.',
        'On the group heading, press the line that shows how many items it brought this week ({{Show these items in the Feed}}).',
        'The Feed opens with a chip "Watch: [group]". Press {{Clear}} on the chip to return to the whole Feed.',
      ],
      next: 'The Feed is filtered to the items about the names in that group from the last seven days.',
      target: { name: 'sources', tab: 'watch' },
      keywords: ['group', 'week', 'chip'],
    },
  ],
}

export const PAPERS_GROUP: HelpGroup = {
  id: 'papers',
  heading: 'Papers',
  tasks: [
    {
      id: 'find-papers-for-a-topic',
      title: 'Find papers for a topic',
      purpose: 'Get the few papers that matter for a subject, ranked against your profile.',
      steps: [
        'Open {{Find papers}} in the left rail.',
        'Type a subject in the box {{What do you want to read about?}}, or pick one of the {{Topics from your profile}}.',
        'Read each result: {{How it relates to you}} is one line on its fit, {{Abstract}} opens the summary, and {{Open}} or {{PDF}} opens the paper.',
      ],
      next: 'Spyglass searches paper sources for the topic and ranks the results against your profile.',
      target: { name: 'papers' },
      keywords: ['research', 'arxiv', 'literature', 'pdf'],
    },
    {
      id: 'follow-a-paper-search',
      title: 'Follow a paper search',
      purpose: 'Keep getting new papers on a subject without searching again.',
      steps: [
        'Open {{Sources}}, then the {{Watch}} tab, and press {{Add}}, then choose {{Follow a subject}}.',
        'Give the subject a {{Name}}, choose a {{Section}}, and press {{Follow}}.',
      ],
      next: 'The subject is searched on every collection, and new papers join the Feed. The Find papers page has no Follow button of its own, so this is how a paper search is repeated.',
      target: { name: 'sources', tab: 'watch' },
      keywords: ['alert', 'subscribe', 'keep', 'arxiv'],
    },
  ],
}
