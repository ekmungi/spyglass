// ThemeSigns: the four looks as small signs at the foot of the rail. The pressed one is the look that is on.
import type { ReactNode } from 'react'
import { THEMES, type ThemeChoice } from '../appearance/catalog'
import { useTheme } from '../hooks/useTheme'
import { IconThemeAuto, IconThemeDark, IconThemeLight, IconThemeSplit, Tooltip } from '../ui'

const SIGNS: Record<ThemeChoice, ReactNode> = {
  light: <IconThemeLight size={16} />,
  split: <IconThemeSplit size={16} />,
  dark: <IconThemeDark size={16} />,
  auto: <IconThemeAuto size={16} />,
}

/** One button for each look (no props); a click shows it here and in the other apps that share the look. */
export function ThemeSigns() {
  const { choice, setChoice } = useTheme()
  return (
    <div className="r-signs" role="group" aria-label="Theme">
      {THEMES.map((theme) => (
        <Tooltip key={theme.id} label={theme.label}>
          <button type="button" className="r-signs__sign" aria-label={theme.label} aria-pressed={choice === theme.id} onClick={() => setChoice(theme.id)}>
            {SIGNS[theme.id]}
          </button>
        </Tooltip>
      ))}
    </div>
  )
}
