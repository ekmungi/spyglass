// The words of the four set-up steps: what each is for, what the reader does, and its button.
import type { StepState } from './setupApi'

export interface SetupStep {
  name: string
  why: string
  what: string
  /** The button's label; the last step has none because it starts by itself. */
  button: string | null
  /** What the state column says while the step is the current one. */
  currentText: string
}

export const SETUP_LEAD =
  'Spyglass is empty. It collects nothing and judges nothing until the three steps below are done. They take about ten minutes, and you can change everything later.'

export const SETUP_STEPS: readonly SetupStep[] = [
  {
    name: 'Set up the AI',
    why: 'Spyglass uses an AI model for two jobs: the assistant that helps you on every page, and the daily judging that decides which stories matter to you. Nothing else works without it.',
    what: 'choose one AI service and paste its key, or use a program that is already signed in on this computer. The key goes into a field that only you see. The assistant never sees it.',
    button: 'Set up the AI',
    currentText: 'Not set',
  },
  {
    name: 'Introduce yourself',
    why: 'The assistant interviews you: what you do, what you want to keep up with, and what you want left out. From your answers it drafts your profile. Every story Spyglass collects is judged against this profile.',
    what: 'answer a few questions, correct the draft, and agree to it.',
    button: 'Start the interview',
    currentText: 'Not started',
  },
  {
    name: 'Choose where your material comes from',
    why: 'The assistant proposes sources to read and names and subjects to watch. It works from your profile and from anything you give it, such as a link, a PDF or a file.',
    what: 'select the proposals you want. You can also add a source yourself.',
    button: 'Choose sources',
    currentText: 'Not started',
  },
  {
    name: 'Your first brief',
    why: 'Spyglass collects from your sources, judges what it found against your profile and writes your first brief on this page.',
    what: 'nothing. It starts by itself when step 3 is done.',
    button: null,
    currentText: 'Starting by itself',
  },
]

/** The words in a step's state column: Done, the current step's own words, or "After step N". */
export function stepStateText(index: number, state: StepState): string {
  if (state === 'done') return 'Done'
  if (state === 'current') return SETUP_STEPS[index].currentText
  return `After step ${index}`
}
