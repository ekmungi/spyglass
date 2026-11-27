// useDialogRequest: the state of one dialog that is opened for a thing (a source, an area). The value is
// kept after the dialog closes, so its exit can play, and every opening gets a new `key`, so a form
// inside starts from the new thing instead of from what the reader typed last time. It also remembers the
// control the reader opened the dialog from, so focus goes back there when the dialog closes.
import { useCallback, useEffect, useRef, useState } from 'react'

export interface DialogRequest<T> {
  /** What the dialog was last opened for; null before the first opening. */
  value: T | null
  open: boolean
  /** Changes with every opening; use it as the `key` of the dialog's component. */
  key: number
  /** Open the dialog now, from the control that has focus. */
  show: (value: T) => void
  /** Open the dialog from a menu entry: after the menu has closed, returning focus to the menu's button. */
  showLater: (value: T) => void
  close: () => void
  /** The control to give focus back to; pass it to the dialog as `returnFocus`. */
  returnFocus: () => HTMLElement | null
}

/**
 * The control the reader is acting from: the focused control, or, for an entry of a menu, the button that
 * opened that menu (the entry is about to go away with the menu).
 */
export function currentOpener(): HTMLElement | null {
  const active = document.activeElement
  if (!(active instanceof HTMLElement) || active === document.body) return null
  const menu = active.closest('.r-menu')
  return menu?.querySelector<HTMLElement>('[aria-haspopup]') ?? active
}

/** The state of a dialog opened for a value; `close` is stable, as the dialog's `onClose` must be. */
export function useDialogRequest<T>(): DialogRequest<T> {
  const [state, setState] = useState<{ value: T | null; open: boolean; key: number }>({ value: null, open: false, key: 0 })
  const opener = useRef<HTMLElement | null>(null)
  const timer = useRef<number | null>(null)

  const open = useCallback((value: T, from: HTMLElement | null) => {
    opener.current = from
    setState((current) => ({ value, open: true, key: current.key + 1 }))
  }, [])
  const show = useCallback((value: T) => open(value, currentOpener()), [open])
  const showLater = useCallback(
    (value: T) => {
      // The opener is read now, while the menu entry still has focus; the dialog opens once the menu has closed.
      const from = currentOpener()
      if (timer.current !== null) window.clearTimeout(timer.current)
      timer.current = window.setTimeout(() => open(value, from), 0)
    },
    [open],
  )
  const close = useCallback(() => setState((current) => ({ ...current, open: false })), [])
  const returnFocus = useCallback(() => opener.current, [])

  useEffect(
    () => () => {
      if (timer.current !== null) window.clearTimeout(timer.current)
    },
    [],
  )
  return { ...state, show, showLater, close, returnFocus }
}
