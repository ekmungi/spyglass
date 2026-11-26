// SetupPage: what Today shows on a new, empty Spyglass. Four steps (the AI, the profile, the sources,
// the first brief), each with what it is for and what the reader does. Only the current step can be
// started; steps 2 and 3 are switched off until the assistant has an engine.
import { Button, IconSelected } from '../ui'
import { STEP_ACTIONS } from './setupActions'
import { isStepDisabled, setupStepStates, type SetupState, type StepState } from './setupApi'
import { SETUP_LEAD, SETUP_STEPS, stepStateText } from './setupSteps'
import './setup.css'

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
      </div>
      <span className="r-meta r-setup__state" data-testid="setup-state">
        {/* A finished step: a green circle with a check, hidden from screen readers; the word "Done" carries the meaning. */}
        {state === 'done' && (
          <span className="r-setup__check" data-testid="setup-check" aria-hidden="true">
            <IconSelected size={14} />
          </span>
        )}
        {stepStateText(index, state, setup)}
      </span>
      {step.button ? (
        <Button variant={state === 'current' ? 'primary' : 'secondary'} size="sm" disabled={isStepDisabled(index, setup)} onClick={STEP_ACTIONS[index]}>
          {step.button}
        </Button>
      ) : (
        <span />
      )}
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
    </section>
  )
}
