// HelpFlow: a flowchart of a help topic. An ordered list of steps drawn as boxes joined by arrows, top to
// bottom. A step may name who does it (you, Spyglass, an AI model) in a small text tag, and may have a
// second step beside it when two things happen at the same time. Built from the UI kit only.
import { IconExpand, Pill } from '../ui'
import './helpFlow.css'
import type { FlowDoer, FlowItem, FlowStep } from './types'

/** The words of the tag for each doer, and the tone that sets it apart without relying on colour alone. */
const DOERS: Record<FlowDoer, { label: string; tone: 'accent' | 'neutral' | 'muted' }> = {
  you: { label: 'You', tone: 'accent' },
  spyglass: { label: 'Spyglass', tone: 'neutral' },
  ai: { label: 'An AI model', tone: 'muted' },
}

/** One box: the name, the sentence and the doer's tag. */
function Box({ step }: { step: FlowStep }) {
  return (
    <div className="rhf__box">
      <div className="rhf__head">
        <span className="rhf__name">{step.name}</span>
        {step.by && (
          <span className="rhf__tag">
            <Pill tone={DOERS[step.by].tone}>{DOERS[step.by].label}</Pill>
          </span>
        )}
      </div>
      <p className="rhf__text">{step.text}</p>
    </div>
  )
}

/** The flowchart: `label` names the list for screen readers; each item is one step or one pair of steps. */
export function HelpFlow({ label, steps }: { label: string; steps: FlowItem[] }) {
  return (
    <ol className="rhf" aria-label={label}>
      {steps.map((step, index) => (
        <li key={step.name} className="rhf__item">
          {step.alongside ? (
            <div className="rhf__pair" role="group" aria-label="At the same time">
              <Box step={step} />
              <Box step={step.alongside} />
            </div>
          ) : (
            <Box step={step} />
          )}
          {index < steps.length - 1 && (
            <span className="rhf__arrow" aria-hidden="true">
              <IconExpand size={18} />
            </span>
          )}
        </li>
      ))}
    </ol>
  )
}
