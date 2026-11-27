// SetupPage: what Today shows on a new, empty Spyglass. Three steps (the AI, the introduction, what the
// reader follows), each with what it is for and what the reader does. A step can be started only when
// every step before it is done; the first brief is made by itself afterwards.
import { Button, IconSelected } from '../ui'
import { STEP_ACTIONS } from './setupActions'
import { isPartDone, isStepDisabled, setupStepStates, type SetupState, type StepState } from './setupApi'
import { SETUP_AFTER, SETUP_LEAD, SETUP_PARTS, SETUP_STEPS, stepButtonLabel, stepStateText } from './setupSteps'
import './setup.css'

/** The check circle of a finished step or part: hidden from screen readers, because the word "Done" carries the meaning. */
function DoneCheck({ testId }: { testId: string }) {
  return (
    <span className="r-setup__check" data-testid={testId} aria-hidden="true">
      <IconSelected size={14} />
    </span>
  )
}

/** The two parts of step 3, each with its own state: the areas, then the sources for them. */
function SetupParts({ setup }: { setup: SetupState }) {
  return (
    <div className="r-setup__parts">
      {SETUP_PARTS.map(({ part, label }) => {
        const done = isPartDone(setup, part)
        return (
          <div className="r-meta r-setup__part" data-testid="setup-part" key={part}>
            {done && <DoneCheck testId="setup-part-check" />}
            <span>{label}</span>
            <span className="r-setup__part-state">{done ? 'Done' : 'Not yet'}</span>
          </div>
        )
      })}
    </div>
  )
}

/** One step: its number, name, what it is for, what to do, where it stands, and its button. */
function SetupStepRow({ index, state, setup }: { index: number; state: StepState; setup: SetupState }) {
  const step = SETUP_STEPS[index]
  return (
    <li className={`r-setup__step r-setup__step--${state}`}>
      <span className="r-setup__n" aria-hidden="true">
        {index + 1}
      </span>
      <div>
        <span className="r-setup__name">{step.name}</span>
        <p className="r-setup__why">{step.why}</p>
        <p className="r-meta">
          <strong>What you do:</strong> {step.what}
        </p>
        {index === 2 && <SetupParts setup={setup} />}
      </div>
      <span className="r-meta r-setup__state" data-testid="setup-state">
        {state === 'done' && <DoneCheck testId="setup-check" />}
        {stepStateText(index, state, setup)}
      </span>
      <Button
        variant={state === 'current' ? 'primary' : 'secondary'}
        size="sm"
        disabled={isStepDisabled(index, setup)}
        onClick={() => STEP_ACTIONS[index](setup)}
      >
        {stepButtonLabel(index, setup)}
      </Button>
    </li>
  )
}

/** The set-up page for the given state of the service. */
export function SetupPage({ state }: { state: SetupState }) {
  const states = setupStepStates(state)
  return (
    <section aria-labelledby="setup-title">
      <h1 className="r-page-title" id="setup-title">
        Set up Spyglass
      </h1>
      <p className="r-page-meta">{SETUP_LEAD}</p>
      <ol className="r-setup">
        {SETUP_STEPS.map((step, index) => (
          <SetupStepRow key={step.name} index={index} state={states[index]} setup={state} />
        ))}
      </ol>
      <p className="r-meta" data-testid="setup-after">
        {SETUP_AFTER}
      </p>
    </section>
  )
}
