// The words of the three set-up steps: what each is for, what the reader does, and its button.
import type { SetupState, StepState } from './setupApi'

export interface SetupStep {
  name: string
  why: string
  what: string
  /** The button's label (step 3 changes it once an area exists; see `stepButtonLabel`). */
  button: string
  /** What the state column says while the step is the current one. */
  currentText: string
}

export const SETUP_LEAD =
  'Spyglass is empty. It collects nothing and judges nothing until the three steps below are done. They take about ten minutes, and you can change everything later.'

/** The line under the list: not a step, because the first brief starts by itself. */
export const SETUP_AFTER = 'Spyglass makes your first brief by itself when the three steps are done.'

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
    why: 'The assistant asks you once who you are: what you do, which fields you work in and how well you know them. From your answer it drafts a short text about you, which you can change before it is saved. Every story Spyglass collects is judged with that text in mind.',
    what: 'answer in your own words, correct the draft, and save it.',
    button: 'Introduce yourself',
    currentText: 'Not started',
  },
  {
    name: 'Choose what you follow',
    why: 'An area of interest is a broad field you want to keep up with, such as one part of medicine or one branch of engineering. Every story is judged against all your areas. For each area the assistant proposes trusted sources and checks that Spyglass can read every one before it offers it.',
    what: 'choose your areas, then the sources for them. The assistant suggests both, and you change what does not fit.',
    button: 'Choose areas',
    currentText: 'Not started',
  },
]

/** The two parts of step 3, each done when the service says so. */
export const SETUP_PARTS: readonly { part: 'areas' | 'sources'; label: string }[] = [
  { part: 'areas', label: 'Your areas of interest' },
  { part: 'sources', label: 'Sources for your areas' },
]

/** Said in step 1's state column when the assistant has an engine but the daily judging has none. */
export const JUDGING_MISSING_TEXT = 'The assistant works. The daily judging still needs an engine that can judge.'

/** The button of step 3 reads "Find sources" once an area exists; every other button keeps its label. */
export function stepButtonLabel(index: number, setup: SetupState): string {
  return index === 2 && setup.areas ? 'Find sources' : SETUP_STEPS[index].button
}

/**
 * The words in a step's state column: Done, the step's own words while it is the current one, or
 * "After step N" while it waits. Step 1 says what is left when only the assistant has an engine, and
 * step 3 says that sources are still to choose once the areas exist.
 */
export function stepStateText(index: number, state: StepState, setup: SetupState): string {
  if (state === 'done') return 'Done'
  if (index === 0 && setup.assistant_engine && !setup.judging_engine) return JUDGING_MISSING_TEXT
  if (state === 'current' || state === 'open') {
    return index === 2 && setup.areas ? 'Sources still to choose' : SETUP_STEPS[index].currentText
  }
  return `After step ${index}`
}
