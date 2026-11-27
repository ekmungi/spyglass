// How-to content: setting up a new Spyglass, the two jobs of the AI, the assistant that each of three pages has, the Plugins and
// tools tab, and how an outside AI program can operate Spyglass. Every step was checked against the
// screens' own labels.
import type { HelpGroup } from './types'

/** The id of the help item about the two jobs of the AI; the question marks of the AI engines tab open it. */
export const AI_HELP_TASK = 'what-the-ai-does'

export const SETUP_GROUP: HelpGroup = {
  id: 'setup',
  heading: 'Setting up Spyglass',
  tasks: [
    {
      id: 'set-up-a-new-spyglass',
      title: 'Set up a Spyglass that is empty',
      purpose: 'Give a new Spyglass the four things it needs before it collects and judges anything: an AI engine, a few words about you, an area of interest and a source for it.',
      steps: [
        'Open {{Today}}. While Spyglass is empty, the page is called {{Set up Spyglass}} and lists three steps. Steps 2 and 3 open as soon as the assistant has an engine and the steps before them are done.',
        'Step 1: press {{Set up the AI}}, add an AI engine on the {{AI engines}} tab and save its key. The list says which engines can also do the daily judging; one of them is needed.',
        'Step 2: press {{Introduce yourself}}. The assistant of the Profile page asks you once who you are and drafts a short text about you. Change the draft if it does not fit, and save it.',
        'Step 3: press {{Choose areas}}. The assistant of the Following page opens on a new conversation and suggests areas of interest. Switch each suggested area on or off and press the button under them.',
        'Once an area exists, the button of step 3 reads {{Find sources}}. A new conversation of the same assistant looks up trusted sources for every area that has none and checks that Spyglass can read each one. Switch the sources you want on and press the button under them. You can also add a source yourself with {{Add source}} on the Following page. Step 3 is done when at least one source serves one of your areas.',
      ],
      next: 'When the three steps are done, Spyglass starts a first collection by itself and makes your first brief, which appears on Today. A link you send in by hand is stored even before that.',
      target: { name: 'today' },
      keywords: ['empty', 'new', 'first', 'start', 'begin', 'onboarding', 'engine', 'interview', 'areas', 'sources'],
      readMore: ['how-areas-and-sources-fit'],
    },
    {
      id: AI_HELP_TASK,
      title: 'What the AI does in Spyglass',
      purpose: 'Spyglass uses AI for two jobs. This says what each job does, what decides the cost, and how to choose the engine for each.',
      steps: [
        'The assistant answers your questions about a story, a brief or your Feed, and on Profile, Following and Settings it carries out what you ask on that page.',
        'The daily judging runs after each collection: it reads every new story against your profile, decides how much it matters to you, writes what the story says and why it matters, and from the stories that matter it writes your daily brief.',
        'The two jobs can use different engines. The judging runs on many stories every day, so its engine decides most of the cost.',
        'To choose, open {{Settings}}, then the {{AI engines}} tab, and press {{Change}} in the row of the job in the block {{Which AI does what}}.',
        'On Profile, Following and Settings you can also change the engine and model of the assistant from the menu at the top of its panel; it changes the same setting as the row {{The assistant}}, and applies from your next message.',
        'For the judging, {{Then try}} is the list of engines that Spyglass tries, in order, when the first choice cannot judge because it is out of credit, at its limit or not signed in.',
        'The names and marks of the AI services belong to their owners and are shown only to identify each service.',
      ],
      next: 'Spyglass sends each question to the engine of the assistant and judges each new story with the first choice. When that engine is out of credit, at its limit or not signed in, it uses the next one in the Then try list.',
      target: { name: 'settings', section: 'engines' },
      keywords: ['ai', 'engine', 'judging', 'judge', 'assistant', 'cost', 'brief', 'then try', 'fallback'],
      readMore: ['which-ai-does-what'],
    },
    {
      id: 'use-the-assistant-of-a-page',
      title: 'Use the assistant of a page',
      purpose: 'Let an assistant fill in or change the Profile, Following or Settings page while you talk to it.',
      steps: [
        'Open {{Profile}}, {{Following}} or {{Settings}} and press the speech-bubble button {{Assistant for this page}} at the top right.',
        'Type what you want, or press the paperclip {{Attach a file}} to give it a PDF or a text file. You can also paste an address.',
        'When the assistant answers with a list of chips, press a chip to switch it off or on, then press the button under the list. Nothing is written before you press it.',
        'Read the steps under the answer: each one says what the assistant did, and a step it could not do says why.',
      ],
      next: 'The assistant of a page changes that page only, through a fixed list of built-in actions. It makes a change at once only when you named the thing yourself in your message, such as the name of a new area, the site of an address or the name of a feed; a removal by the Following assistant always goes through a proposal. It never creates a search, a followed subject or a watch name. Once it has read a web page or a file, every change is a proposal and it opens only sites you named. This lasts for the rest of the conversation and never relaxes; a new conversation starts clean. Spyglass writes only the chips you left on, and each chip says what it does and shows the address it opens. Keys, passwords and the connector fields (the Slack channel, the mail address and the two mail labels) you set yourself in Settings.',
      target: { name: 'profile' },
      keywords: ['assistant', 'agent', 'chip', 'proposal', 'attach', 'pdf', 'interview'],
    },
    {
      id: 'see-the-plugins-and-tools',
      title: 'See the plug-ins and their state',
      purpose: 'Find out which pieces of Spyglass reach which kind of source, and which one needs a key or is failing.',
      steps: [
        'Open {{Settings}}, then the {{Plugins and tools}} tab.',
        'Read the state beside each plug-in: {{Ready}}, {{Needs a key}}, {{Not installed}} or {{Failing}}. A failing plug-in shows the reason of its last run.',
        'For the Slack, mail and bookmark connectors, press {{Set up}}, follow the numbered steps for getting the key, type the fields, then press {{Save}} and {{Test}}.',
        'To remove a key that Spyglass saved, press {{Remove saved key}} beside its field and confirm. A key set outside Spyglass cannot be removed here.',
        'For a plug-in that is not installed, press {{How to install}} to read what it needs.',
      ],
      next: 'A key you type is kept in the operating system\'s key store and never written to a file. A value set outside Spyglass, in the settings file or the environment, wins over a saved one and is shown as set outside Spyglass.',
      target: { name: 'settings', section: 'plugins' },
      keywords: ['plugin', 'plug-in', 'tool', 'connector', 'key', 'state', 'failing', 'install'],
    },
    {
      id: 'let-an-outside-ai-program-operate-spyglass',
      title: 'Let an outside AI program operate Spyglass',
      purpose: 'Give a program such as Claude Code the same actions that the page assistants have, through Spyglass\'s tool server.',
      steps: [
        'Connect the program to Spyglass as the setup or the README describes. The program then lists Spyglass\'s tools.',
        'Tell the program to read the guide named {{operate-spyglass}} first. It explains the pages, the order of a first set-up and how to find and repair a failing source.',
        'Ask the program for what you want, for example to test a feed that fails.',
      ],
      next: 'Every change is recorded with the name "tool server" as the one who made it. Keys, the connector fields (the Slack channel, the mail address and the two mail labels), the addresses of engines, commands, the vault folder, the filing settings and switching a privacy protection off are never available this way.',
      target: { name: 'settings' },
      keywords: ['claude code', 'mcp', 'tool server', 'outside', 'operate', 'actions'],
    },
  ],
}
