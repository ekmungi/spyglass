// dangerText: the words of the two resets in the Danger zone: heading, one sentence, what each deletes and keeps.
// The lines match what the service answers afterwards, so what is announced is what is reported.

export type ResetScope = 'data' | 'everything'

export interface ResetKind {
  scope: ResetScope
  heading: string
  /** One sentence that says what the reset is for. */
  sentence: string
  /** The words on the button, which are also the heading. */
  button: string
  deletes: string[]
  keeps: string[]
}

const DELETED_BY_BOTH = [
  'Your stories and the texts saved with them, your briefs and your reading history',
  'Your profile',
  "Your feeds, the built-in sources and the feed library's own records",
  'Your watch list, the subjects you follow and the suggestions',
  'Every conversation with the assistants, with its steps, proposals and attached files',
  'The files you sent in, and the saved copies of web pictures and PDFs',
  'The record of changes the assistants made',
]

const KEPT_BY_BOTH = [
  'Every backup, including the one made just now',
  'The key that your Send to Spyglass button uses',
  'How the pages look (theme, fonts and text size), which your browser remembers',
]

/** The two resets, in the order they are shown. */
export const RESET_KINDS: ResetKind[] = [
  {
    scope: 'data',
    heading: 'Reset my data',
    button: 'Reset my data',
    sentence: 'Deletes everything Spyglass collected and everything you set up about yourself and your sources, and keeps the AI part and your settings.',
    deletes: DELETED_BY_BOTH,
    keeps: [
      'Your AI engines, their keys and the models you chose',
      'Your connector keys for Slack, mail and Raindrop',
      'The brief time and the other settings',
      'The record of what the AI calls cost',
      ...KEPT_BY_BOTH,
    ],
  },
  {
    scope: 'everything',
    heading: 'Reset everything',
    button: 'Reset everything',
    sentence: 'Brings Spyglass back to the clean state it had when you first opened it, with no data, no settings and no AI engines.',
    deletes: [
      ...DELETED_BY_BOTH,
      'Every setting you changed, including the brief time and the vault',
      'The AI engines, the custom servers you added and the models you chose',
      'The record of what the AI calls cost',
      "Every key that Spyglass saved in this computer's key store",
    ],
    keeps: [...KEPT_BY_BOTH, "A key that comes from this computer's environment, which Spyglass cannot remove"],
  },
]
