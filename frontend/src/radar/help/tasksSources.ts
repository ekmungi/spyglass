// How-to content: the Following page (areas of interest, sources, what each source is for, the box of links
// sent in), the earlier way of following names and subjects, and Find papers. Every step was checked against
// the screens' own labels.
import type { HelpGroup } from './types'

export const SOURCES_GROUP: HelpGroup = {
  id: 'sources',
  heading: 'Following: areas and sources',
  tasks: [
    {
      id: 'add-an-area',
      title: 'Add an area of interest',
      purpose: 'Tell Spyglass a broad field you want to follow, so that stories are judged against it and sources can be found for it.',
      steps: [
        'Open {{Following}} in the left rail and press {{Add area}}.',
        'Type the {{Name}}, for example AI in healthcare, and in {{What you want to know about it}} one or two sentences. Spyglass reads this when it judges the stories.',
        'Press {{Add and find sources}} to have the assistant look for sources for the new area, or {{Add}} to add only the area.',
        'To add details, which are optional, open the menu named "Actions for [area name]", choose {{Edit…}}, type one in {{Add a detail}} and press {{Add detail}}. A detail is a short chip that you can remove with its cross.',
        'The same menu has {{Move up}}, {{Move down}} and {{Remove…}}.',
      ],
      next: 'An area is stored in your profile, and every story is judged against all your areas. Removing an area also removes its details and takes it off every source; the sources stay, and a source left with no area becomes not yet assigned.',
      target: { name: 'following' },
      keywords: ['area', 'areas', 'interest', 'field', 'detail', 'details', 'section', 'topic', 'focus'],
    },
    {
      id: 'find-sources-for-an-area',
      title: 'Find sources for an area',
      purpose: 'Let the assistant propose trusted sources for an area and check that Spyglass can read them.',
      steps: [
        'Open {{Following}}. An area that nothing reads for says {{Nothing reads for this area yet}}.',
        'Press {{Find sources}} in its box. The assistant opens on a new conversation and looks up sources it has reason to trust.',
        'Read the answer. A site that has no feed is named there as one Spyglass cannot read yet, and is never offered as a chip.',
        'The chips are grouped by area. Each shows the name of a source, its kind and the checks that passed. Switch chips off or on and press the button under them.',
      ],
      next: 'Spyglass adds exactly the chips you left on, each tied to the area it was shown under, and no news search is created. The assistant looks sites up only in the first reply of a conversation, so to look again, start a new conversation from the menu at the top of its panel.',
      target: { name: 'following' },
      keywords: ['find', 'propose', 'trusted', 'assistant', 'kind', 'feed'],
    },
    {
      id: 'add-a-feed',
      title: 'Add a source by hand',
      purpose: 'Make Spyglass read a blog, newsletter or journal for new items, and say what it is for.',
      steps: [
        'Open {{Following}} in the left rail and press {{Add source}}.',
        'Paste the address of the feed, or of a page that has one, into {{Address of a site or feed}} and press {{Find}}. The address must start with http:// or https://.',
        'If the address was a web page with several feeds, choose the one you want from the list. If Spyglass found no feed, press {{Try the address as a feed}}.',
        'Check the name, answer {{What is it for?}} by ticking the areas it serves or {{General (every area)}}, and choose its {{Kind}}. Spyglass suggests a kind that you can change, or leave it {{Not set}}.',
        'Press {{Add source}}.',
      ],
      next: 'Spyglass checks the new source at every collection and puts what is new into your Feed. A source with no area is listed under Not yet assigned, and its stories are judged against all your areas like any other.',
      target: { name: 'following' },
      keywords: ['rss', 'subscribe', 'blog', 'newsletter', 'journal', 'source', 'feed'],
    },
    {
      id: 'say-what-a-source-is-for',
      title: 'Say what a source is for',
      purpose: 'Tie a source to the areas it serves, make it general, or say who is speaking in it.',
      steps: [
        'Open {{Following}} and open the menu named "Actions for [source name]".',
        'Choose {{Change its areas…}} to tick the areas it serves or {{General (every area)}}, and press {{Save}}. {{Make it general}} does the same in one step.',
        'Choose {{Set its kind…}} to pick who is speaking: {{Authorities}}, {{Organisations}}, {{Research}}, {{News}} or {{Voices}}, or {{Not set}}, and press {{Save}}.',
      ],
      next: 'What a source is for, and its kind, show on the page and in its counts and guide the assistant when it proposes sources. They do not change how a story is judged: every story is judged against all your areas.',
      target: { name: 'following' },
      keywords: ['areas', 'general', 'kind', 'authorities', 'organisations', 'research', 'news', 'voices', 'assign', 'unassigned'],
    },
    {
      id: 'pause-or-remove-a-feed',
      title: 'Pause or remove a source',
      purpose: 'Stop a source that is noisy, either for a while or for good.',
      steps: [
        'Open {{Following}}. Find the source in the box of its area, or in General outlets or Not yet assigned. A source tied to two areas is listed under both.',
        'To pause it, switch off the toggle named "[source name] on or off". Switch it on again later to resume.',
        'To remove it, open the menu named "Actions for [source name]", choose {{Remove…}} and press {{Remove source}}.',
      ],
      next: 'A paused source is skipped at collection but keeps its items. Removing a feed deletes the feed and every item it collected, and cannot be undone. Removing Hacker News or the community papers removes only the source; the items it already collected stay.',
      target: { name: 'following' },
      keywords: ['stop', 'delete', 'unsubscribe', 'mute', 'feed'],
    },
    {
      id: 'check-a-feed-delivers',
      title: 'Check that a source delivers',
      purpose: 'See whether a source is working and when it last brought something.',
      steps: [
        'Open {{Following}}. The line under the title counts your areas and sources and says how many need a look.',
        'Read the state beside a source name: {{Working}}, {{Quiet}}, {{Failing}} or {{Off}}. The sentence under the name says why a source is failing or quiet.',
        'Read the counts: how many stories it brought in 30 days, and how many of them were judged good enough for a brief.',
        'To check one source now, open the menu named "Actions for [source name]" and choose {{Test now}}.',
      ],
      next: 'Spyglass records the result of every fetch for each source, and the row shows the newest result. A source is quiet when it works but brought nothing for 14 days.',
      target: { name: 'following' },
      keywords: ['working', 'failing', 'quiet', 'broken', 'status', 'last fetched', 'feed', 'test'],
    },
    {
      id: 'add-hacker-news-or-community-papers',
      title: 'Add Hacker News or the community papers',
      purpose: 'Read the front page of Hacker News, or the papers a community picks each day, without pasting an address.',
      steps: [
        'Open {{Following}} and press {{Add source}}.',
        'Under {{Or choose a ready-made source}}, press {{Hacker News}} or {{Community papers (Hugging Face)}}. A source that is already in the list is not offered.',
      ],
      next: 'The source starts as a general outlet, which serves every area. Switch it off with its toggle, change what it is for, or remove it from the menu named "Actions for [source name]". Spyglass reads it at every collection.',
      target: { name: 'following' },
      keywords: ['hn', 'hacker', 'papers', 'hugging face', 'built-in', 'front page', 'general'],
    },
    {
      id: 'set-up-raindrop-slack-mail',
      title: 'Set up Raindrop, Slack and the mail label',
      purpose: 'Send links into Spyglass from your bookmarks, a Slack channel or a Gmail label.',
      steps: [
        'Open {{Following}} and press the row {{Sent by you}} to open it.',
        'Read the row for Raindrop, Slack or {{Gmail label}}: press {{Details}} and it says what that channel needs and shows a link that sets it up.',
        'Follow the link. It opens {{Settings}}, the {{Plugins and tools}} tab, at that connector, with the steps for getting its key. Type the key and the other fields, then press {{Save}} and {{Test}}.',
        'Reopen {{Following}} and its box {{Sent by you}}. The row should say Configured. No restart is needed.',
      ],
      next: 'A configured channel is read on each collection, and every link it finds becomes an item marked as sent by you. These channels are not tied to areas.',
      target: { name: 'following' },
      keywords: ['bookmark', 'gmail', 'email', 'token', 'channel', 'integration', 'sent by you'],
    },
  ],
}

export const WATCH_GROUP: HelpGroup = {
  id: 'watch',
  heading: 'Names and searches (the earlier way)',
  tasks: [
    {
      id: 'find-organisations-for-a-topic',
      title: 'Find the organisations for a subject',
      purpose: 'Get a list of companies, labs and regulators that matter for a subject.',
      steps: [
        'Open {{Following}}, open the box {{Names and searches (the earlier way)}} (shown only when your data folder already has names or searches), and press {{Add}}.',
        'Choose {{Find who matters for a subject}}.',
        'Type the subject (at least two letters) in {{Subject}} and press {{Find}}.',
        'Press the row {{Suggested this month}} to open it, click each name you want to watch, and press the cross on a name that is not of interest.',
      ],
      next: 'Spyglass asks the AI to propose organisations for the subject. A name you click joins the watch list; the others stay suggested for 30 days.',
      target: { name: 'following' },
      keywords: ['company', 'lab', 'regulator', 'discover', 'who matters'],
    },
    {
      id: 'follow-a-topic',
      title: 'Follow a subject',
      purpose: 'Have Spyglass search the news for a subject every day.',
      steps: [
        'Open {{Following}}, open the box {{Names and searches (the earlier way)}} (shown only when your data folder already has names or searches), and press {{Add}}.',
        'Choose {{Follow a subject}}.',
        'Fill in {{Name}}, optionally a {{Search phrase}} (left empty, it searches for the name) and an {{Area}}.',
        'Press {{Follow}}. The subject appears in the row {{Subjects you follow}}; press the row to open it, and the menu of the subject has {{Edit}} and {{Stop following}}.',
      ],
      next: 'On every collection Spyglass searches the news for the subject and puts what it finds in your Feed. A subject belongs to one area, and the assistants never create one.',
      target: { name: 'following' },
      keywords: ['search', 'news', 'stop following', 'subject'],
    },
    {
      id: 'add-one-organisation',
      title: 'Add one organisation',
      purpose: 'Put a company, lab or regulator you already know on the watch list.',
      steps: [
        'Open {{Following}}, open the box {{Names and searches (the earlier way)}} (shown only when your data folder already has names or searches), and press {{Add}}.',
        'Choose {{Add one organisation}}.',
        'Fill in the form and press {{Add}}.',
      ],
      next: 'Spyglass checks that name every day and shows what it publishes in the brief.',
      target: { name: 'following' },
      keywords: ['company', 'name', 'regulator'],
    },
    {
      id: 'accept-or-dismiss-a-suggestion',
      title: 'Watch or reject a suggested name',
      purpose: 'Decide whether a name Spyglass found belongs on your watch list.',
      steps: [
        'Open {{Following}}, open the box {{Names and searches (the earlier way)}}, and press the row {{Suggested this month}} to open it.',
        'Click a name to watch it, or press the cross beside it if it is not of interest.',
        'To change your mind about a crossed-out name, press the row {{Not of interest}} below to open it, and press {{Take back}}.',
      ],
      next: 'A name you click joins the watch list in the group the page names. A crossed-out name moves to Not of interest and is not suggested again.',
      target: { name: 'following' },
      keywords: ['suggested', 'proposal'],
    },
    {
      id: 'manage-a-watch-group',
      title: 'Pause, rename, move or remove a group',
      purpose: 'Tidy a group of watched names.',
      steps: [
        'Open {{Following}}, open the box {{Names and searches (the earlier way)}}, and open the menu named "Actions for the group [name]" on the group heading.',
        'Choose {{Pause this group}}, {{Rename group…}}, {{Move all to another group…}} or {{Remove this group…}}.',
        'A paused group stays where it is with its names grey, and the message offers {{Undo}}; {{Watch this group again}} in the same menu brings them back.',
        'For a single name, click its chip to pause it or watch it again. The menu named "More actions for [name]" beside the chip has {{Details}}, where you edit it, {{Move to another group…}}, {{See its items in the Feed}} and {{Remove…}}.',
      ],
      next: 'A paused group is skipped at collection but keeps its names. Removing a name stops the checks and forgets which items mention it; the items stay in your Feed.',
      target: { name: 'following' },
      keywords: ['rename', 'delete', 'mute', 'category'],
    },
    {
      id: 'review-the-watch-list-with-ai',
      title: 'Review the watch list with AI',
      purpose: 'Get suggested clean-ups of the whole list in one pass.',
      steps: [
        'Open {{Following}}, open the box {{Names and searches (the earlier way)}}, and press {{Review with AI}}.',
        'Tick the changes you agree with.',
        'Press {{Apply selected}}, or {{Cancel}} to change nothing.',
      ],
      next: 'The AI reads the list and proposes changes; only the changes you tick are applied.',
      target: { name: 'following' },
      keywords: ['clean up', 'tidy', 'merge', 'duplicates'],
    },
    {
      id: 'see-a-groups-items-in-the-feed',
      title: "See a group's items in the Feed",
      purpose: 'Read everything the names in one group brought this week.',
      steps: [
        'Open {{Following}} and open the box {{Names and searches (the earlier way)}}.',
        'On the group heading, press the line that shows how many items it brought this week ({{Show these items in the Feed}}).',
        'The Feed opens with a chip "Watch: [group]". Press {{Clear}} on the chip to return to the whole Feed.',
      ],
      next: 'The Feed is filtered to the items about the names in that group from the last seven days.',
      target: { name: 'following' },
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
      title: 'Find papers for a subject',
      purpose: 'Get the few papers that matter for a subject, ranked against your profile.',
      steps: [
        'Open {{Find papers}} in the left rail.',
        'Type a subject in the box {{What do you want to read about?}}, or pick one of the {{Details of your areas}}.',
        'Read each result: {{How it relates to you}} is one line on its fit, {{Abstract}} opens the summary, and {{Open}} or {{PDF}} opens the paper.',
      ],
      next: 'Spyglass searches paper sources for the subject and ranks the results against your profile.',
      target: { name: 'papers' },
      keywords: ['research', 'arxiv', 'literature', 'pdf', 'topic'],
    },
    {
      id: 'follow-a-paper-search',
      title: 'Follow a paper search',
      purpose: 'Keep getting new papers on a subject without searching again.',
      steps: [
        'Open {{Following}}, open the box {{Names and searches (the earlier way)}} (shown only when your data folder already has names or searches), and press {{Add}}, then choose {{Follow a subject}}.',
        'Give the subject a {{Name}}, choose an {{Area}}, and press {{Follow}}.',
      ],
      next: 'The subject is searched on every collection, and new papers join the Feed. The Find papers page has no Follow button of its own, so this is how a paper search is repeated.',
      target: { name: 'following' },
      keywords: ['alert', 'subscribe', 'keep', 'arxiv'],
    },
  ],
}
