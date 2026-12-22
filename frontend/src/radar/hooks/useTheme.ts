// useTheme: the look the page wears and the function that changes it. Every component using this hook (the
// signs in the rail, the choice in Settings) sees the same value, because it lives in the appearance store.
import { useSyncExternalStore } from 'react'
import { getAppearance, subscribeAppearance } from '../appearance/appearanceStore'
import type { ThemeChoice } from '../appearance/catalog'
import { chooseTheme } from '../appearance/sharedTheme'

/** The current look, and a setter that also tells the other apps on this computer. */
export function useTheme(): { choice: ThemeChoice; setChoice: (choice: ThemeChoice) => void } {
  const choice = useSyncExternalStore(subscribeAppearance, () => getAppearance().theme)
  return { choice, setChoice: (next) => void chooseTheme(next) }
}
