// StepList: what the agent did, one line for each step, with a tick. A step the agent was refused is
// drawn in the neutral colour with its reason instead of a tick.
import { IconStepDone, IconStepRefused } from '../ui'
import type { AgentStep } from './agentApi'

/** The list of steps of one answer or of one applied proposal; nothing when there are none. */
export function StepList({ steps, label = 'What the assistant did' }: { steps: AgentStep[]; label?: string }) {
  if (steps.length === 0) return null
  return (
    <ul className="r-steps" aria-label={label}>
      {steps.map((step, index) => (
        <li key={`${step.action}-${index}`} className={`r-steps__item${step.refused ? ' r-steps__item--refused' : ''}`}>
          {step.refused ? <IconStepRefused size={14} /> : <IconStepDone size={14} />}
          <span>
            {step.refused && <span className="r-sr-only">Not done. </span>}
            <strong>{step.label}</strong>
            {step.detail && <span className="r-meta"> {step.detail}</span>}
          </span>
        </li>
      ))}
    </ul>
  )
}
