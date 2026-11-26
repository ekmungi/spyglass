// EngineTile: an engine's mark, a small square tile with its two letters on a colour of its own.
import type { CSSProperties } from 'react'
import type { EngineRow } from './api'
import { monogramOf, tileColourOf } from './engineFacts'

export interface EngineTileProps {
  engine: Pick<EngineRow, 'id' | 'label'>
  /** `sm` in the block "Which AI does what", the default on the cards. */
  size?: 'sm' | 'md'
}

/** The tile; it is hidden from screen readers, because the engine's name always stands beside it. */
export function EngineTile({ engine, size = 'md' }: EngineTileProps) {
  const style = { '--rst-tile-bg': tileColourOf(engine) } as CSSProperties
  return (
    <span className={size === 'sm' ? 'rst-tile rst-tile--sm' : 'rst-tile'} style={style} aria-hidden="true">
      {monogramOf(engine)}
    </span>
  )
}
