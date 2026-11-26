// ResetBlock: one reset of the Danger zone. A first click opens a red box that repeats what will be deleted;
// only "Yes, delete it" calls the service. While it runs the box cannot be clicked twice, and afterwards the
// block shows what was removed (ResetDone). Escape and Cancel close the box; the focus moves into it.
import { useEffect, useRef, useState } from 'react'
import { clearResourceCache } from '../../hooks/useResource'
import { forgetDraft } from '../profile/draftMemory'
import { Button } from '../../ui'
import type { ResetKind, ResetScope } from './dangerText'
import { ResetDone } from './ResetDone'
import { refusalSentence, resetSpyglass, type ResetResult } from './resetApi'

type Step = { name: 'idle' } | { name: 'asking' } | { name: 'working' } | { name: 'refused'; sentence: string } | { name: 'done'; result: ResetResult }

interface ResetBlockProps {
  kind: ResetKind
  /** True while the other reset is open or running, so the two never overlap. */
  locked: boolean
  /** Told when this block opens or closes its red box (or starts or ends a reset). */
  onEngaged: (engaged: boolean) => void
  /** Told once, with the scope, when the reset has been done. */
  onDone: (scope: ResetScope) => void
}

/** A list of plain lines under a small label. */
function Lines({ label, lines }: { label: string; lines: string[] }) {
  return (
    <div className="rst-danger__lines">
      <p className="rst-danger__label">{label}</p>
      <ul className="rst-danger__list">
        {lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </div>
  )
}

/** One reset: heading, sentence, the two lists, the button and (after it) the red box or the result. */
export function ResetBlock({ kind, locked, onEngaged, onDone }: ResetBlockProps) {
  const [step, setStep] = useState<Step>({ name: 'idle' })
  const opener = useRef<HTMLButtonElement>(null)
  const cancel = useRef<HTMLButtonElement>(null)
  const close = useRef<HTMLButtonElement>(null)
  // Set the moment "Yes, delete it" is clicked, before React redraws, so a second click can never send a second reset.
  const sending = useRef(false)
  const giveFocusBack = useRef(false)
  const titleId = `reset-${kind.scope}-title`

  const box = step.name === 'asking' || step.name === 'working' || step.name === 'refused'
  const closeBox = () => {
    giveFocusBack.current = true
    setStep({ name: 'idle' })
    onEngaged(false)
  }

  // The focus goes into the box when it opens, and back to the button when the box closes.
  useEffect(() => {
    if (step.name === 'asking') cancel.current?.focus()
    else if (step.name === 'refused') close.current?.focus()
    else if (step.name === 'idle' && giveFocusBack.current) {
      giveFocusBack.current = false
      opener.current?.focus()
    }
  }, [step.name])

  // Escape closes the box, but never abandons a reset that is already running.
  useEffect(() => {
    if (step.name !== 'asking' && step.name !== 'refused') return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') closeBox()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
    // closeBox only sets state and calls the parent; it is rebuilt every render and safe to leave out.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step.name])

  const confirm = async () => {
    if (sending.current) return
    sending.current = true
    setStep({ name: 'working' })
    try {
      const result = await resetSpyglass(kind.scope)
      // Everything the pages had loaded is out of date now.
      clearResourceCache()
      forgetDraft()
      setStep({ name: 'done', result })
      onEngaged(false)
      onDone(kind.scope)
    } catch (cause) {
      setStep({ name: 'refused', sentence: refusalSentence(cause) })
    } finally {
      sending.current = false
    }
  }

  return (
    <div className="rst-danger" data-reset={kind.scope}>
      <h3 className="rst-danger__heading">{kind.heading}</h3>
      <p className="rst-danger__sentence">{kind.sentence}</p>
      <div className="rst-danger__columns">
        <Lines label="This deletes" lines={kind.deletes} />
        <Lines label="This keeps" lines={kind.keeps} />
      </div>
      {step.name === 'idle' && (
        <p className="rst-actions">
          <Button
            ref={opener}
            className="rst-danger-btn"
            disabled={locked}
            onClick={() => {
              setStep({ name: 'asking' })
              onEngaged(true)
            }}
          >
            {kind.button}
          </Button>
        </p>
      )}
      {box && (
        <div className="rst-danger-box" role="alertdialog" aria-labelledby={titleId} aria-describedby={`${titleId}-text`}>
          {step.name === 'refused' ? (
            <>
              <p className="rst-danger-box__title" id={titleId}>
                Nothing was changed
              </p>
              <p className="rst-danger-box__text" id={`${titleId}-text`} role="alert">
                {step.sentence}
              </p>
              <p className="rst-actions">
                <Button ref={close} onClick={closeBox}>
                  Close
                </Button>
              </p>
            </>
          ) : (
            <>
              <p className="rst-danger-box__title" id={titleId}>
                {kind.heading}: are you sure?
              </p>
              <p className="rst-danger-box__text" id={`${titleId}-text`}>
                This cannot be undone from here. Spyglass first makes a backup of its database and names the file. It then deletes:
              </p>
              <ul className="rst-danger__list">
                {kind.deletes.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
              {step.name === 'working' && (
                <p className="rst-danger-box__text" role="status">
                  Deleting. Please wait; this takes a few seconds.
                </p>
              )}
              <p className="rst-actions">
                <Button className="rst-danger-btn" disabled={step.name === 'working'} onClick={() => void confirm()}>
                  Yes, delete it
                </Button>
                <Button ref={cancel} disabled={step.name === 'working'} onClick={closeBox}>
                  Cancel
                </Button>
              </p>
            </>
          )}
        </div>
      )}
      {step.name === 'done' && <ResetDone kind={kind} result={step.result} />}
    </div>
  )
}
