// Dialog: a small modal with a title, body and footer; Esc and the backdrop close it. It holds the keyboard:
// Tab and Shift+Tab stay inside it, the page behind it is inert while it is open, and focus returns to the
// control that opened it (or, when that control is gone, to the page heading). It stays mounted while its
// exit plays (usePresence) and hands over smoothly to a dialog that replaces it.
import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { IconButton } from './IconButton'
import { IconClose } from './icons'
import { usePresence } from './usePresence'

export interface DialogProps {
  open: boolean
  onClose: () => void
  title: string
  children: ReactNode
  footer?: ReactNode
  /**
   * For a dialog with steps: change it when the step changes, and the body fades in afresh (the
   * old step leaves at once, the new one fades in over --dur).
   */
  contentKey?: string
  /**
   * The control focus returns to when the dialog closes, for a dialog opened from something that is not the
   * focused control at that moment (an entry of a menu that closes as the dialog opens). Without it, the
   * control that had focus when the dialog opened is used.
   */
  returnFocus?: () => HTMLElement | null
}

// What can take the keyboard focus inside the panel.
const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

/** The controls of the panel that can be reached with Tab now, in order. */
function tabStops(panel: HTMLElement): HTMLElement[] {
  return Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((node) => !node.closest('[inert]') && node.getAttribute('aria-hidden') !== 'true')
}

/**
 * Make everything on the page except the dialog inert: at each level from the backdrop up to the body, the
 * other children get the `inert` attribute, unless they already had it. Returns the function that gives the
 * page back, which removes only what this call added.
 */
function makePageInert(backdrop: HTMLElement): () => void {
  const added: HTMLElement[] = []
  let node: HTMLElement | null = backdrop
  while (node && node !== document.body && node.parentElement) {
    for (const sibling of Array.from(node.parentElement.children)) {
      if (sibling === node || !(sibling instanceof HTMLElement) || sibling.hasAttribute('inert')) continue
      if (['SCRIPT', 'STYLE', 'LINK'].includes(sibling.tagName)) continue
      sibling.setAttribute('inert', '')
      added.push(sibling)
    }
    node = node.parentElement
  }
  return () => added.forEach((sibling) => sibling.removeAttribute('inert'))
}

/** Put focus back where the reader was: on `opener` if it is still on the page, else on the page heading. */
function restoreFocus(opener: HTMLElement | null): void {
  if (opener && opener.isConnected && !opener.closest('[inert]')) {
    opener.focus?.()
    return
  }
  const heading = document.querySelector<HTMLElement>('h1')
  if (!heading) return
  if (!heading.hasAttribute('tabindex')) heading.tabIndex = -1
  heading.focus()
}

// A dialog that appears within this many ms of another one vanishing while still open is a
// hand-over (one dialog replaced by the next in the same click), so the backdrop must not fade out
// and in again. A dialog that closed normally and played its exit does not count.
const HANDOVER_MS = 80
let lastVanished: { owner: symbol; at: number } | null = null

/** A modal dialog; focuses its first field on open and returns focus to the opener on close. */
export function Dialog({ open, onClose, title, children, footer, contentKey, returnFocus }: DialogProps) {
  const titleId = useId()
  const panelRef = useRef<HTMLDivElement>(null)
  const backdropRef = useRef<HTMLDivElement>(null)
  const [owner] = useState(() => Symbol('dialog'))
  const presence = usePresence(open, '--dur')
  const openRef = useRef(open)
  const returnFocusRef = useRef(returnFocus)

  useLayoutEffect(() => {
    openRef.current = open
    returnFocusRef.current = returnFocus
  }, [open, returnFocus])

  useEffect(() => {
    if (!open) return
    const active = document.activeElement
    const opener = returnFocusRef.current?.() ?? (active instanceof HTMLElement && active !== document.body ? active : null)
    const first = panelRef.current?.querySelector<HTMLElement>('input, textarea, select, button:not([aria-label="Close"])')
    first?.focus()
    const releasePage = backdropRef.current ? makePageInert(backdropRef.current) : () => undefined
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.stopPropagation()
        onClose()
      } else if (event.key === 'Tab' && panelRef.current) {
        // Keep Tab inside: from the last control go to the first, from the first go back to the last, and
        // from outside the panel come in at the first. Between two controls inside, the browser moves on.
        const stops = tabStops(panelRef.current)
        if (stops.length === 0) return
        const here = stops.indexOf(document.activeElement as HTMLElement)
        const wrapTo = here === -1 ? stops[event.shiftKey ? stops.length - 1 : 0] : event.shiftKey && here === 0 ? stops[stops.length - 1] : !event.shiftKey && here === stops.length - 1 ? stops[0] : null
        if (wrapTo) {
          event.preventDefault()
          wrapTo.focus()
        }
      }
    }
    document.addEventListener('keydown', onKey, true)
    return () => {
      document.removeEventListener('keydown', onKey, true)
      releasePage()
      restoreFocus(opener)
    }
  }, [open, onClose])

  // A new step takes the keyboard focus too: its first field (or button), as on opening. The old
  // step's control that was clicked has just been removed, which would otherwise drop focus.
  const stepRef = useRef(contentKey)
  useEffect(() => {
    if (stepRef.current === contentKey) return
    stepRef.current = contentKey
    panelRef.current?.querySelector<HTMLElement>('.r-dialog__step :is(input, textarea, select, button)')?.focus()
  }, [contentKey])

  // Mark a hand-over before the first frame is styled, and record when this dialog vanishes while
  // open. The owner check keeps React's development double-mount from mistaking a dialog for its
  // own successor.
  useLayoutEffect(() => {
    const backdrop = backdropRef.current
    if (!presence.mounted || !backdrop) return
    if (lastVanished && lastVanished.owner !== owner && performance.now() - lastVanished.at < HANDOVER_MS) backdrop.dataset.swap = 'true'
    return () => {
      // The latest committed `open` is wanted here, which is why it is read from the ref.
      if (openRef.current) lastVanished = { owner, at: performance.now() }
    }
  }, [presence.mounted, owner])

  if (!presence.mounted) return null
  return (
    <div
      ref={backdropRef}
      className="r-dialog-backdrop"
      data-state={presence.state}
      inert={!open}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div className="r-dialog" role="dialog" aria-modal="true" aria-labelledby={titleId} ref={panelRef}>
        <div className="r-dialog__head">
          <h2 className="r-dialog__title" id={titleId}>
            {title}
          </h2>
          <IconButton label="Close" icon={<IconClose size={16} />} onClick={onClose} tooltipSide="bottom" />
        </div>
        {contentKey === undefined ? (
          children
        ) : (
          <div key={contentKey} className="r-dialog__step r-appear">
            {children}
          </div>
        )}
        {footer && <div className="r-dialog__footer">{footer}</div>}
      </div>
    </div>
  )
}
