// EngineTile: an engine's mark, a small square tile on a colour of its own: the service's official mark
// in one colour where one is bundled, and its two letters otherwise.
import type { CSSProperties } from 'react'
import type { EngineRow } from './api'
import { BRAND_MARKS } from './brandMarks'
import { monogramOf, tileColourOf } from './engineFacts'

export interface EngineTileProps {
  engine: Pick<EngineRow, 'id' | 'label'>
  /** `sm` in the block "Which AI does what", the default on the cards. */
  size?: 'sm' | 'md'
}

/** The tile; it is hidden from screen readers, because the engine's name always stands beside it. */
export function EngineTile({ engine, size = 'md' }: EngineTileProps) {
  const mark = BRAND_MARKS[engine.id]
  const style = { '--rst-tile-bg': tileColourOf(engine) } as CSSProperties
  const classes = ['rst-tile', size === 'sm' ? 'rst-tile--sm' : '', mark ? 'rst-tile--mark' : ''].filter(Boolean).join(' ')
  return (
    <span className={classes} style={style} aria-hidden="true">
      {mark ? (
        <svg viewBox={mark.viewBox ?? '0 0 24 24'} fill="currentColor" focusable="false" xmlns="http://www.w3.org/2000/svg">
          <path d={mark.path} />
        </svg>
      ) : (
        monogramOf(engine)
      )}
    </span>
  )
}
