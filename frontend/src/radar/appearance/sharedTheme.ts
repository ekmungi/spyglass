// The look that the apps on this computer share: choosing one here tells the others, and a choice made in
// another app shows here when this window comes to the front. The service keeps it in a small file.
import { getLook, saveLook } from '../api/client'
import { getAppearance, setAppearance } from './appearanceStore'
import { THEMES, type ThemeChoice } from './catalog'

/** Counts what the reader chose here, so that an answer asked for before the last choice is too old. */
let chosen = 0
/** True after a choice that could not be shared; it then counts here alone until a later one is saved. */
let alone = false

/** Show a look at once and share it. A choice that cannot be shared stays in this browser. */
export async function chooseTheme(theme: ThemeChoice): Promise<void> {
  chosen += 1
  const mine = chosen
  setAppearance({ theme })
  const shared = await saveLook(theme).then(() => true, () => false)
  if (mine === chosen) alone = !shared
}

/** Ask for the shared look and show it. No answer, or no choice yet, keeps what the page shows. */
export async function readSharedTheme(): Promise<void> {
  if (alone) return
  const before = chosen
  const wanted = await getLook().then((answer) => answer.mode, () => null)
  if (before !== chosen || !THEMES.some((theme) => theme.id === wanted)) return
  if (wanted !== getAppearance().theme) setAppearance({ theme: wanted as ThemeChoice })
}

/** Read the shared look now and each time the window comes to the front; returns the function that stops it. */
export function followSharedTheme(): () => void {
  const ask = () => {
    if (document.visibilityState !== 'hidden') void readSharedTheme()
  }
  ask()
  window.addEventListener('focus', ask)
  document.addEventListener('visibilitychange', ask)
  return () => {
    window.removeEventListener('focus', ask)
    document.removeEventListener('visibilitychange', ask)
  }
}
