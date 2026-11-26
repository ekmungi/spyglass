// keepOpen: how a component inside a SectionRow asks for the row to stay open (text typed and not saved,
// a form with a failed save). The row provides the context; useKeepOpen is the call a component makes.
import { createContext, useContext, useEffect, useId } from 'react'

/** The function a row hands to its content: hold the row open (or release it) under this token. */
export type Hold = (token: string, active: boolean) => void

/** Provided by SectionRow; null outside a row. */
export const HoldContext = createContext<Hold | null>(null)

/**
 * Hold the surrounding SectionRow open while `active` is true (text typed and not saved, a form with a
 * failed save). Does nothing outside a row. Call it from the component that knows the state.
 */
export function useKeepOpen(active: boolean): void {
  const hold = useContext(HoldContext)
  const token = useId()
  useEffect(() => {
    if (!hold || !active) return
    hold(token, true)
    return () => hold(token, false)
  }, [hold, token, active])
}
