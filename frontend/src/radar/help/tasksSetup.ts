// How-to content: setting up a new Spyglass, the assistant that each of three pages has, the Plugins and
// tools tab, and how an outside AI program can operate Spyglass. Every step was checked against the
// screens' own labels.
import type { HelpGroup } from './types'

export const SETUP_GROUP: HelpGroup = {
  id: 'setup',
  heading: 'Setting up Spyglass',
  tasks: [
    {
      id: 'set-up-a-new-spyglass',
      title: 'Set up a Spyglass that is empty',
      purpose: 'Give a new Spyglass the three things it needs before it collects and judges anything.',
      steps: [
        'Open {{Today}}. While Spyglass is empty, the page is called {{Set up Spyglass}} and lists four steps.',
        'Step 1: press {{Set up the AI}}, add an AI engine on the {{AI engines}} tab and save its key. The list says which engines can also do the daily judging; one of them is needed.',
        'Step 2: press {{Start the interview}}. The assistant of the Profile page asks you a few questions, one at a time, and then proposes your profile.',
        'Step 3: press {{Choose sources}}. The assistant of the Sources page proposes feeds, names to watch and subjects to follow. Switch each proposal on or off and press the button under them.',
      ],
      next: 'When the three steps are done, Spyglass starts a first collection by itself, and your first brief appears on Today. A link you send in by hand is stored even before that.',
      target: { name: 'today' },
      keywords: ['empty', 'new', 'first', 'start', 'begin', 'onboarding', 'engine', 'interview'],
    },
    {
      id: 'use-the-assistant-of-a-page',
      title: 'Use the assistant of a page',
      purpose: 'Let an assistant fill in or change the Profile, Sources or Settings page while you talk to it.',
      steps: [
        'Open {{Profile}}, {{Sources}} or {{Settings}} and press the speech-bubble button {{Assistant for this page}} at the top right.',
        'Type what you want, or press the paperclip {{Attach a file}} to give it a PDF or a text file. You can also paste an address.',
        'When the assistant answers with a list of chips, press a chip to switch it off or on, then press the button under the list. Nothing is written before you press it.',
        'Read the steps under the answer: each one says what the assistant did, and a step it could not do says why.',
      ],
      next: 'The assistant of a page changes that page only, through a fixed list of built-in actions. A plain request such as "add this feed" is carried out at once; after it has read a page or a file, it offers a proposal instead, and Spyglass writes only the chips you left on.',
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
      next: 'Every action is recorded with the name "tool server" as the one who did it. Keys, the addresses of engines, commands, the vault folder, the filing settings and switching a privacy protection off are never available this way.',
      target: { name: 'settings' },
      keywords: ['claude code', 'mcp', 'tool server', 'outside', 'operate', 'actions'],
    },
  ],
}
