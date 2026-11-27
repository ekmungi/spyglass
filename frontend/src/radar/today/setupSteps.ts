// The words of the five set-up steps: what each is for, what the reader does, and its button.
import type { SetupState, StepState } from './setupApi'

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
  'Spyglass is empty. It collects nothing and judges nothing until the first four steps below are done. They take about ten minutes, and you can change everything later.'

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
    why: 'The assistant asks you a few questions, one at a time: what you do, which fields you work in, how expert you are, and from which point of view you judge news and research. From your answers it drafts a short text about you. Every story Spyglass collects is judged with that text in mind.',
    what: 'answer three to five questions, correct the draft, and agree to it.',
    button: 'Start the interview',
    currentText: 'Not started',
  },
  {
    name: 'Your areas of interest',
    why: 'An area of interest is a broad field you want to keep up with, such as one part of medicine or one branch of engineering. Every story is judged against all your areas, and every source is tied to the areas it serves.',
    what: 'name the areas you want to follow, or ask the assistant to suggest some from your profile. You can add details to an area later.',
    button: 'Choose areas',
    currentText: 'Not started',
  },
  {
    name: 'Sources for your areas',
    why: 'The assistant proposes trusted sources for each of your areas, and checks that Spyglass can read every one before it offers it. Nothing is searched for on the web at random. Looking the sources up can take a few minutes.',
    what: 'select the sources you want. You can also add a source yourself on the Following page.',
    button: 'Find sources',
    currentText: 'Not started',
  },
  {
    name: 'Your first brief',
    why: 'Spyglass collects from your sources, judges what it found against your profile and your areas, and writes your first brief on this page.',
    what: 'nothing. It starts by itself when step 4 is done.',
    button: null,
    currentText: 'Starting by itself',
  },
]

/** Said in step 1's state column when the assistant has an engine but the daily judging has none. */
export const JUDGING_MISSING_TEXT = 'The assistant works. The daily judging still needs an engine that can judge.'

/**
 * The words in a step's state column: Done, the step's own words while it is the current one, or
 * "After step N" while it waits. Step 1 says what is left when only the assistant has an engine.
 */
export function stepStateText(index: number, state: StepState, setup: SetupState): string {
  if (state === 'done') return 'Done'
  if (index === 0 && setup.assistant_engine && !setup.judging_engine) return JUDGING_MISSING_TEXT
  if (state === 'current' || state === 'open') return SETUP_STEPS[index].currentText
  return `After step ${index}`
}
