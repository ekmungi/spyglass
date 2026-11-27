// useDialogRequest: the state of one dialog that is opened for a thing (a source, an area). The value is
// kept after the dialog closes, so its exit can play, and every opening gets a new `key`, so a form
// inside starts from the new thing instead of from what the reader typed last time.
import { useCallback, useState } from 'react'

export interface DialogRequest<T> {
  /** What the dialog was last opened for; null before the first opening. */
  value: T | null
  open: boolean
  /** Changes with every opening; use it as the `key` of the dialog's component. */
  key: number
  show: (value: T) => void
  close: () => void
}

/** The state of a dialog opened for a value; `close` is stable, as the dialog's `onClose` must be. */
export function useDialogRequest<T>(): DialogRequest<T> {
  const [state, setState] = useState<{ value: T | null; open: boolean; key: number }>({ value: null, open: false, key: 0 })
  const show = useCallback((value: T) => setState((current) => ({ value, open: true, key: current.key + 1 })), [])
  const close = useCallback(() => setState((current) => ({ ...current, open: false })), [])
  return { ...state, show, close }
}
